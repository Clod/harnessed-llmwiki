"""The MCP server of one wiki: an MCP client (Claude Desktop, Claude Code) queries it.

The server is optional and read-only. It calls no model: the model is the client's.
It publishes:

  * tools: the ones the chat agent of the same wiki has (`domain.chat.agent.create_agent`,
    `services.chat.build_agents`), unchanged, and `verify_text` when the optional local
    verifier is installed;
  * resources: every page, as `wiki:///<page id>`;
  * a prompt, `answer_from_wiki`, and the server instructions: search, cite, and say when
    the wiki does not have the fact (`prompts/mcp_server.<language>.md`).

`scripts/mcp_server.py` starts it over stdio (`serve_stdio`), or over HTTP with `--http`
(`serve_http`). `build_server` is the same for both: it does not know how the messages travel.

The log says what the server offers and follows each request (`_log_request`). INFO has names,
sizes and times. DEBUG adds the arguments and the start of each result, which can hold private
text of the wiki or of the person. A warning can quote a rejected argument.
"""

from __future__ import annotations

import asyncio
import contextlib
import hmac
import json
import logging
import sys
import threading
import time
import tomllib
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote, urlsplit

import mcp.types as types
import uvicorn
from mcp import MCPError
from mcp.server import Server, ServerRequestContext
from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings
from mcp.server.context import CallNext, HandlerResult
from mcp.server.stdio import stdio_server
from pydantic_ai import ModelRetry, RunContext, Tool
from pydantic_ai.usage import RunUsage
from starlette.applications import Starlette

from domain.chat.config import load_config
from domain.chat.dataset_tools import query_dataset
from domain.chat.tools import search_source_chunks
from domain.chat.wiki_tools import read_wiki_page, search_wiki_fts
from domain.datasets.source import has_active_datasets
from domain.extensions import DomainTools, activate_all
from domain.prompts import load_prompt
from domain.tools import retrieval
from domain.verify import verify_answer
from domain.verify.models import ContextPassage, VerificationReport
from domain.vectors.embedder import Embedder
from domain.verify.verifier import Verifier
from domain.wiki_settings import load_vectors_config
from services.wiki import Wiki, list_pages, read_page

logger = logging.getLogger(__name__)

SERVER_NAME = "llmwiki"
PROMPT_NAME = "answer_from_wiki"
# Pages the code writes: they list or log the content, they do not support a sentence.
_NOT_EVIDENCE = frozenset({"index", "overview", "log"})
# Passages compared with each sentence (`domain/verify/preselect.py`).
_CANDIDATES = 6
# Characters of an argument or a result that one line of the log shows.
_LOG_CHARS = 300
_CLIENT_INFO = "io.modelcontextprotocol/clientInfo"
TOKEN_VARIABLE = "LLMWIKI_MCP_TOKEN"
HTTP_PATH = "/mcp"
_THIS_MACHINE = frozenset({"127.0.0.1", "localhost", "::1"})
_EVERY_ADDRESS = frozenset({"0.0.0.0", "::"})
READ_ONLY = types.ToolAnnotations(read_only_hint=True, open_world_hint=False)


def _version() -> str:
    """The version of LLM Wiki, read from `pyproject.toml`.

    The client shows it as the version of the server. The SDK does not fill it in: without
    this value the server would report an empty version.
    """
    pyproject = Path(__file__).resolve().parents[2] / "pyproject.toml"
    return tomllib.loads(pyproject.read_text(encoding="utf-8"))["project"]["version"]


def _offers_query_dataset(wiki: Wiki, domain: DomainTools | None) -> bool:
    """Whether the server publishes the generic tool `query_dataset`.

    It applies the condition of the chat: the wiki has at least one valid dataset, and no
    active domain replaces the tool with its own. Finance does: it has `cotizacion_dolar` and
    others. `wiki_tools` and `instructions` both ask here, so the instructions never name a
    tool that is not published.
    """
    return has_active_datasets(wiki.path) and not (domain and domain.replaces_dataset_tool)


