"""The MCP server of a wiki over HTTP: the transport, the fixed token and the start-up checks.

Each test starts `scripts/mcp_server.py --http` as a process on a free port of this machine,
and asks it with a real MCP client or with plain HTTP. No model and no external network.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx2
import pytest
from mcp import Client, StdioServerParameters
from mcp.client.streamable_http import streamable_http_client

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "mcp_server.py"
TOKEN = "right-token-5f1c"
WRONG = "wrong-token-9a2e"
AUTH_SERVER = "https://auth.example.com"


@pytest.fixture
def wiki(tmp_path):
    return Path(shutil.copytree(ROOT / "examples" / "finanzas-argentinas", tmp_path / "wiki",
                                ignore=shutil.ignore_patterns(".git")))


def environment(token: str | None) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("LLM_", "WIKI_", "LLMWIKI_"))}
    return env if token is None else env | {"LLMWIKI_MCP_TOKEN": token}


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@contextlib.contextmanager
def serving(wiki: Path, log: Path, *options: str, token: str | None = None):
    """The address of a server that already accepts connections."""
    port = free_port()
    command = [sys.executable, str(SCRIPT), "--wiki", str(wiki), "--http", "--port", str(port), *options]
    with log.open("w", encoding="utf-8") as stderr:
        process = subprocess.Popen(command, env=environment(token), stdout=subprocess.DEVNULL, stderr=stderr)
        try:
            deadline = time.monotonic() + 60
            while True:
                with contextlib.suppress(OSError), socket.create_connection(("127.0.0.1", port), timeout=1):
                    break
                if process.poll() is not None or time.monotonic() > deadline:
                    pytest.fail(f"the server did not start: {log.read_text(encoding='utf-8')}")
                time.sleep(0.05)
            yield f"http://127.0.0.1:{port}/mcp"
        finally:
            process.terminate()
            process.wait(timeout=30)


def ask(url: str, conversation, *, token: str | None = None, mode: str = "auto"):
    headers = {"Authorization": f"Bearer {token}"} if token else {}

    async def run():
        async with httpx2.AsyncClient(headers=headers, timeout=60) as http:
            async with Client(streamable_http_client(url, http_client=http), mode=mode) as client:
                return await conversation(client)

    return asyncio.run(asyncio.wait_for(run(), 60))


async def offer(client):
    """All that the server offers: instructions, tools, resources and prompts."""
    return (client.instructions, (await client.list_tools()).tools,
            (await client.list_resources()).resources, (await client.list_prompts()).prompts)


@pytest.mark.parametrize("mode, revision", [("auto", "2026-07-28"), ("legacy", "2025-11-25")])
def test_http_offers_the_same_as_stdio(wiki, tmp_path, mode, revision):
    async def conversation(client):
        return client.protocol_version, await offer(client), await client.call_tool(
            "cotizacion_dolar", {"tipo": "MEP"})

    async def over_stdio():
        server = StdioServerParameters(command=sys.executable, args=[str(SCRIPT), "--wiki", str(wiki)],
                                       env=environment(None))
        async with Client(server, mode=mode) as client:
            return await conversation(client)

    expected = asyncio.run(asyncio.wait_for(over_stdio(), 60))
    with serving(wiki, tmp_path / "log") as url:
        answer = ask(url, conversation, mode=mode)
    assert answer[0] == revision
    assert answer[1] == expected[1]
    assert not answer[2].is_error and answer[2].content == expected[2].content


def test_only_the_right_token_enters_and_the_log_holds_no_token(wiki, tmp_path):
    async def conversation(client):
        return await client.call_tool("cotizacion_dolar", {"tipo": "MEP"})

    log = tmp_path / "log"
    with serving(wiki, log, "--log-level", "DEBUG", token=TOKEN) as url:
        missing = httpx2.post(url, json={})
        wrong = httpx2.post(url, json={}, headers={"Authorization": f"Bearer {WRONG}"})
        right = ask(url, conversation, token=TOKEN)
    assert (missing.status_code, wrong.status_code) == (401, 401)
    assert not right.is_error and right.content[0].text
    text = log.read_text(encoding="utf-8")
    assert "cotizacion_dolar" in text and "wrong token" in text
    assert TOKEN not in text and WRONG not in text


def metadata_url(response) -> str | None:
    found = re.search(r'resource_metadata="([^"]+)"', response.headers["www-authenticate"])
    return found and found.group(1)


def test_the_401_leads_to_the_authorization_server(wiki, tmp_path):
    with serving(wiki, tmp_path / "log", "--auth-server", AUTH_SERVER, token=TOKEN) as url:
        address = metadata_url(httpx2.post(url, json={}))
        metadata = httpx2.get(address).json()       # this address asks for no token
    assert metadata["resource"] == url
    assert metadata["authorization_servers"] == [AUTH_SERVER]


def test_without_an_authorization_server_the_401_names_none(wiki, tmp_path):
    with serving(wiki, tmp_path / "log", token=TOKEN) as url:
        assert metadata_url(httpx2.post(url, json={})) is None
        well_known = url.replace("/mcp", "/.well-known/oauth-protected-resource/mcp")
        assert httpx2.get(well_known).status_code == 404


def test_a_request_for_another_host_is_refused_on_this_machine(wiki, tmp_path):
    """A page open in the browser must not reach the server through a domain of its own."""
    with serving(wiki, tmp_path / "log") as url:
        assert httpx2.post(url, json={}, headers={"Host": "evil.example"}).status_code == 421


@pytest.mark.parametrize("options, token, reason", [
    (["--http", "--host", "0.0.0.0"], None, "LLMWIKI_MCP_TOKEN"),
    (["--http", "--host", "0.0.0.0"], "  ", "LLMWIKI_MCP_TOKEN"),
    (["--http", "--auth-server", AUTH_SERVER], None, "LLMWIKI_MCP_TOKEN"),
    (["--http", "--host", "0.0.0.0", "--auth-server", AUTH_SERVER], TOKEN, "0.0.0.0"),
    (["--http", "--auth-server", "auth.example.com"], TOKEN, "https://"),
    (["--port", "9000"], None, "--http"),
    (["--host", "127.0.0.1"], None, "--http"),
    (["--auth-server", AUTH_SERVER], TOKEN, "--http"),
])
def test_an_unsafe_or_useless_start_is_refused(wiki, options, token, reason):
    done = subprocess.run([sys.executable, str(SCRIPT), "--wiki", str(wiki), *options], env=environment(token),
                          capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
    assert done.returncode == 2
    assert reason in done.stderr and "Traceback" not in done.stderr
    assert TOKEN not in done.stderr and not done.stdout
