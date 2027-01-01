"""The answers API of one wiki: a program asks a question over HTTP and receives the answer as JSON.

A company has a chatbot and wants it to answer with the content of a wiki. The web
application gives the answer as HTML for its own screen. This application gives the answer
of the pre-retrieval mode, with its refusal, its sources and its figures without support.

It is a separate application, and not routes of `web.app`: the web application has no
sign-in, and publishing its port would expose the editing of the wiki. `create_api` builds
it, and `scripts/api_server.py` serves it. Guide: docs/api_server.md.

Two routes: `POST /v1/answers` and `GET /v1/health`. Every request except `health` carries
the key. The conversations live in memory and are lost on restart. An error is
`{"error": {"code", "message"}}`.

The INFO log has routes, statuses, times and token counts, and no question, answer or key.
DEBUG adds the traceback of a failed turn, which can quote the text of the request. The
warnings of `base/` for a failed search quote the question at any level.
"""

from __future__ import annotations

import asyncio
import hmac
import logging
import math
import re
import time
import traceback
import uuid
from collections import OrderedDict, deque
from collections.abc import Callable, Coroutine
from dataclasses import dataclass, field
from typing import Any

import httpx
import openai
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from pydantic_ai.exceptions import AgentRunError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import ASGIApp, Receive, Scope, Send
from starlette.types import Message as ASGIMessage

from domain.chat.config import load_config
from domain.chat.postprocess import without_wiki_references
from domain.chat.refusal import RefusalCause, for_client
from domain.datasets.source import LocalMarkdownSource
from domain.prompts import load_prompt
from domain.tools import retrieval
from domain.vectors.embedder import Embedder
from domain.verify.models import ContextPassage
from domain.wiki_settings import LEXICAL, search_mode
from services import chat as chat_service
from services.wiki import Wiki, read_page
from web.render import page_title
from web.settings import WebSettings
from web.state import AgentsFactory, AppState, LLMNotConfigured, Message, OpenWiki

logger = logging.getLogger(__name__)

KEY_VARIABLE = "LLMWIKI_API_KEY"
RATE_VARIABLE = "LLMWIKI_API_RATE"
DEFAULT_RATE = 60              # questions per window
RATE_WINDOW = 60.0             # seconds
MAX_QUESTION_CHARS = 4000
MAX_CONVERSATIONS = 1000
ANSWERS_PATH = "/v1/answers"
HEALTH_PATH = "/v1/health"

# The failures of a call to the model. Any other exception of a turn is a fault of the server.
_MODEL_ERRORS = (AgentRunError, openai.OpenAIError, httpx.HTTPError)


def parse_rate(value: str | None) -> int:
    """The value of `LLMWIKI_API_RATE`: an integer above 0; `DEFAULT_RATE` when it is unset or blank.

    Raises:
        ValueError: any other value. The text says what the variable takes.
    """
    text = (value or "").strip()
    if not text:
        return DEFAULT_RATE
    if not text.isdecimal() or int(text) == 0:
        raise ValueError(f"{RATE_VARIABLE} must be an integer greater than 0, and not {text!r}")
    return int(text)


def _error(status: int, code: str, message: str, headers: dict[str, str] | None = None) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status, headers=headers)


# ── Key and rate limit ───────────────────────────────────────────────────────

class RateLimit:
    """At most `rate` questions in any window of `RATE_WINDOW` seconds.

    `take` has no `await`, so two requests of the event loop cannot take the same place.
    """

    def __init__(self, rate: int, clock: Callable[[], float]) -> None:
        self.rate = rate
        self._clock = clock
        self._taken: deque[float] = deque()

    def take(self) -> int:
        """Count one question and return 0; over the limit, count nothing and return the
        seconds to wait."""
        now = self._clock()
        while self._taken and now - self._taken[0] >= RATE_WINDOW:
            self._taken.popleft()
        if len(self._taken) >= self.rate:
            return max(1, math.ceil(self._taken[0] + RATE_WINDOW - now))
        self._taken.append(now)
        return 0