def wiki_tools(wiki: Wiki, domain: DomainTools | None) -> dict[str, Tool]:
    """The tools of `wiki` by name: the same ones its chat agent has.

    Three tools are always present: read a page, search the pages, and search the original
    documents. `query_dataset` and the tools of the active domains depend on the wiki.

    The functions are the ones of the chat, unchanged. `Tool` of Pydantic AI derives from
    each signature and docstring the schema that the server publishes.
    """
    functions: list[Callable | Tool] = [read_wiki_page, search_wiki_fts, search_source_chunks]
    if _offers_query_dataset(wiki, domain):
        functions.append(query_dataset)
    if domain:
        functions.extend(domain.tools)
    tools = (f if isinstance(f, Tool) else Tool(f) for f in functions)
    return {tool.name: tool for tool in tools}


def _verdicts(report: VerificationReport) -> str:
    """The text that `verify_text` returns: a count, then one line per sentence.

    Each line starts with the verdict, for example
    `- [supported by wiki/concepts/plazo-fijo.md] …` or `- [NOT SUPPORTED by any page] …`.
    """
    if not report.sentences:
        return "The text has no sentence to check."
    lines = [f"{report.supported} of {report.checked} sentence(s) supported by a wiki page:", ""]
    for sentence in report.sentences:
        verdict = f"supported by {sentence.page}" if sentence.supported else "NOT SUPPORTED by any page"
        lines.append(f"- [{verdict}] {' '.join(sentence.text.split())}")
    return "\n".join(lines)


def verify_tool(wiki: Wiki, verifier: Verifier) -> Tool:
    """Build the tool `verify_text`, which checks the sentences of a text against `wiki`.

    The chat has no such tool: it verifies its own answers. An external assistant writes its
    answer outside LLM Wiki, so it has to ask for the check.

    Each call reads every page except the index, the overview and the log. Each sentence is
    compared with its `_CANDIDATES` most similar passages. A sentence is supported when the
    probability the verifier gives reaches the threshold of the wiki.

    Two calls at the same time run one after the other: each one keeps the local model busy
    for seconds. Over HTTP, several clients can ask at once.

    The docstring of the inner function is part of the interface: the model of the client
    reads it to decide when to call the tool.
    """
    threshold = load_config(wiki.path).verify_threshold
    one_at_a_time = threading.Lock()        # the tool runs in a thread of its own

    def verify_text(ctx: RunContext[str], text: str) -> str:
        """Check a text sentence by sentence against the wiki pages.

        Use it on a draft written from this wiki, to mark the sentences that no page supports.
        It compares with the wiki pages only: a sentence taken from a source document or from a
        data tool can appear as not supported. Not supported does not mean false. The first call
        loads a local model and takes several seconds.

        Args:
            ctx: The runtime context.
            text: The text to check.

        Returns:
            One line per sentence: the page that supports it, or that no page does.
        """
        pages = [ContextPassage(page=f"wiki/{page}.md", text=read_page(wiki, page))
                 for page in list_pages(wiki) if page not in _NOT_EVIDENCE]
        with one_at_a_time:
            report = verify_answer(text, pages, verifier, threshold=threshold,
                                   candidates=_CANDIDATES, language=wiki.language)
        logger.info("verify_text: %d of %d sentence(s) supported; %d page(s), %d comparison(s), threshold %s",
                    report.supported, report.checked, len(pages), report.pairs, threshold)
        return _verdicts(report)

    return Tool(verify_text)


def instructions(wiki: Wiki, domain: DomainTools | None) -> str:
    """What the server tells the model of the client, in the language of the wiki.

    It joins up to three texts, in this order:

      1. the rules of the server (`prompts/mcp_server.<language>.md`): search, cite, and say
         when the wiki does not have the fact;
      2. the rule of the datasets, when `query_dataset` is published;
      3. the rules of the active domains.

    Texts 2 and 3 were written for the chat. A domain can say there that the system appends a
    table to the answer, which is false here: the last rule of text 1 corrects it.

    They are a request to the model. The server does not see the answer and cannot check it.
    """
    parts = [load_prompt("mcp_server", wiki.language)]
    if _offers_query_dataset(wiki, domain):
        parts.append(load_prompt("dataset_addendum", wiki.language))
    if domain and domain.prompt:
        parts.append(domain.prompt)
    return "\n\n".join(part.strip() for part in parts)


def page_uri(page: str) -> str:
    """The resource address of a page id: `concepts/x` is `wiki:///concepts/x`.

    Characters that an address does not admit, such as a space or «ñ», are encoded.
    `_read_resource` does the inverse.
    """
    return f"wiki:///{quote(page)}"


