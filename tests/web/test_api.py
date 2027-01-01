"""The answers API (`web/api.py`, `scripts/api_server.py`): simulated agents, no model call."""

from __future__ import annotations

import asyncio
import dataclasses
import importlib.util
import json
import logging
import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic_ai.exceptions import ModelHTTPError
from pydantic_ai.messages import ModelRequest, ToolReturnPart

from domain.chat import preretrieval
from domain.chat.refusal import RefusalCause, fixed_sentence
from domain.extensions.finance_argentina.agent_tool import estimar_alternativas
from domain.extensions.nutrition.tools import MealItem, meal_totals
from domain.prompts import load_prompt
from services.wiki import open_wiki
from tests.web.conftest import WIKI_ID, FakeAgent, fake_agents
from web import api

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "api_server.py"
KEY = "test-api-key"
AUTH = {"Authorization": f"Bearer {KEY}"}
QUESTION = "What happened to Cinderella and her glass slipper?"
OFF_TOPIC = "Quantum chromodynamics gluons?"
ANSWER = "Cinderella lost a glass slipper [P1]."


class RecordingAgent(FakeAgent):
    """A `FakeAgent` that keeps the history it received, and can wait or fail."""

    def __init__(self, output) -> None:
        super().__init__(output)
        self.histories: list[list] = []
        self.hold: asyncio.Event | None = None
        self.cancelled = False
        self.error: Exception | None = None

    async def run(self, prompt, deps, message_history):
        self.histories.append(list(message_history))
        if self.hold is not None:
            try:
                await self.hold.wait()
            except asyncio.CancelledError:
                self.cancelled = True
                raise
        if self.error is not None:
            raise self.error
        return await super().run(prompt, deps, message_history)


class Clock:
    now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def agent():
    return RecordingAgent(ANSWER)


@pytest.fixture
def agents(agent):
    built = fake_agents(ANSWER)
    return type(built)(config=built.config, agent=built.agent, agent_pre_retrieval=agent)


@pytest.fixture
def tales(home):
    return open_wiki(home / WIKI_ID)


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def make_app(tales, settings, agents, clock):
    def make(**options):
        options = {"key": KEY, "settings": settings, "agents_factory": lambda wiki: agents,
                   "clock": clock, **options}
        return api.create_api(tales, **options)
    return make


@pytest.fixture
def app(make_app):
    return make_app()


@pytest.fixture
def client(app):
    return TestClient(app, headers=AUTH)


def run_async(scenario):
    """Run `scenario()` in a thread of its own: in the whole suite, the Playwright tests
    leave an event loop running in the main thread."""
    with ThreadPoolExecutor(1) as pool:
        return pool.submit(lambda: asyncio.run(scenario())).result()


def ask(client, question=QUESTION, conversation_id=None):
    body = {"question": question}
    if conversation_id is not None:
        body["conversation_id"] = conversation_id
    return client.post("/v1/answers", json=body)


def error(response, status, code):
    assert response.status_code == status, response.text
    body = response.json()
    assert set(body) == {"error"} and set(body["error"]) == {"code", "message"}
    assert body["error"]["code"] == code and body["error"]["message"]
    return body["error"]["message"]


# ── Routes and key ───────────────────────────────────────────────────────────

def test_health_needs_no_key_and_says_nothing_of_the_wiki(app):
    response = TestClient(app).get("/v1/health")
    assert response.status_code == 200 and response.json() == {"status": "ok"}


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer wrong"}, {"Authorization": KEY},
                                     {"Authorization": f"Basic {KEY}"}])
def test_a_request_without_the_key_is_refused(app, agent, headers):
    client = TestClient(app, headers=headers)
    for response in (ask(client), client.post("/v1/answers", content=b"not json"), client.get("/w/tales")):
        error(response, 401, "unauthorized")
        assert response.headers["www-authenticate"] == "Bearer"
    assert agent.prompts == []


def test_the_api_has_two_routes_and_none_of_the_web_application(app, client):
    assert {route.path for route in app.routes} == {"/v1/health", "/v1/answers"}
    for path in ("/", "/docs", "/redoc", "/openapi.json", f"/w/{WIKI_ID}", f"/w/{WIKI_ID}/chat",
                 "/v1/health/", "/static/app.css"):
        error(client.get(path), 404, "not_found")
    response = client.get("/v1/answers")
    error(response, 405, "method_not_allowed")
    assert response.headers["allow"] == "POST"


