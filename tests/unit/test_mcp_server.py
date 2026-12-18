"""The MCP server of a wiki (`services/mcp_server.py`), asked by a real MCP client.

The client starts `scripts/mcp_server.py` as a process and talks to it over stdio, as
Claude Desktop does. Each wiki is a copy of an example. No model and no network.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest
from mcp import Client, MCPError, StdioServerParameters
from mcp.client.stdio import stdio_client

from domain.verify import FakeVerifier, nli

ROOT = Path(__file__).resolve().parents[2]
INVALID_PARAMS = -32602
SCRIPT = ROOT / "scripts" / "mcp_server.py"

WIKI_TOOLS = {"read_wiki_page", "search_wiki_fts", "search_source_chunks"}
TOOLS = {
    "finanzas-argentinas": WIKI_TOOLS | {
        "estimar_alternativas", "tasa_plazo_fijo", "tasa_caucion", "cotizacion_dolar",
        "precio_accion", "rendimiento_fci"},
    "nutrition": WIKI_TOOLS | {
        "query_dataset", "meal_totals", "rank_foods", "grams_for_target", "daily_share"},
    "cuentos-de-hadas": WIKI_TOOLS,
}


@pytest.fixture
def copy_of(tmp_path):
    def copy(name: str) -> Path:
        return Path(shutil.copytree(ROOT / "examples" / name, tmp_path / name,
                                    ignore=shutil.ignore_patterns(".git")))
    return copy


def ask(wiki: Path, conversation, mode: str = "auto"):
    """Run `conversation(client)` against the server of `wiki`, started as a process."""
    # No LLM_* setting reaches the server: it must not need one.
    env = {k: v for k, v in os.environ.items() if not k.startswith(("LLM_", "WIKI_"))}

    async def run():
        server = StdioServerParameters(command=sys.executable, args=[str(SCRIPT), "--wiki", str(wiki)], env=env)
        async with Client(server, mode=mode) as client:
            return await conversation(client)

    return asyncio.run(asyncio.wait_for(run(), 60))


def text_of(result) -> str:
    return "\n".join(c.text for c in result.content)


def content_hashes(wiki: Path) -> dict[str, str]:
    return {str(p.relative_to(wiki)): hashlib.sha256(p.read_bytes()).hexdigest()
            for folder in ("wiki", "sources", "datasets") for p in (wiki / folder).rglob("*") if p.is_file()}


@pytest.mark.parametrize("name", TOOLS)
def test_the_client_sees_the_tools_of_the_wiki_all_read_only(copy_of, name):
    async def conversation(client):
        return (await client.list_tools()).tools

    tools = ask(copy_of(name), conversation)
    # `verify_text` is there only where the optional local verifier is installed.
    assert {t.name for t in tools} == TOOLS[name] | ({"verify_text"} if nli.is_available() else set())
    assert all(t.annotations.read_only_hint for t in tools)
    assert all(t.description for t in tools)


@pytest.mark.parametrize("mode, revision", [("auto", "2026-07-28"), ("legacy", "2025-11-25")])
def test_a_client_of_either_protocol_revision_gets_the_same_server(copy_of, mode, revision):
    async def conversation(client):
        page = await client.call_tool("read_wiki_page", {"path": "wiki/index.md"})
        return client.protocol_version, client.server_info.name, client.instructions, page

    version, name, instructions, page = ask(copy_of("cuentos-de-hadas"), conversation, mode)
    assert (version, name) == (revision, "llmwiki")
    assert "Referencia:" in instructions
    assert not page.is_error and "[wiki page: wiki/index.md]" in text_of(page)


def test_a_print_does_not_reach_the_channel_of_the_protocol(copy_of):
    """A library that prints during a call must not write a line the client cannot read."""
    code = (
        "import asyncio, sys\n"
        f"sys.path.insert(0, {str(ROOT / 'base')!r})\n"
        "import services.mcp_server as m\n"
        "from services.wiki import open_wiki\n"
        "listed = m.list_pages\n"
        "m.list_pages = lambda wiki: (print('NOISE'), listed(wiki))[1]\n"
        "asyncio.run(m.serve_stdio(open_wiki(sys.argv[1])))\n"
    )
    meta = {"io.modelcontextprotocol/protocolVersion": "2026-07-28",
            "io.modelcontextprotocol/clientInfo": {"name": "test", "version": "0"},
            "io.modelcontextprotocol/clientCapabilities": {}}
    request = {"jsonrpc": "2.0", "id": 1, "method": "resources/list", "params": {"_meta": meta}}
    with subprocess.Popen([sys.executable, "-c", code, str(copy_of("cuentos-de-hadas"))], text=True,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as process:
        process.stdin.write(json.dumps(request) + "\n")
        process.stdin.flush()
        answer = json.loads(process.stdout.readline())
        rest, errors = process.communicate(timeout=60)
    assert answer["id"] == 1 and answer["result"]["resources"]
    assert rest == "" and "NOISE" in errors


def test_the_tools_are_the_ones_of_the_chat_agent(copy_of):
    from services.chat import build_agents
    from services.wiki import open_wiki

    for name, expected in TOOLS.items():
        agent = build_agents(open_wiki(copy_of(name)), "http://localhost", "key", "model").agent
        assert set(agent._function_toolset.tools) == expected


def test_finance_calls_return_data_and_write_nothing(copy_of):
    wiki = copy_of("finanzas-argentinas")
    before = content_hashes(wiki)

    async def conversation(client):
        calls = {
            "search_wiki_fts": {"query": "caución"},
            "search_source_chunks": {"query": "caución"},
            "read_wiki_page": {"path": "wiki/concepts/plazo-fijo.md"},
            "estimar_alternativas": {"monto": 1_000_000, "horizonte_meses": 2},
            "tasa_plazo_fijo": {}, "tasa_caucion": {}, "precio_accion": {}, "rendimiento_fci": {},
            "cotizacion_dolar": {"tipo": "MEP"},
        }
        return {name: await client.call_tool(name, args) for name, args in calls.items()}

    results = ask(wiki, conversation)
    assert set(results) == TOOLS["finanzas-argentinas"]
    assert not [name for name, r in results.items() if r.is_error]
    assert "cauciones-bursatiles.md" in text_of(results["search_wiki_fts"])
    assert "[wiki page: wiki/concepts/plazo-fijo.md]" in text_of(results["read_wiki_page"])
    assert "| MEP | venta |" in text_of(results["cotizacion_dolar"])
    assert "ganancia" in text_of(results["estimar_alternativas"])
    assert content_hashes(wiki) == before


def test_nutrition_calls_return_data_and_write_nothing(copy_of):
    wiki = copy_of("nutrition")
    before = content_hashes(wiki)

    async def conversation(client):
        ranked = await client.call_tool("rank_foods", {"metric": "protein", "top": 1})
        food = text_of(ranked).split("| 1 | ")[1].split(" |")[0]
        others = {
            "query_dataset": {"categoria": "legumes"},
            "meal_totals": {"items": [{"food": food, "grams": 100}]},
            "grams_for_target": {"food": food, "metric": "protein", "target": 10},
            "daily_share": {"food": food, "grams": 100, "nutrient": "calcium"},
        }
        return {name: await client.call_tool(name, args) for name, args in others.items()}

    results = ask(wiki, conversation)
    assert not [name for name, r in results.items() if r.is_error]
    assert "datasets/" in text_of(results["meal_totals"])
    assert content_hashes(wiki) == before


def test_bad_calls_are_errors_the_client_can_read(copy_of):
    async def conversation(client):
        with pytest.raises(MCPError) as unknown:
            await client.call_tool("write_page", {})
        assert unknown.value.code == INVALID_PARAMS and "unknown tool" in unknown.value.message
        return [await client.call_tool("cotizacion_dolar", {"tipo": "no existe"}),
                await client.call_tool("estimar_alternativas", {"monto": 1000}),
                await client.call_tool("search_wiki_fts", {"query": "dólar"})]

    value, missing, good = ask(copy_of("finanzas-argentinas"), conversation)
    assert value.is_error and "MEP" in text_of(value)
    assert missing.is_error and "horizonte_meses" in text_of(missing)
    assert not good.is_error                     # the server is still answering


def test_pages_are_resources_and_stay_inside_the_wiki(copy_of):
    wiki = copy_of("cuentos-de-hadas")
    (wiki / "secret.md").write_text("SECRET", encoding="utf-8")

    async def conversation(client):
        listed = (await client.list_resources()).resources
        page = next(r for r in listed if r.name.startswith("concepts/"))
        content = (await client.read_resource(page.uri)).contents[0]
        refused = []
        for uri in ("wiki:///../secret", "wiki:///%2e%2e/secret", "wiki:///..%2Fsecret",
                    "wiki:///concepts/missing", "file:///etc/hosts"):
            with pytest.raises(MCPError) as error:
                await client.read_resource(uri)
            refused.append(str(error.value))
            assert error.value.code == INVALID_PARAMS and error.value.data == {"uri": uri}
        escaped = await client.call_tool("read_wiki_page", {"path": "wiki/../secret.md"})
        return listed, page, content, refused, escaped

    listed, page, content, refused, escaped = ask(wiki, conversation)
    assert len(listed) == len(list((wiki / "wiki").rglob("*.md")))
    assert content.mime_type == "text/markdown"
    assert content.text == (wiki / "wiki" / f"{page.name}.md").read_text(encoding="utf-8")
    assert "SECRET" not in "".join(refused) + text_of(escaped)


@pytest.mark.parametrize("name, cite, dataset_rule", [
    ("finanzas-argentinas", "Referencia:", False),   # finance replaces query_dataset
    ("nutrition", "Reference:", True),
    ("cuentos-de-hadas", "Referencia:", False),
])
def test_instructions_and_prompt_speak_the_language_of_the_wiki(copy_of, name, cite, dataset_rule):
    async def conversation(client):
        prompts = (await client.list_prompts()).prompts
        prompt = await client.get_prompt("answer_from_wiki", {"question": "¿Qué es esto?"})
        with pytest.raises(MCPError) as error:
            await client.get_prompt("answer_from_wiki", {"question": " "})
        assert error.value.code == INVALID_PARAMS
        return client.server_info, client.instructions, prompts, prompt.messages[0].content.text

    server, instructions, prompts, text = ask(copy_of(name), conversation)
    assert server.name == "llmwiki"
    assert f'version = "{server.version}"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert cite in instructions
    # The prompt of a domain says that the chat appends the table; nothing appends it here.
    assert re.search("no agrega nada a tu respuesta|adds nothing to your answer", instructions)
    assert ("query_dataset" in instructions) is dataset_rule
    assert [p.name for p in prompts] == ["answer_from_wiki"]
    assert text == f"{instructions}\n\n¿Qué es esto?"


@pytest.mark.parametrize("folders", [[], ["wiki"]])
def test_a_folder_that_is_not_a_wiki_is_refused_and_not_written(tmp_path, folders):
    for folder in folders:
        (tmp_path / folder).mkdir()
    done = subprocess.run([sys.executable, str(SCRIPT), "--wiki", str(tmp_path)],
                          capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
    assert done.returncode == 2
    assert "is not a wiki" in done.stderr and done.stdout == ""
    assert sorted(p.name for p in tmp_path.rglob("*")) == folders


def test_verify_text_marks_the_sentence_no_page_supports(copy_of):
    from services.mcp_server import build_server
    from services.wiki import open_wiki

    wiki = open_wiki(copy_of("cuentos-de-hadas"))
    (wiki.wiki_dir / "concepts" / "puente.md").write_text(
        "# Puente\n\nEl puente de piedra cruza el río junto al molino.\n", encoding="utf-8")
    text = "El puente de piedra cruza el río junto al molino. Los astronautas comieron helado en Saturno."

    async def conversation():
        async with Client(build_server(wiki, FakeVerifier())) as client:
            return await client.call_tool("verify_text", {"text": text})

    result = asyncio.run(conversation())
    lines = [line for line in text_of(result).splitlines() if line.startswith("- ")]
    assert not result.is_error and len(lines) == 2
    assert lines[0].startswith("- [supported by wiki/concepts/puente.md] El puente")
    assert lines[1].startswith("- [NOT SUPPORTED by any page] Los astronautas")


def test_two_calls_to_verify_text_run_one_after_the_other(copy_of):
    """Each call keeps the local model busy for seconds: two at once would compete for it."""
    from services.mcp_server import build_server
    from services.wiki import open_wiki

    class Slow(FakeVerifier):
        running = most = 0

        def entailment(self, *args, **kwargs):
            self.running += 1
            self.most = max(self.most, self.running)
            time.sleep(0.2)
            self.running -= 1
            return super().entailment(*args, **kwargs)

    verifier = Slow()

    async def conversation():
        async with Client(build_server(open_wiki(copy_of("cuentos-de-hadas")), verifier)) as client:
            call = {"text": "El lobo sopló la casa de paja."}
            return await asyncio.gather(*(client.call_tool("verify_text", call) for _ in range(2)))

    results = asyncio.run(conversation())
    assert not any(r.is_error for r in results)
    assert len(verifier.calls) >= 2 and verifier.most == 1


def test_without_a_verifier_there_is_no_verify_text(copy_of):
    from services.mcp_server import build_server
    from services.wiki import open_wiki

    async def conversation():
        async with Client(build_server(open_wiki(copy_of("cuentos-de-hadas")))) as client:
            return {t.name for t in (await client.list_tools()).tools}

    assert asyncio.run(conversation()) == WIKI_TOOLS


@pytest.mark.parametrize("level, shows_arguments", [("INFO", False), ("DEBUG", True)])
def test_the_log_follows_each_request_on_stderr(copy_of, tmp_path, level, shows_arguments):
    server = StdioServerParameters(command=sys.executable, args=[
        str(SCRIPT), "--wiki", str(copy_of("finanzas-argentinas")), "--log-level", level])
    path = tmp_path / "stderr.log"

    async def run(errlog):
        async with Client(stdio_client(server, errlog=errlog)) as client:
            await client.call_tool("cotizacion_dolar", {"tipo": "MEP"})
            await client.call_tool("cotizacion_dolar", {"tipo": "Bitcoin"})
            with pytest.raises(MCPError):
                await client.read_resource("wiki:///concepts/missing")

    with path.open("w", encoding="utf-8") as errlog:
        asyncio.run(asyncio.wait_for(run(errlog), 60))
    log = path.read_text(encoding="utf-8")
    assert "waits for a client on stdio" in log and "protocol 2026-07-28" in log
    assert re.search(r'request (\S+): tools/call "cotizacion_dolar"\n(.*DEBUG.*\n)?.*request \1: ok in \d+ ms, \d+ char', log)
    assert re.search(r"WARNING .* tool error in \d+ ms: .tipo must be one of", log)
    assert re.search(r"WARNING .* rejected in \d+ ms, code -32602: .page not found", log)
    # The arguments and the results can be private: only DEBUG writes them.
    assert ('arguments {"tipo": "MEP"}' in log) is shows_arguments
    assert ("ambito.com" in log) is shows_arguments


def test_a_defect_of_a_tool_leaves_its_traceback_in_the_log(copy_of, caplog):
    from services.mcp_server import build_server
    from services.wiki import open_wiki

    class Broken(FakeVerifier):
        def entailment(self, *args, **kwargs):
            raise RuntimeError("the model is broken")

    async def conversation():
        async with Client(build_server(open_wiki(copy_of("cuentos-de-hadas")), Broken())) as client:
            return await client.call_tool("verify_text", {"text": "El lobo sopló la casa de paja."})

    with caplog.at_level(logging.INFO, logger="services.mcp_server"):
        result = asyncio.run(conversation())
    assert result.is_error and "the model is broken" in text_of(result)
    failed = [r for r in caplog.records if r.message == "tool verify_text failed"]
    assert len(failed) == 1 and failed[0].exc_info


def test_the_search_tools_use_the_search_mode_of_the_wiki(copy_of):
    from domain.vectors import store
    from services.mcp_server import build_server
    from services.wiki import open_wiki
    from tests.helpers.embedding import FakeEmbedder

    if not store.extension_loads():
        pytest.skip("sqlite-vec does not load in this Python")
    path = copy_of("cuentos-de-hadas")
    config = path / "wiki_config.toml"
    wiki, embedder = open_wiki(path), FakeEmbedder()
    store.embed_missing(wiki.db_path, embedder)

    async def conversation():
        async with Client(build_server(wiki, embedder=embedder)) as client:
            return text_of(await client.call_tool("search_source_chunks", {"query": "castigaron"}))

    assert "by meaning" not in asyncio.run(conversation())
    config.write_text(config.read_text(encoding="utf-8") + '\n[vectors]\nsearch = "vector"\n', encoding="utf-8")
    assert "by meaning" in asyncio.run(conversation())