def _rejected(message: str, data: dict[str, str] | None = None) -> MCPError:
    """The error for a request that is wrong in itself. The caller raises it.

    The client receives a JSON-RPC error with the code -32602 (invalid parameters), the one
    the specification gives to an unknown tool, an unknown prompt and a resource that does
    not exist. For an error that the model can correct, use `_tool_result`.

    Args:
        message: What is wrong, in one sentence.
        data: Details for the client, such as the address that was not found.
    """
    return MCPError(types.INVALID_PARAMS, message, data)


def _tool_result(text: str, *, is_error: bool = False) -> types.CallToolResult:
    """Wrap `text` as the result of a tool call.

    The model reads the text, also when `is_error` is true. An error must therefore say what
    to correct, for example which values are valid.
    """
    return types.CallToolResult(content=[types.TextContent(type="text", text=text)], is_error=is_error)


def _read_resource(wiki: Wiki, uri: str) -> str:
    """The Markdown of the page at the address `uri`, such as `wiki:///concepts/x`.

    The address comes from outside and is not trusted. `read_page` confines the page to
    `wiki/`, also when the address hides `..` as `%2e%2e`.

    Raises:
        ValueError: The address is not of this wiki, leaves `wiki/`, or its page does not
            exist or is empty.
    """
    parts = urlsplit(uri)
    page = unquote(parts.path).lstrip("/")
    if parts.scheme != "wiki" or parts.netloc or not page:
        raise ValueError(f"not a page of the wiki: {uri}")
    text = read_page(wiki, page)        # a page id outside wiki/ raises ValueError
    if not text:
        raise ValueError(f"page not found: {page}")
    return text


def _short(value: object) -> str:
    """`value` in one line of the log: line breaks escaped, cut at `_LOG_CHARS` characters."""
    text = json.dumps(value, ensure_ascii=False, default=str)
    return text if len(text) <= _LOG_CHARS else f"{text[:_LOG_CHARS]}… ({len(text)} characters)"


def _outcome(result: Mapping[str, Any]) -> str:
    """What a result holds, in a few words and without its text: `9 tools`, `212 characters`."""
    for key in ("tools", "resources", "prompts"):
        if key in result:
            return f"{len(result[key])} {key}"
    blocks = result.get("content") or result.get("contents") or [m["content"] for m in result.get("messages", [])]
    return f"{sum(len(block.get('text', '')) for block in blocks)} characters" if blocks else "done"


async def _log_request(ctx: ServerRequestContext, call_next: CallNext) -> HandlerResult:
    """Log each message of the client, and how the server answered it.

    The SDK calls it around every message, also around the ones that no function of
    `build_server` sees: `server/discover`, `initialize`, and a method that does not exist. A
    request that never shows its second line is still running.

    It changes nothing: it returns the same result, or raises the same error.
    """
    params = ctx.params or {}
    if ctx.request_id is None:
        logger.info("notification %s", ctx.method)
        return await call_next(ctx)
    target = params.get("name") or params.get("uri")
    logger.info("request %s: %s%s", ctx.request_id, ctx.method, f" {_short(target)}" if target else "")
    if ctx.method in ("server/discover", "initialize"):
        client = (ctx.meta or {}).get(_CLIENT_INFO) or params.get("clientInfo") or {}
        logger.info("client: %s %s, protocol %s", client.get("name", "unnamed"), client.get("version", ""),
                    params.get("protocolVersion") or ctx.protocol_version)
    if "arguments" in params:
        logger.debug("request %s: arguments %s", ctx.request_id, _short(params["arguments"]))

    start = time.perf_counter()

    def elapsed() -> int:
        return round((time.perf_counter() - start) * 1000)

    try:
        result = await call_next(ctx)
    except asyncio.CancelledError:
        logger.warning("request %s: cancelled after %d ms", ctx.request_id, elapsed())
        raise
    except MCPError as exc:
        logger.warning("request %s: rejected in %d ms, code %s: %s",
                       ctx.request_id, elapsed(), exc.code, _short(exc.message))
        raise
    except ValueError as exc:       # the SDK answers «Invalid request parameters»
        logger.warning("request %s: malformed, %s", ctx.request_id, _short(str(exc)))
        raise
    except Exception:
        logger.exception("request %s: failed in %d ms", ctx.request_id, elapsed())
        raise
    if isinstance(result, dict):
        if result.get("isError"):
            logger.warning("request %s: tool error in %d ms: %s",
                           ctx.request_id, elapsed(), _short(result["content"][0]["text"]))
        else:
            logger.info("request %s: ok in %d ms, %s", ctx.request_id, elapsed(), _outcome(result))
            logger.debug("request %s: result %s", ctx.request_id, _short(result))
    return result