# ── The request ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("body", [
    {}, {"question": ""}, {"question": "  \n "}, {"question": "secret-word " * 400},
    {"question": 7}, {"question": "secret-word", "mode": "agent"}, {"question": "x", "secret-word": 1},
    {"question": "x", "conversation_id": ["secret-word"]}, ["secret-word"],
])
def test_a_bad_body_is_refused_without_echoing_it(client, agent, body):
    response = client.post("/v1/answers", json=body)
    error(response, 422, "invalid_request")
    assert "secret-word" not in response.text
    assert agent.prompts == []


def test_a_body_that_is_not_json_is_refused_without_echoing_it(client):
    response = client.post("/v1/answers", content=b'{"question": secret-word', headers={"Content-Type": "application/json"})
    error(response, 422, "invalid_request")
    assert "secret-word" not in response.text


def test_a_question_of_the_maximum_length_is_accepted(client):
    assert ask(client, QUESTION.ljust(api.MAX_QUESTION_CHARS, "?")).status_code == 200


# ── The answer ───────────────────────────────────────────────────────────────

def test_an_answer_with_its_cited_pages_and_tokens(client, agent):
    agent.tokens = (11, 7)
    body = ask(client).json()
    assert set(body) == {"conversation_id", "answer", "refusal", "sources", "unsupported_figures", "tokens",
                         "recorded"}
    assert len(body["conversation_id"]) == 32
    assert body["answer"] == "Cinderella lost a glass slipper."    # no reference line: `sources` has it
    assert body["refusal"] is None
    assert body["sources"]["determined"] is True
    assert [set(page) for page in body["sources"]["pages"]] == [{"id", "title"}]
    assert body["sources"]["pages"][0]["id"].startswith(("concepts/", "summaries/"))
    assert body["unsupported_figures"] == []
    assert body["tokens"] == {"input": 11, "output": 7}


@pytest.mark.parametrize("output", ["Cinderella lost a glass slipper.", "Cinderella lost a glass slipper [P99]."])
def test_without_a_valid_mark_the_sources_are_the_pages_the_model_received(client, agent, output):
    agent.output = output
    found = ask(client).json()["sources"]
    assert ask(client).json()["answer"] == "Cinderella lost a glass slipper."
    assert found["determined"] is False
    assert {"id": "concepts/cinderella", "title": "Cinderella"} in found["pages"]


def test_an_invented_figure_is_reported_and_the_answer_is_not_blocked(client, agent):
    agent.output = "Cinderella lost 37 slippers [P1]."
    body = ask(client).json()
    assert body["unsupported_figures"] == ["37"]
    assert "37 slippers" in body["answer"] and body["refusal"] is None


def calls_a_tool(agent, monkeypatch, name, text):
    """The run of the model holds one call to the tool `name`, which returned `text`."""
    part = ToolReturnPart(tool_name=name, content=text, tool_call_id="call-1")
    monkeypatch.setattr(agent, "_messages", lambda: [ModelRequest(parts=[part])])


def copy_datasets(wiki, example):
    shutil.copytree(ROOT / "examples" / example / "datasets", wiki.path / "datasets", dirs_exist_ok=True)


def source_ids(body):
    return [page["id"] for page in body["sources"]["pages"]]


# The two outputs of the model: without a citation mark, and with a valid one.
MARKED = pytest.mark.parametrize(("output", "determined"), [("These are the options.", False), (ANSWER, True)])


@MARKED
def test_a_comparison_of_investments_lists_its_data_files(client, agent, tales, monkeypatch, output, determined):
    """The sources of this answer were empty: the result names each file only by its category."""
    copy_datasets(tales, "finanzas-argentinas")
    text = estimar_alternativas(SimpleNamespace(deps=tales.db_path), 1_000_000, 1)
    calls_a_tool(agent, monkeypatch, "estimar_alternativas", text)
    agent.output = output
    body = ask(client).json()
    assert "Banco Provincia" in body["answer"] and body["sources"]["determined"] is determined
    assert {i for i in source_ids(body) if i.startswith("datasets/")} == {
        "datasets/plazo_fijo.md", "datasets/fci_money_market.md", "datasets/caucion.md", "datasets/acciones.md"}
    assert "estimar_alternativas" not in source_ids(body)