class Guard:
    """Check the key and the rate limit before FastAPI reads the body, and log each request.

    A request without the key receives 401 whatever its route and its body, and it does not
    count for the rate limit. `health` asks for no key.
    """

    def __init__(self, app: ASGIApp, *, key: str, limit: RateLimit) -> None:
        self.app = app
        self._key = key.encode()
        self._limit = limit

    def _authorized(self, scope: Scope) -> bool:
        value = next((v for name, v in scope["headers"] if name == b"authorization"), b"")
        scheme, _, token = value.partition(b" ")
        return scheme.lower() == b"bearer" and hmac.compare_digest(token.strip(), self._key)

    def _refusal(self, scope: Scope) -> JSONResponse | None:
        if scope["path"] == HEALTH_PATH:
            return None
        if not self._authorized(scope):
            logger.warning("rejected a request without the right key")
            return _error(401, "unauthorized", "Send the key of the server: Authorization: Bearer <key>.",
                          {"WWW-Authenticate": "Bearer"})
        if scope["path"] == ANSWERS_PATH and scope["method"] == "POST":
            wait = self._limit.take()
            if wait:
                return _error(429, "rate_limited", f"Too many questions. Try again in {wait} seconds.",
                              {"Retry-After": str(wait)})
        return None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = time.monotonic()
        status = 0

        async def record(message: ASGIMessage) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        refusal = self._refusal(scope)
        await (refusal or self.app)(scope, receive, record)
        logger.info("%s %s: %d in %d ms", scope["method"], scope["path"], status,
                    (time.monotonic() - started) * 1000)


# ── Conversations ────────────────────────────────────────────────────────────

@dataclass
class Conversation:
    """The messages of one conversation; `busy` while a question of it is being answered."""

    messages: list[Message] = field(default_factory=list)
    busy: bool = False


class Conversations:
    """The conversations in memory, from the one unused for the longest time to the last used.

    At most `MAX_CONVERSATIONS`. A conversation with a question in progress is never
    dropped, so the number goes over the maximum only if all the others are busy.
    """

    def __init__(self) -> None:
        self._all: OrderedDict[str, Conversation] = OrderedDict()

    def __len__(self) -> int:
        return len(self._all)

    def get(self, conversation_id: str) -> Conversation | None:
        conversation = self._all.get(conversation_id)
        if conversation is not None:
            self._all.move_to_end(conversation_id)
        return conversation

    def keep(self, conversation_id: str, conversation: Conversation) -> None:
        """Store a conversation that has just been answered, and drop the oldest ones."""
        self._all[conversation_id] = conversation
        self._all.move_to_end(conversation_id)
        while len(self._all) > MAX_CONVERSATIONS:
            oldest = next((i for i, c in self._all.items() if not c.busy), None)
            if oldest is None:
                return
            del self._all[oldest]


# ── The request and the answer ───────────────────────────────────────────────

class Question(BaseModel):
    """The body of `POST /v1/answers`."""

    model_config = ConfigDict(extra="forbid")

    question: str = Field(max_length=MAX_QUESTION_CHARS)
    conversation_id: str | None = None

    @field_validator("question")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("the question is blank")
        return value


def _invalid(exc: RequestValidationError) -> str:
    """What is wrong with the body, without the values that the client sent: a message must
    not echo the question."""
    problems = []
    for error in exc.errors():
        place = error["loc"][1] if len(error["loc"]) > 1 else None
        if error["type"] == "extra_forbidden":
            problems.append("the body has an unknown field")
        else:
            problems.append(f"{place if place in Question.model_fields else 'body'}: {error['msg']}")
    return "; ".join(dict.fromkeys(problems))


def refusal(result: chat_service.ChatResult) -> dict[str, Any] | None:
    """The `RefusalCause` value of a refusal and the titles of the pages it suggests, or
    None for an answer.

    Each refusal node (`R_…`, `domain/chat/workflow/catalog.py`) records both in the path
    of the turn, the model's own refusal included (R_MODEL). The text is not read.
    """
    return next(({"cause": step["attributes"]["cause"], "suggestions": list(step["attributes"].get("suggestions", ()))}
                 for step in reversed(result.path)
                 if step["node"].startswith("R_") and "cause" in step["attributes"]), None)


def _source(wiki: Wiki, label: str) -> dict[str, str]:
    """The id and title of the page of a passage label. A wiki page has its page id
    (`concepts/x`); a source document and a dataset keep their label."""
    path = label.lstrip("/")
    if path.startswith("wiki/") and path.endswith(".md"):
        page = path.removeprefix("wiki/").removesuffix(".md")
        return {"id": page, "title": page_title(read_page(wiki, page), page)}
    return {"id": path, "title": path.rsplit("/", 1)[-1]}