def build_server(wiki: Wiki, verifier: Verifier | None = None, embedder: Embedder | None = None) -> Server:
    """Build the MCP server of `wiki`: what it offers, and how it answers each request.

    It works in two moments. On the call, it decides once what depends on the configuration
    of the wiki:

      1. the active domains (`activate_all`), such as finance or nutrition;
      2. the tools: the ones of the chat of this wiki, and `verify_text` with a `verifier`;
      3. the text of the instructions, which the prompt `answer_from_wiki` repeats;
      4. the search mode (`[vectors] search`), which the search tools use.

    A domain, a dataset or a search mode changed later needs a restart of the server.

    Then, on each request of the client, the SDK calls one of the functions defined here:

      * `list_tools`: the name, the description and the argument schema of each tool;
      * `call_tool`: checks the arguments, runs the tool and returns its text;
      * `list_resources` and `read_resource`: the pages, read from `wiki/` every time, so an
        edited page needs no restart;
      * `list_prompts` and `get_prompt`: `answer_from_wiki`, with the question of the person.

    They are nested functions because they share the wiki, the tools and the instructions.

    Errors go to two readers. A tool that fails, or that receives wrong arguments, returns a
    result with `is_error`: the model reads the reason and can correct the call. An unknown
    tool, page or prompt raises `MCPError`, a protocol error for the client.

    Args:
        wiki: The open wiki to serve.
        verifier: The local verifier of sentences. Without it, `verify_text` is not offered.
        embedder: The embedding model of the vector search. Without it, the search is by keywords.

    Returns:
        The server, not connected to any client. `serve_stdio` connects it to stdin and
        stdout, `http_app` to an HTTP address, and a test to a client in memory.
    """
    domain = activate_all(wiki.path)
    tools = wiki_tools(wiki, domain)
    if verifier is not None:
        tools["verify_text"] = verify_tool(wiki, verifier)
    guidance = instructions(wiki, domain)
    logger.info("wiki %s: language %s, %d page(s)", wiki.path, wiki.language, len(list_pages(wiki)))
    logger.info("%d tools: %s", len(tools), ", ".join(tools))
    logger.info("sentence verifier: %s", verifier.name if verifier else "not installed")
    search = load_vectors_config(wiki.path).search
    if search != retrieval.LEXICAL and embedder is None:
        logger.warning("the wiki asks for the %s search, which is not installed; searching by keywords", search)
        search = retrieval.LEXICAL
    logger.info("search: %s", search)
    logger.debug("instructions: %s", _short(guidance))
    # The tools read only `deps`, the path of the index. No model takes part in a call.
    context: RunContext[str] = RunContext(deps=wiki.db_path, model=None, usage=RunUsage())  # type: ignore[arg-type]

    async def list_tools(_: ServerRequestContext, __: types.PaginatedRequestParams | None) -> types.ListToolsResult:
        """Answer `tools/list`: the definition of each tool, from which the model chooses.

        `prepare_tool_def` completes the schema for this wiki: for example, it lists the types
        of dollar in the data. It returns None for a tool that must not be offered.
        """
        published = []
        for tool in tools.values():
            definition = await tool.prepare_tool_def(context)
            if definition is not None:
                published.append(types.Tool(
                    name=definition.name, description=definition.description,
                    input_schema=definition.parameters_json_schema, annotations=READ_ONLY,
                ))
        return types.ListToolsResult(tools=published)

    async def call_tool(_: ServerRequestContext, params: types.CallToolRequestParams) -> types.CallToolResult:
        """Answer `tools/call`: check the arguments, run the tool and return its text."""
        if params.name not in tools:
            raise _rejected(f"unknown tool: {params.name}")
        schema = tools[params.name].function_schema
        try:
            arguments = schema.validator.validate_python(params.arguments or {})
            with retrieval.using(search, embedder):
                return _tool_result(str(await schema.call(arguments, context)))
        # The model can correct its call only if it reads the reason.
        except (ValueError, ModelRetry) as exc:         # how a tool rejects an argument
            return _tool_result(str(exc), is_error=True)
        except Exception as exc:                        # a defect: the log needs the traceback
            logger.exception("tool %s failed", params.name)
            return _tool_result(str(exc), is_error=True)

    async def list_resources(
        _: ServerRequestContext, __: types.PaginatedRequestParams | None,
    ) -> types.ListResourcesResult:
        """Answer `resources/list`: the address and the name of every page, without its text."""
        return types.ListResourcesResult(resources=[
            types.Resource(uri=page_uri(page), name=page, mime_type="text/markdown") for page in list_pages(wiki)])

    async def read_resource(
        _: ServerRequestContext, params: types.ReadResourceRequestParams,
    ) -> types.ReadResourceResult:
        """Answer `resources/read`: the text of one page."""
        try:
            text = _read_resource(wiki, params.uri)
        except ValueError as exc:
            raise _rejected(str(exc), {"uri": params.uri}) from exc
        return types.ReadResourceResult(contents=[
            types.TextResourceContents(uri=params.uri, text=text, mime_type="text/markdown")])

    async def list_prompts(
        _: ServerRequestContext, __: types.PaginatedRequestParams | None,
    ) -> types.ListPromptsResult:
        """Answer `prompts/list`: the only prompt, `answer_from_wiki`, and its argument."""
        return types.ListPromptsResult(prompts=[types.Prompt(
            name=PROMPT_NAME,
            description="Answer a question only with this wiki, and cite the pages used.",
            arguments=[types.PromptArgument(name="question", description="The question", required=True)],
        )])

    async def get_prompt(_: ServerRequestContext, params: types.GetPromptRequestParams) -> types.GetPromptResult:
        """Answer `prompts/get`: one user message with the instructions and the question."""
        if params.name != PROMPT_NAME:
            raise _rejected(f"unknown prompt: {params.name}")
        question = (params.arguments or {}).get("question", "").strip()
        if not question:
            raise _rejected("the argument 'question' is required")
        return types.GetPromptResult(messages=[types.PromptMessage(
            role="user", content=types.TextContent(type="text", text=f"{guidance}\n\n{question}"),
        )])

    server: Server = Server(
        SERVER_NAME, version=_version(), instructions=guidance,
        on_list_tools=list_tools, on_call_tool=call_tool,
        on_list_resources=list_resources, on_read_resource=read_resource,
        on_list_prompts=list_prompts, on_get_prompt=get_prompt,
    )
    server.middleware.append(_log_request)
    return server