@MARKED
def test_a_calculation_lists_only_the_data_files_it_used(client, agent, tales, monkeypatch, output, determined):
    copy_datasets(tales, "nutrition")
    text = meal_totals(SimpleNamespace(deps=tales.db_path), [MealItem(food="Whole milk", grams=200)])
    calls_a_tool(agent, monkeypatch, "meal_totals", text)
    agent.output = output
    body = ask(client).json()
    assert body["sources"]["determined"] is determined
    assert [i for i in source_ids(body) if i.startswith("datasets/")] == ["datasets/dairy.md"]


def test_a_tool_result_that_names_no_file_of_the_wiki_adds_no_source(client, agent, monkeypatch):
    calls_a_tool(agent, monkeypatch, "meal_totals", "| Food |\n|---|\n| Milk |\n\nSources: datasets/invented.md")
    assert not [i for i in source_ids(ask(client).json()) if "invented" in i or "Milk" in i or "meal" in i]


# ── Refusals: one test for each cause of the pre-retrieval mode ──────────────

def refused(client, question, cause):
    body = ask(client, question).json()
    assert body["refusal"] and body["refusal"]["cause"] == cause.value, body
    assert "wiki" not in body["answer"] and ".md" not in body["answer"] and "model" not in body["answer"]
    assert body["sources"] == {"determined": False, "pages": []}
    assert body["unsupported_figures"] == []
    return body


def test_an_off_topic_question_is_refused_without_a_model_call(client, agent):
    body = refused(client, OFF_TOPIC, RefusalCause.NOT_IN_ROSTER)
    assert body["tokens"] == {"input": 0, "output": 0}
    assert agent.prompts == []


def test_a_term_of_the_blacklist(client, agents):
    agents.config.blacklist = ["bitcoin"]
    refused(client, "Did Cinderella buy bitcoin?", RefusalCause.BLACKLIST)


def test_a_topic_of_the_wiki_with_no_text(client, agents):
    agents.config.data_aliases = {"Rumpelstiltskin": ["zorblax"]}
    refused(client, "Zorblax?", RefusalCause.NOTHING_FOUND)


def only_fragments(monkeypatch):
    """The wiki search finds nothing, and the source search one fragment of a document."""
    monkeypatch.setattr(preretrieval, "named_pages", lambda *a, **k: ([], [], []))
    monkeypatch.setattr(preretrieval, "retrieve_wiki", lambda *a, **k: [])
    monkeypatch.setattr(preretrieval, "retrieve_source_chunks",
                        lambda *a, **k: ["[Cinderella.pdf]\nThe carriage turned into a pumpkin at midnight."])


def test_an_answer_not_grounded_in_the_source_document(client, agent, monkeypatch):
    only_fragments(monkeypatch)
    agent.output = "Volcanoes erupt molten basalt periodically."
    refused(client, QUESTION, RefusalCause.UNSUPPORTED)


def test_a_source_document_is_listed_with_its_file_name(client, agent, monkeypatch):
    only_fragments(monkeypatch)
    agent.output = "The carriage turned into a pumpkin at midnight [P1]."
    assert ask(client).json()["sources"] == {
        "determined": True, "pages": [{"id": "Cinderella.pdf", "title": "Cinderella.pdf"}]}


def test_a_data_question_with_no_evidence(client, agent, monkeypatch):
    only_fragments(monkeypatch)
    monkeypatch.setattr(preretrieval, "advisory_intent", lambda *a: True)
    refused(client, OFF_TOPIC, RefusalCause.UNGROUNDED)
    assert agent.prompts


def test_the_refusal_of_the_model_gives_its_suggestions_apart(client, agent):
    agent.output = fixed_sentence("en")
    body = refused(client, QUESTION, RefusalCause.MODEL)
    assert body["answer"] == "I have no information to answer that question."
    assert "Cinderella" in body["refusal"]["suggestions"]