# How the result of a calculation tool names its data files: with their path, as the
# nutrition tools do, or with the category in the first cell of each row, as
# `estimar_alternativas` does.
_DATA_FILE = re.compile(r"datasets/([^\s/]+)\.md")
_FIRST_CELL = re.compile(r"^\|\s*([^|\n]+?)\s*\|", re.MULTILINE)


def _data_files(wiki: Wiki, passage: ContextPassage) -> list[str]:
    """The data files that the result of a tool comes from; none for any other passage.

    The result of a calculation tool is a passage named after the tool, which is not a
    source. Its text names the data files, and only the files of the wiki count."""
    if passage.tool is None:
        return []
    if passage.page != passage.tool:
        return [passage.page] if passage.page.startswith("datasets/") else []
    names = _DATA_FILE.findall(passage.text) or _FIRST_CELL.findall(passage.text)
    known = set(LocalMarkdownSource(wiki.path / "datasets").categories())
    return [f"datasets/{name}.md" for name in dict.fromkeys(names) if name in known]


def sources(wiki: Wiki, result: chat_service.ChatResult) -> dict[str, Any]:
    """The pages of the answer. `determined` is True when they are the pages of the valid
    citation marks, and False when they are the pages that the model received. The data
    files of the tools that the model called are in both. A refusal has no page."""
    if refusal(result):
        return {"determined": False, "pages": []}
    cited = result.citations.pages() if result.citations else []
    received = [p.page for p in result.context if p.page and p.page != p.tool]
    labels = (cited or received) + [name for p in result.context for name in _data_files(wiki, p)]
    pages = [_source(wiki, label) for label in labels]
    return {"determined": bool(cited), "pages": list({page["id"]: page for page in pages}.values())}


def _payload(wiki: Wiki, conversation_id: str, result: chat_service.ChatResult) -> dict[str, Any]:
    refused = refusal(result)
    # The conversation keeps the answer as the chat wrote it: only the client reads this text.
    answer = for_client(result.answer, RefusalCause(refused["cause"]), wiki.language) if refused else result.answer
    text = without_wiki_references(answer) or answer
    figures = result.figures.unsupported() if result.figures else ()
    return {
        "conversation_id": conversation_id,
        "answer": text,
        "refusal": refused,
        "sources": sources(wiki, result),
        "unsupported_figures": [finding.figure.text for finding in figures],
        "tokens": {"input": result.input_tokens, "output": result.output_tokens},
    }


def _search(state: AppState, entry: OpenWiki) -> str:
    """The search mode of the wiki, or the search by words when the vectors cannot be
    used, as `web/routes/chat.py` does."""
    searching = search_mode(load_config(entry.wiki.path).vectors.search)
    if searching != LEXICAL and state.vector_search_problem(entry):
        searching = LEXICAL
    return searching


async def _turn(state: AppState, entry: OpenWiki, history: list[Message],
                conversation_id: str) -> chat_service.ChatResult:
    agents = state.get_agents(entry)
    search = await asyncio.to_thread(_search, state, entry)
    embedder = state.get_embedder() if search != retrieval.LEXICAL else None
    return await chat_service.chat_turn_with_context(
        entry.wiki, agents, history, mode=chat_service.PRE_RETRIEVAL,
        conversation_id=conversation_id, search=search, embedder=embedder,
        directive=load_prompt("client_answer", entry.wiki.language))


class ClientGone(Exception):
    """The client closed the connection before the answer was ready."""


async def _disconnected(request: Request) -> None:
    while (await request.receive())["type"] != "http.disconnect":
        pass


async def _unless_gone(request: Request, work: Coroutine[Any, Any, chat_service.ChatResult]):
    """The result of `work`, which is cancelled when the client disconnects: nobody would
    read the answer, and the conversation would stay busy until the model ends."""
    turn = asyncio.create_task(work)
    gone = asyncio.create_task(_disconnected(request))
    try:
        await asyncio.wait({turn, gone}, return_when=asyncio.FIRST_COMPLETED)
        if not turn.done():
            raise ClientGone
        return turn.result()
    finally:
        turn.cancel()
        gone.cancel()
        await asyncio.gather(turn, gone, return_exceptions=True)