async def serve_stdio(wiki: Wiki, verifier: Verifier | None = None,
                      embedder: Embedder | None = None) -> None:
    """Serve `wiki` to one client over stdio, until the client closes the connection.

    The client starts this process, writes one JSON message per line to its stdin and reads
    the answers from its stdout. `scripts/mcp_server.py` calls this function. The arguments
    are the ones of `build_server`.
    """
    # stdout is the channel of the protocol: a `print` goes to stderr. `stdio_server` takes the
    # real stdout and diverts its descriptor, but a `print` that stays in the buffer of Python
    # would reach the channel at the exit. So both blocks redirect it, and not `stdio_server`.
    with contextlib.redirect_stdout(sys.stderr):
        server = build_server(wiki, verifier, embedder)
    async with stdio_server() as (read, write):
        with contextlib.redirect_stdout(sys.stderr):
            logger.info("%s %s waits for a client on stdio", SERVER_NAME, server.version)
            await server.run(read, write, server.create_initialization_options())
            logger.info("the client closed the connection")


class StaticToken:
    """Accept the requests that carry one fixed token.

    It shows where the validation of a token goes. With an authorization server, another class
    takes its place: it checks the signature of the token, its expiry, and that it was issued
    for this server. Nothing else in the server changes.
    """

    def __init__(self, expected: str) -> None:
        self._expected = expected.encode()

    async def verify_token(self, token: str) -> AccessToken | None:
        """The data of the token when it is the right one, or None: the SDK then answers 401.

        `compare_digest` takes the same time for every wrong token of the same length. With
        `==`, the time of the answer would give hints about the right one.
        """
        if not hmac.compare_digest(token.encode(), self._expected):
            logger.warning("rejected a request with a wrong token")
            return None
        return AccessToken(token=token, client_id="static", scopes=[])