def test_the_warning_of_an_answer_stays(client, agent, monkeypatch):
    """The client must see the doubt, in words that do not name the wiki."""
    only_fragments(monkeypatch)
    agent.output = "The carriage turned into a pumpkin at midnight [P1]."
    body = ask(client).json()
    assert "Please verify this answer" in body["answer"]
    assert "Cinderella.pdf" not in body["answer"] and "wiki" not in body["answer"]


@pytest.mark.parametrize("language", ["en", "es"])
def test_the_model_is_told_that_the_reader_does_not_see_the_wiki(tales, settings, agents, agent, language):
    """26 of 28 real answers said "the context does not give…" or named the wiki or the
    tools. The instruction closes the prompt: the one on the citation marks, before it,
    shows that same sentence as an example."""
    app = api.create_api(dataclasses.replace(tales, language=language), key=KEY, settings=settings,
                         agents_factory=lambda wiki: agents)
    ask(TestClient(app, headers=AUTH))
    assert agent.prompts[0].endswith(load_prompt("client_answer", language))


def test_the_conversation_keeps_the_answer_of_the_chat(client, app):
    body = ask(client).json()
    stored = app.state.conversations.get(body["conversation_id"]).messages[-1].content
    assert "Reference" in stored and "Reference" not in body["answer"]


# ── Conversations ────────────────────────────────────────────────────────────

def test_the_second_question_carries_the_history_to_the_model(client, app, agent):
    first = ask(client).json()
    second = ask(client, "And the prince?", first["conversation_id"])
    assert second.status_code == 200 and second.json()["conversation_id"] == first["conversation_id"]
    assert agent.histories[0] == []
    assert QUESTION in str(agent.histories[1])
    stored = app.state.conversations.get(first["conversation_id"]).messages
    assert [m.role for m in stored] == ["user", "assistant", "user", "assistant"]
    assert stored[1].mode == "pre-retrieval" and stored[1].context and stored[1].path and stored[1].citations


def test_an_unknown_conversation_creates_nothing(client, app, agent):
    error(ask(client, conversation_id="nothing"), 404, "conversation_not_found")
    assert len(app.state.conversations) == 0 and agent.prompts == []


def test_a_failed_turn_leaves_no_question(client, app, agent):
    conversation_id = ask(client).json()["conversation_id"]
    agent.error = ModelHTTPError(500, "model", body="boom")
    error(ask(client, "And the prince?", conversation_id), 502, "model_error")
    error(ask(client), 502, "model_error")
    assert len(app.state.conversations) == 1
    conversation = app.state.conversations.get(conversation_id)
    assert len(conversation.messages) == 2 and not conversation.busy


def test_the_oldest_idle_conversation_is_dropped(monkeypatch):
    monkeypatch.setattr(api, "MAX_CONVERSATIONS", 2)
    conversations = api.Conversations()
    busy = api.Conversation(busy=True)
    conversations.keep("busy", busy)
    conversations.keep("a", api.Conversation())
    conversations.keep("b", api.Conversation())
    assert conversations.get("a") is None and conversations.get("busy") is busy
    assert conversations.get("b") and len(conversations) == 2
    conversations.keep("c", api.Conversation())        # "b" was used after "busy", which is busy
    assert conversations.get("b") is None and conversations.get("busy") is busy


def test_the_default_maximum_of_conversations():
    assert api.MAX_CONVERSATIONS == 1000


def test_a_second_question_in_progress_is_refused_and_the_conversation_released(app, client, agent):
    conversation_id = ask(client).json()["conversation_id"]

    async def scenario():
        agent.hold = asyncio.Event()
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://api", headers=AUTH) as http:
            body = {"question": "And the prince?", "conversation_id": conversation_id}
            first = asyncio.create_task(http.post("/v1/answers", json=body))
            while len(agent.histories) < 2:
                await asyncio.sleep(0.01)
            second = await http.post("/v1/answers", json=body)
            agent.hold.set()
            return await first, second, await http.post("/v1/answers", json=body)

    first, second, third = run_async(scenario)
    error(second, 409, "conversation_busy")
    assert (first.status_code, third.status_code) == (200, 200)