def _log_failure(exc: Exception) -> None:
    """Log a failed turn. ERROR has the types and the HTTP status of the model, and no
    message: the message of a model error can quote the question. For a fault of the server
    it also has the place in the code. DEBUG has the whole traceback."""
    root: BaseException = exc
    while (cause := root.__cause__ or root.__context__) is not None:
        root = cause
    kind = type(exc).__name__
    if (status := getattr(exc, "status_code", None)) is not None:
        kind += f" (HTTP {status})"
    if root is not exc:
        kind += f", caused by {type(root).__name__}"
        # A connection error says why the model cannot be reached, and holds no request text.
        if type(root).__module__.startswith(("httpx", "httpcore")) or isinstance(root, OSError):
            kind += f": {root}"
    if not isinstance(exc, _MODEL_ERRORS):
        kind += "\n" + "".join(traceback.format_tb(exc.__traceback__)).rstrip()
    logger.error("the turn failed: %s", kind)
    logger.debug("the turn failed", exc_info=exc)


# ── The application ──────────────────────────────────────────────────────────

def create_api(wiki: Wiki, *, key: str, settings: WebSettings | None = None, rate: int = DEFAULT_RATE,
               agents_factory: AgentsFactory | None = None, embedder: Embedder | None = None,
               clock: Callable[[], float] = time.monotonic) -> FastAPI:
    """Build the API of one wiki, with its own empty conversations.

    Args:
        wiki: The open wiki.
        key: The key that each request carries. It cannot be blank.
        settings: The model settings; None reads `.env` and the environment, as the web does.
        rate: Questions accepted per minute.
        agents_factory: Builds the chat agents; a test passes simulated ones.
        embedder: The embedding model of the vector search; the local one by default.
        clock: The seconds that the rate limit reads; a test passes its own.

    Raises:
        ValueError: `key` is blank.
    """
    if not key.strip():
        raise ValueError(f"the API needs a key: set {KEY_VARIABLE}")
    app = FastAPI(title="llmwiki-api", docs_url=None, redoc_url=None, openapi_url=None, redirect_slashes=False)
    state = AppState(settings or WebSettings.from_env(), agents_factory, None, embedder)
    entry = OpenWiki(wiki=wiki)
    conversations = Conversations()
    app.state.web = state
    app.state.conversations = conversations
    app.add_middleware(Guard, key=key.strip(), limit=RateLimit(rate, clock))

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError) -> JSONResponse:
        return _error(422, "invalid_request", _invalid(exc))

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = {404: "not_found", 405: "method_not_allowed"}.get(exc.status_code, "invalid_request")
        return _error(exc.status_code, code, str(exc.detail), dict(exc.headers or {}))

    @app.get(HEALTH_PATH)
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post(ANSWERS_PATH)
    async def answers(body: Question, request: Request) -> JSONResponse:
        if body.conversation_id is None:
            conversation_id, conversation = uuid.uuid4().hex, Conversation()
        else:
            conversation_id = body.conversation_id
            found = conversations.get(conversation_id)
            if found is None:
                return _error(404, "conversation_not_found", "That conversation does not exist.")
            conversation = found
        if conversation.busy:
            return _error(409, "conversation_busy", "That conversation has a question in progress.")
        # No `await` between the test above and this line: a second request finds it busy.
        conversation.busy = True
        try:
            question = Message("user", body.question)
            history = [*conversation.messages, question]
            result = await _unless_gone(request, _turn(state, entry, history, conversation_id))
            payload = _payload(wiki, conversation_id, result)
            answer = Message("assistant", result.answer, chat_service.PRE_RETRIEVAL, result.context,
                             result.raw_answer, result.path, result.input_tokens, result.output_tokens,
                             result.figures, retrieved=result.retrieved, citations=result.citations)
            # The question enters the conversation only with its answer.
            conversation.messages += [question, answer]
            conversations.keep(conversation_id, conversation)
        except ClientGone:
            logger.info("the client disconnected: the turn was cancelled")
            return _error(499, "client_closed", "The client closed the connection.")   # nobody reads it
        except LLMNotConfigured as exc:
            logger.error("%s", exc)    # the names of the missing variables, no value
            return _error(503, "model_not_configured", "The model is not configured on this server.")
        except _MODEL_ERRORS as exc:
            _log_failure(exc)
            return _error(502, "model_error", "The model could not answer. The log of the server has the detail.")
        except Exception as exc:  # noqa: BLE001 — the client receives JSON, the log the detail
            _log_failure(exc)
            return _error(500, "internal_error", "The server could not answer. Its log has the detail.")
        finally:
            conversation.busy = False
        logger.info("answered: %s, %d input and %d output tokens",
                    "refusal " + payload["refusal"]["cause"] if payload["refusal"] else "answer",
                    result.input_tokens, result.output_tokens)
        return JSONResponse(payload)

    return app