def check_http(host: str, token: str | None, auth_server: str | None) -> None:
    """Refuse a configuration that leaves the wiki open, or that publishes a wrong address.

    Raises:
        ValueError: The server would listen beyond this machine without a token.
            `auth_server` is not a web address, comes without a token, or comes with a `host`
            that stands for every address: the metadata must name the address of this server.
    """
    if not token and host not in _THIS_MACHINE:
        raise ValueError(f"the address {host} is open to the network and needs a token: set {TOKEN_VARIABLE}")
    if auth_server is None:
        return
    if not token:
        raise ValueError(f"an authorization server needs a token to check: set {TOKEN_VARIABLE}")
    if host in _EVERY_ADDRESS:
        raise ValueError(f"an authorization server needs the address that clients use, and not {host}")
    if not auth_server.startswith(("https://", "http://")) or not urlsplit(auth_server).netloc:
        raise ValueError(f"the authorization server must be an address such as https://auth.example.com: {auth_server}")


def http_url(host: str, port: int) -> str:
    """The address that a client uses: `http://127.0.0.1:8766/mcp`."""
    return f"http://{f'[{host}]' if ':' in host else host}:{port}{HTTP_PATH}"


def http_app(wiki: Wiki, verifier: Verifier | None = None, embedder: Embedder | None = None, *,
             host: str, port: int, token: str | None = None, auth_server: str | None = None) -> Starlette:
    """Build the web application that serves `wiki` to several clients over Streamable HTTP.

    Each request is independent (`stateless_http`): the server keeps nothing between two
    requests and never sends a message on its own, so it needs no session.

    With a `token`, a request without it receives a 401. With an `auth_server` too, that 401
    names an address (`resource_metadata`) where the client reads which server gives tokens.
    `StaticToken` still accepts only the fixed token, not the ones that server issues.

    On an address of this machine, the SDK also refuses a request whose `Host` header names
    another domain. It stops a page open in the browser from reading the wiki. On other
    addresses the token does that work: the page does not have it.

    Args:
        wiki: The open wiki to serve.
        verifier: The local verifier of sentences. Without it, `verify_text` is not offered.
        embedder: The embedding model of the vector search. Without it, the search is by keywords.
        host: The address where the server listens.
        port: The port where the server listens.
        token: The token that each request must carry. None admits every request.
        auth_server: The address of the authorization server to publish.

    Raises:
        ValueError: `check_http` refuses the configuration.
    """
    check_http(host, token, auth_server)
    auth = None
    if token:
        url = http_url(host, port)
        # `issuer_url` is mandatory. Without `resource_server_url` the SDK does not publish it.
        # pydantic validates the strings; `AnyHttpUrl(url)` would add a trailing slash to the issuer.
        auth = AuthSettings(issuer_url=auth_server or url, resource_server_url=url if auth_server else None,  # pyright: ignore[reportArgumentType]  # pydantic converts str
                            validate_token_resource=False)      # a fixed token names no server
    return build_server(wiki, verifier, embedder).streamable_http_app(
        streamable_http_path=HTTP_PATH, host=host, stateless_http=True, json_response=True,
        auth=auth, token_verifier=StaticToken(token) if token else None)


async def serve_http(wiki: Wiki, verifier: Verifier | None = None, embedder: Embedder | None = None, *,
                     host: str, port: int, token: str | None = None, auth_server: str | None = None) -> None:
    """Serve `wiki` over HTTP until the process is interrupted (Ctrl+C).

    The arguments are the ones of `http_app`. The messages travel without encryption,
    the token included: a network that other people use needs a VPN or an SSH tunnel.
    """
    app = http_app(wiki, verifier, embedder, host=host, port=port, token=token, auth_server=auth_server)
    logger.info("%s starts on %s, %s", SERVER_NAME, http_url(host, port),
                "with a token" if token else "without a token, only to this machine")
    if auth_server:
        logger.info("authorization server published: %s; only the fixed token is accepted", auth_server)
    # `log_config=None` keeps the log of the script: uvicorn would replace it with its own.
    await uvicorn.Server(uvicorn.Config(app, host=host, port=port, log_config=None)).serve()