def test_a_client_that_disconnects_releases_the_conversation(app, client, agent):
    conversation_id = ask(client).json()["conversation_id"]

    async def scenario():
        agent.hold = asyncio.Event()                    # the model never answers
        body = json.dumps({"question": "And the prince?", "conversation_id": conversation_id}).encode()
        messages = [{"type": "http.request", "body": body, "more_body": False}]

        async def receive():
            if messages:
                return messages.pop()
            while len(agent.histories) < 2:
                await asyncio.sleep(0.01)
            return {"type": "http.disconnect"}

        async def send(message):
            pass

        scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "POST",
                 "scheme": "http", "path": "/v1/answers", "raw_path": b"/v1/answers", "query_string": b"",
                 "root_path": "", "client": ("127.0.0.1", 1), "server": ("api", 80),
                 "headers": [(b"host", b"api"), (b"content-type", b"application/json"),
                             (b"authorization", f"Bearer {KEY}".encode())]}
        await asyncio.wait_for(app(scope, receive, send), 10)

    run_async(scenario)
    conversation = app.state.conversations.get(conversation_id)
    assert agent.cancelled and not conversation.busy and len(conversation.messages) == 2


# ── Rate limit ───────────────────────────────────────────────────────────────

def test_the_limit_refuses_with_the_seconds_to_wait(make_app, clock):
    client = TestClient(make_app(rate=2), headers=AUTH)
    assert ask(client).status_code == 200
    clock.now += 20
    assert ask(client).status_code == 200
    response = ask(client)
    error(response, 429, "rate_limited")
    assert response.headers["retry-after"] == "40"
    assert client.get("/v1/health").status_code == 200
    clock.now += 40
    assert ask(client).status_code == 200
    error(ask(client), 429, "rate_limited")


def test_a_wrong_key_does_not_count(make_app):
    app = make_app(rate=1)
    wrong = TestClient(app, headers={"Authorization": "Bearer wrong"})
    for _ in range(3):
        error(ask(wrong), 401, "unauthorized")
    assert ask(TestClient(app, headers=AUTH)).status_code == 200


def test_the_limit_holds_with_concurrent_requests(make_app):
    app = make_app(rate=3)

    async def scenario():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://api", headers=AUTH) as http:
            return await asyncio.gather(*(http.post("/v1/answers", json={"question": QUESTION}) for _ in range(10)))

    assert sorted(r.status_code for r in run_async(scenario)) == [200] * 3 + [429] * 7


@pytest.mark.parametrize("value, rate", [(None, 60), ("", 60), ("  ", 60), ("5", 5), (" 120 ", 120)])
def test_the_rate_of_the_environment(value, rate):
    assert api.parse_rate(value) == rate


@pytest.mark.parametrize("value", ["0", "-1", "1.5", "ten", "+5"])
def test_a_rate_that_is_not_a_positive_integer(value):
    with pytest.raises(ValueError, match="LLMWIKI_API_RATE"):
        api.parse_rate(value)


# ── Errors of the model, and the log ─────────────────────────────────────────

def test_the_message_of_a_model_error_stays_out_of_the_answer_and_of_the_info_log(client, agent, caplog):
    agent.error = ModelHTTPError(400, "model", body="provider-secret about glass slipper")
    with caplog.at_level(logging.INFO):
        response = ask(client)
    error(response, 502, "model_error")
    assert "provider-secret" not in response.text
    assert "ModelHTTPError (HTTP 400)" in caplog.text
    assert "provider-secret" not in caplog.text and KEY not in caplog.text


def test_a_fault_of_the_server_is_a_500_with_a_fixed_message(client, agent):
    agent.error = RuntimeError("internal-secret")
    response = ask(client)
    error(response, 500, "internal_error")
    assert "internal-secret" not in response.text


def test_the_info_log_has_no_question_answer_or_key(client, caplog):
    with caplog.at_level(logging.INFO, logger="web"):
        ask(client)
        ask(TestClient(client.app, headers={"Authorization": "Bearer wrong-key"}))
    log = "\n".join(r.getMessage() for r in caplog.records if r.name.startswith("web"))
    assert "POST /v1/answers: 200" in log and "POST /v1/answers: 401" in log
    assert QUESTION not in log and "slipper" not in log and KEY not in log and "wrong-key" not in log


def test_a_model_that_is_not_configured(tales, settings):
    blank = type(settings)(wiki_path=None, wiki_home=settings.wiki_home, recent_file=settings.recent_file)
    client = TestClient(api.create_api(tales, key=KEY, settings=blank), headers=AUTH)
    message = error(ask(client), 503, "model_not_configured")
    assert "LLM_" not in message


# ── Reuse of the web application ─────────────────────────────────────────────

def test_a_change_in_datasets_builds_new_agents(tales, settings, agents):
    built = []

    def factory(wiki):
        built.append(wiki)
        return agents

    client = TestClient(api.create_api(tales, key=KEY, settings=settings, agents_factory=factory), headers=AUTH)
    ask(client)
    ask(client)
    assert len(built) == 1
    (tales.path / "datasets").mkdir(exist_ok=True)
    (tales.path / "datasets" / "note.md").write_text("not a dataset\n", encoding="utf-8")
    assert ask(client).status_code == 200
    assert len(built) == 2


@pytest.mark.parametrize("problem, used", [("", "vector"), ("no-vectors", "lexical")])
def test_the_search_of_the_wiki_and_its_fallback_to_words(app, client, monkeypatch, problem, used):
    seen = {}
    monkeypatch.setattr(api, "load_config", lambda path: SimpleNamespace(vectors=SimpleNamespace(search="vector")))
    monkeypatch.setattr(app.state.web, "vector_search_problem", lambda entry: problem)
    monkeypatch.setattr(app.state.web, "get_embedder", lambda: "embedder")

    async def turn(wiki, agents, messages, **options):
        seen.update(options)
        return api.chat_service.ChatResult("An answer.")

    monkeypatch.setattr(api.chat_service, "chat_turn_with_context", turn)
    assert ask(client).status_code == 200
    assert seen["mode"] == "pre-retrieval" and seen["search"] == used
    assert seen["embedder"] == ("embedder" if used == "vector" else None)


# ── The script ───────────────────────────────────────────────────────────────

def run_script(wiki: Path, key: str | None, rate: str | None = None):
    env = {k: v for k, v in os.environ.items() if k not in (api.KEY_VARIABLE, api.RATE_VARIABLE)}
    if key is not None:
        env[api.KEY_VARIABLE] = key
    if rate is not None:
        env[api.RATE_VARIABLE] = rate
    return subprocess.run([sys.executable, str(SCRIPT), "--wiki", str(wiki)], env=env, capture_output=True,
                          text=True, timeout=60, stdin=subprocess.DEVNULL)


@pytest.mark.parametrize("key, rate, reason", [
    (None, None, "LLMWIKI_API_KEY"), ("  ", None, "LLMWIKI_API_KEY"), (KEY, "0", "LLMWIKI_API_RATE"),
    (KEY, "many", "LLMWIKI_API_RATE"),
])
def test_the_server_does_not_start_without_a_key_or_with_a_bad_rate(tales, key, rate, reason):
    done = run_script(tales.path, key, rate)
    assert done.returncode == 2 and reason in done.stderr
    assert "Traceback" not in done.stderr and KEY not in done.stderr


def test_a_folder_that_is_not_a_wiki_is_refused_and_left_empty(tmp_path):
    done = run_script(tmp_path, KEY)
    assert done.returncode == 2 and "is not a wiki" in done.stderr
    assert list(tmp_path.iterdir()) == []


def test_a_blank_key_cannot_build_the_application(tales, settings):
    with pytest.raises(ValueError, match="LLMWIKI_API_KEY"):
        api.create_api(tales, key=" ", settings=settings)


@pytest.mark.parametrize("options, address", [([], ("127.0.0.1", 8767)),
                                              (["--host", "0.0.0.0", "--port", "9000"], ("0.0.0.0", 9000))])
def test_the_address_where_the_server_listens(tales, monkeypatch, options, address):
    spec = importlib.util.spec_from_file_location("api_server_script", SCRIPT)
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    served = []
    monkeypatch.setattr(script, "create_api", lambda wiki, **kwargs: "app")
    monkeypatch.setattr(script, "configure_logging", lambda level: None)
    monkeypatch.setattr(script.uvicorn, "Server", lambda config: SimpleNamespace(
        run=lambda: served.append((config.host, config.port))))
    monkeypatch.setenv(api.KEY_VARIABLE, KEY)
    monkeypatch.delenv(api.RATE_VARIABLE, raising=False)
    assert script.main(["--wiki", str(tales.path), *options]) == 0
    assert served == [address]
