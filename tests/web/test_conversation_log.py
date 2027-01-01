"""The record of the conversations of the answers API (`web/conversation_log.py`, `web/api.py`):
simulated agents, no model call."""

# The fixtures of test_api are imported, and named again as parameters of the tests.
# ruff: noqa: F401, F811
from __future__ import annotations

import asyncio
import json
import logging
import shutil
import sqlite3
import stat
import subprocess
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from domain.rollback.revert import revert_wiki
from domain.tools.git_ops import auto_commit, ensure_history, head_sha
from domain.tools.reindex import reindex_from_disk
from services.wiki import open_wiki
from tests.web.conftest import WIKI_ID
from tests.web.test_api import (
    ANSWER,
    AUTH,
    KEY,
    OFF_TOPIC,
    QUESTION,
    ROOT,
    RecordingAgent,
    agent,
    agents,
    clock,
    error,
    run_async,
    run_script,
    tales,
)
from web import api
from web.conversation_log import (
    HAS_VERIFICATION,
    INVALID,
    UNKNOWN_VERSION,
    ConversationLog,
    Filters,
    LogError,
    TurnRecord,
)
from web.state import Message

CODE = "legajo-4821"
T0 = datetime(2027, 1, 1, 12, 0, tzinfo=UTC)


class Now:
    moment = T0

    def __call__(self) -> datetime:
        return self.moment


def configure(wiki, text: str) -> None:
    config = wiki.path / "wiki_config.toml"
    old = config.read_text(encoding="utf-8") if config.exists() else ""
    config.write_text(old.split("[conversations]")[0].rstrip() + f"\n\n[conversations]\n{text}\n", encoding="utf-8")


@pytest.fixture
def now():
    return Now()


@pytest.fixture
def recording(tales):
    configure(tales, "enabled = true\nkeep_days = 30")
    return tales


@pytest.fixture
def build(recording, settings, agents, now):
    def build(**options):
        options = {"key": KEY, "settings": settings, "agents_factory": lambda wiki: agents, "now": now,
                   "rate": 1000, **options}
        return api.create_api(recording, **options)
    return build


@pytest.fixture
def log(recording):
    return ConversationLog(recording.path)


def client_of(app) -> TestClient:
    return TestClient(app, headers=AUTH)


def ask(client, question=QUESTION, conversation_id=None, **fields):
    body = {"question": question, **fields}
    if conversation_id is not None:
        body["conversation_id"] = conversation_id
    return client.post("/v1/answers", json=body)


def answered(client, question=QUESTION, conversation_id=None, **fields) -> dict:
    response = ask(client, question, conversation_id, **fields)
    assert response.status_code == 200, response.text
    return response.json()


def record(question="q", answer="a", **fields) -> TurnRecord:
    values = {"question": question, "answer": answer, "message": Message("assistant", answer, "pre-retrieval"),
              "refusal_cause": None, "sources": {"determined": False, "pages": []}, "unsupported_figures": [],
              "model": "model", "version": "0", "wiki_commit": None, **fields}
    return TurnRecord(**values)


def raw(log, sql: str, values: tuple = ()) -> list:
    conn = sqlite3.connect(log.path)
    try:
        with conn:
            return conn.execute(sql, values).fetchall()
    finally:
        conn.close()


# ── CA1: the user code ───────────────────────────────────────────────────────

@pytest.mark.parametrize("enabled", [False, True])
@pytest.mark.parametrize("first, other", [(CODE, "another"), (CODE, None), (None, CODE)])
def test_another_code_gets_the_404_of_an_unknown_conversation(tales, settings, agents, agent, now,
                                                              enabled, first, other):
    if enabled:
        configure(tales, "enabled = true")
    client = client_of(api.create_api(tales, key=KEY, settings=settings, agents_factory=lambda w: agents, now=now))
    conversation_id = answered(client, user=first)["conversation_id"]
    asked = len(agent.prompts)
    refused = ask(client, "And the prince?", conversation_id, user=other)
    unknown = ask(client, "And the prince?", "0" * 32, user=other)
    error(refused, 404, "conversation_not_found")
    assert refused.content == unknown.content and len(agent.prompts) == asked
    assert answered(client, "And the prince?", conversation_id, user=first)["conversation_id"] == conversation_id


@pytest.mark.parametrize("enabled", [False, True])
def test_another_code_does_not_learn_that_a_conversation_is_busy(tales, settings, agents, agent, enabled):
    if enabled:
        configure(tales, "enabled = true")
    app = api.create_api(tales, key=KEY, settings=settings, agents_factory=lambda w: agents)
    conversation_id = answered(client_of(app), user=CODE)["conversation_id"]

    async def scenario():
        agent.hold = asyncio.Event()
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://api", headers=AUTH) as http:
            body = {"question": "And the prince?", "conversation_id": conversation_id, "user": CODE}
            first = asyncio.create_task(http.post("/v1/answers", json=body))
            while len(agent.histories) < 2:
                await asyncio.sleep(0.01)
            same = await http.post("/v1/answers", json=body)
            other = await http.post("/v1/answers", json={**body, "user": "another"})
            agent.hold.set()
            return await first, same, other

    first, same, other = run_async(scenario)
    error(same, 409, "conversation_busy")
    error(other, 404, "conversation_not_found")
    assert first.status_code == 200


@pytest.mark.parametrize("user", ["", "   ", "x" * 201, 7, ["a"]])
def test_a_user_code_that_is_not_valid(build, agent, user):
    response = ask(client_of(build()), user=user)
    assert "user:" in error(response, 422, "invalid_request")
    assert agent.prompts == []


def test_the_longest_user_code_is_stored_as_written(build, log):
    code = " ñ<b>" + "x" * (api.MAX_USER_CHARS - 5)
    conversation_id = answered(client_of(build()), user=code)["conversation_id"]
    assert log.conversation(conversation_id).user == code


def test_neither_the_log_nor_the_model_receives_the_user_code(build, agent, caplog):
    user_code = "legajo-7359"
    client = client_of(build())
    with caplog.at_level(logging.DEBUG):
        conversation_id = answered(client, user=user_code)["conversation_id"]
        answered(client, "And the prince?", conversation_id, user=user_code)
        ask(client, "And the prince?", conversation_id, user=user_code + "0")
    ours = "\n".join(r.getMessage() for r in caplog.records if r.name.startswith(("web", "services", "domain", "wiki")))
    assert user_code not in ours and "slipper" not in ours
    assert user_code not in str(agent.prompts) and user_code not in str(agent.histories)


# ── CA2 and CA3: after a restart ─────────────────────────────────────────────

def test_the_stored_messages_are_the_ones_of_the_chat(build, log, agent, monkeypatch):
    """An answer, a refusal and a figure without support are read back as they were written."""
    written = []
    add_turn = ConversationLog.add_turn

    def spy(self, *args, **kwargs):
        written.append(args[2].message)
        return add_turn(self, *args, **kwargs)

    monkeypatch.setattr(ConversationLog, "add_turn", spy)
    client = client_of(build())
    agent.tokens = (11, 7)
    conversation_id = answered(client, user=CODE)["conversation_id"]
    assert answered(client, OFF_TOPIC, conversation_id, user=CODE)["refusal"]["cause"] == "not_in_roster"
    agent.output = "Cinderella lost 37 slippers [P1]."
    assert answered(client, "And the slipper of Cinderella?", conversation_id, user=CODE)["unsupported_figures"] == ["37"]

    stored = log.conversation(conversation_id)
    assert [t.problem for t in stored.turns] == ["", "", ""]
    read = [t.message for t in stored.turns]
    assert [m.context for m in read] == [m.context for m in written]
    assert [(m.content, m.raw_answer, m.figures, m.citations, m.retrieved, m.input_tokens) for m in read] \
        == [(m.content, m.raw_answer, m.figures, m.citations, m.retrieved, m.input_tokens) for m in written]
    # A tuple inside the attributes of a node is a list in JSON.
    assert [list(m.path) for m in read] == [json.loads(json.dumps(m.path)) for m in written]
    assert stored.turns[1].topics and "Cinderella" in stored.turns[1].topics
    assert stored.turns[0].topics is None and stored.turns[2].topics is None
    assert stored.turns[0].model == "model" and stored.turns[0].version
    assert stored.turns[0].sources["pages"]


def test_a_new_application_continues_the_conversation_with_its_history(build, agent, log):
    conversation_id = answered(client_of(build()), user=CODE)["conversation_id"]
    before = log.conversation(conversation_id).turns
    second = answered(client_of(build()), "And the prince?", conversation_id, user=CODE)
    assert second["conversation_id"] == conversation_id and second["recorded"] is True
    assert QUESTION in str(agent.histories[-1])
    after = log.conversation(conversation_id).turns
    assert after[:1] == before and [t.n for t in after] == [1, 2]
    assert after[1].answer == second["answer"] and "Reference" not in after[1].answer
    assert "Reference" in after[1].message.content


def test_the_limit_of_conversations_in_memory_does_not_apply(build, log, monkeypatch):
    monkeypatch.setattr(api, "MAX_CONVERSATIONS", 1)
    app = build()
    client = client_of(app)
    first = answered(client)["conversation_id"]
    answered(client)
    assert len(app.state.conversations) == 0 and log.count() == 2
    assert answered(client, "And the prince?", first)["recorded"] is True


def test_the_point_of_the_wiki_is_recorded_only_from_its_own_repository(build, log, recording, monkeypatch):
    monkeypatch.setenv("WIKI_AUTOCOMMIT", "1")
    shutil.rmtree(recording.path / ".git", ignore_errors=True)
    subprocess.run(["git", "init", "-q"], cwd=recording.path.parent, check=True)   # a repository that holds it
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "x"],
                   cwd=recording.path.parent, check=True)
    first = answered(client_of(build()))["conversation_id"]
    assert log.conversation(first).turns[0].wiki_commit is None
    ensure_history(recording.path)
    second = answered(client_of(build()))["conversation_id"]
    assert log.conversation(second).turns[0].wiki_commit == head_sha(recording.path) is not None


def test_a_turn_that_fails_is_not_recorded(build, agent, log):
    client = client_of(build())
    agent.error = RuntimeError("boom")
    error(ask(client), 500, "internal_error")
    assert not log.path.exists()


def test_a_client_that_disconnects_leaves_nothing(build, agent, log):
    app = build()

    async def scenario():
        agent.hold = asyncio.Event()
        messages = [{"type": "http.request", "body": json.dumps({"question": QUESTION}).encode(), "more_body": False}]

        async def receive():
            if messages:
                return messages.pop()
            while not agent.histories:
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
    assert agent.cancelled and log.count() == 0


# ── CA4: disabled ────────────────────────────────────────────────────────────

@pytest.mark.parametrize("section", [None, "enabled = false\nkeep_days = 1"])
def test_a_disabled_record_creates_no_file(tales, settings, agents, section):
    if section:
        configure(tales, section)
    client = client_of(api.create_api(tales, key=KEY, settings=settings, agents_factory=lambda w: agents))
    body = answered(client, user=CODE)
    assert body["recorded"] is False
    assert answered(client, "And the prince?", body["conversation_id"], user=CODE)["recorded"] is False
    assert not list((tales.path / ".llmwiki").glob("conversations*"))


# ── CA5: the write fails ─────────────────────────────────────────────────────

def test_a_failed_write_gives_the_answer_and_says_it_is_not_recorded(build, log, monkeypatch, caplog):
    client = client_of(build())
    conversation_id = answered(client, user=CODE)["conversation_id"]

    def full_disk(*args, **kwargs):
        raise sqlite3.OperationalError("database or disk is full")

    monkeypatch.setattr(ConversationLog, "add_turn", full_disk)
    with caplog.at_level(logging.INFO):
        existing = answered(client, "And the prince?", conversation_id, user=CODE)
        new = answered(client, user=CODE)
    assert existing["recorded"] is False and new["recorded"] is False and existing["answer"]
    assert "database or disk is full" in caplog.text
    assert CODE not in caplog.text and "prince" not in caplog.text.lower()
    assert len(log.conversation(conversation_id).turns) == 1
    monkeypatch.undo()
    error(ask(client, "And the prince?", new["conversation_id"], user=CODE), 404, "conversation_not_found")
    assert answered(client, "And the prince?", conversation_id, user=CODE)["recorded"] is True


def test_the_message_of_another_error_of_the_write_stays_out_of_the_log(build, monkeypatch, caplog):
    def fails(*args, **kwargs):
        raise UnicodeEncodeError("utf-8", CODE, 0, 1, "quotes the data")

    monkeypatch.setattr(ConversationLog, "add_turn", fails)
    assert answered(client_of(build()), user=CODE)["recorded"] is False
    assert "UnicodeEncodeError" in caplog.text and CODE not in caplog.text


def test_a_record_that_cannot_be_read_is_a_500_and_no_new_history(build, log, agent):
    client = client_of(build())
    conversation_id = answered(client)["conversation_id"]
    raw(log, "UPDATE turns SET message = 'not json'")
    asked = len(agent.prompts)
    error(ask(client, "And the prince?", conversation_id), 500, "internal_error")
    log.path.write_bytes(b"this is not a database" * 100)
    for name in ("-wal", "-shm"):
        Path(f"{log.path}{name}").unlink(missing_ok=True)
    error(ask(client, "And the prince?", conversation_id), 500, "internal_error")
    assert len(agent.prompts) == asked
    error(ask(client, "And the prince?", conversation_id), 500, "internal_error")   # not left busy


def test_an_id_that_sqlite_cannot_take_is_unknown(build):
    client = client_of(build())
    answered(client)
    response = client.post("/v1/answers", content=b'{"question": "x", "conversation_id": "\\ud800"}',
                           headers={"Content-Type": "application/json"})
    assert response.status_code in (404, 422), response.text


# ── CA6: deleted while the model answers ─────────────────────────────────────

def test_a_conversation_deleted_while_the_model_answers_does_not_come_back(build, log, agent):
    app = build()
    conversation_id = answered(client_of(app), user=CODE)["conversation_id"]

    async def scenario():
        agent.hold = asyncio.Event()
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://api", headers=AUTH) as http:
            body = {"question": "And the prince?", "conversation_id": conversation_id, "user": CODE}
            turn = asyncio.create_task(http.post("/v1/answers", json=body))
            while len(agent.histories) < 2:
                await asyncio.sleep(0.01)
            assert ConversationLog(log.path.parent.parent).delete(conversation_id) == 1
            agent.hold.set()
            return await turn

    response = run_async(scenario)
    assert response.status_code == 200 and response.json()["recorded"] is False and response.json()["answer"]
    assert log.count() == 0 and raw(log, "SELECT COUNT(*) FROM turns") == [(0,)]


# ── CA7: two processes ───────────────────────────────────────────────────────

WRITER = """
import sys, time
from datetime import UTC, datetime
from pathlib import Path
from web.conversation_log import ConversationLog, TurnRecord
from web.state import Message

wiki, code, go = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
log = ConversationLog(wiki)
record = TurnRecord("q", "a", Message("assistant", "a" * 2000), None, {}, [], "m", "0", None)
while not go.exists():
    time.sleep(0.005)
for i in range(40):
    log.add_turn(f"{code}-{i % 4}", code, record, new=i < 4, now=datetime.now(UTC))
"""

DELETER = """
import sys, time
from pathlib import Path
from web.conversation_log import ConversationLog

log, go, done = ConversationLog(Path(sys.argv[1])), Path(sys.argv[2]), Path(sys.argv[3])
while not go.exists():
    time.sleep(0.005)
deleted = 0
while not done.exists():
    deleted += log.delete_user("doomed")
    time.sleep(0.005)
print(deleted + log.delete_user("doomed"))
"""


def test_two_processes_that_write_and_delete_lose_no_other_row(tmp_path):
    """The first two processes also create the file at the same time."""
    go, done = tmp_path / "go", tmp_path / "done"

    def run(script, *args):
        return subprocess.Popen([sys.executable, "-c", script, *map(str, args)], cwd=ROOT,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    log = ConversationLog(tmp_path)
    writers = [run(WRITER, tmp_path, code, go) for code in ("kept-a", "kept-b")]
    go.touch()
    for process in writers:
        _out, err = process.communicate(timeout=60)
        assert process.returncode == 0, err
    go.unlink()
    writers = [run(WRITER, tmp_path, code, go) for code in ("kept-c", "kept-d")]
    deleter = run(DELETER, tmp_path, go, done)
    for i in range(20):
        log.add_turn(f"doomed-{i}", "doomed", record(), new=True, now=datetime.now(UTC))
    go.touch()
    for process in writers:
        _out, err = process.communicate(timeout=60)
        assert process.returncode == 0, err
    done.touch()
    out, err = deleter.communicate(timeout=60)
    assert deleter.returncode == 0, err
    assert int(out) == 20
    assert log.count() == 16 and log.count(Filters(user="doomed")) == 0
    assert raw(log, "SELECT COUNT(*), COUNT(DISTINCT conversation_id) FROM turns") == [(160, 16)]


# ── CA8: expiry ──────────────────────────────────────────────────────────────

def test_an_expired_conversation_is_unknown_and_is_deleted_at_start(build, log, now):
    client = client_of(build())
    conversation_id = answered(client)["conversation_id"]
    now.moment = T0 + timedelta(days=30)
    assert answered(client, "And the prince?", conversation_id)["recorded"] is True   # not over the term
    now.moment += timedelta(days=30)
    other = answered(client)["conversation_id"]
    now.moment += timedelta(seconds=1)
    error(ask(client, "And the prince?", conversation_id), 404, "conversation_not_found")
    assert log.count() == 2
    build()
    assert [s.id for s in log.summaries(Filters(), limit=10)] == [other]


def test_the_expired_conversations_are_deleted_once_a_day(build, log, now, monkeypatch):
    assert api.PURGE_INTERVAL == 86400
    monkeypatch.setattr(api, "PURGE_INTERVAL", 0.01)
    with client_of(build()) as client:
        answered(client)
        assert log.count() == 1
        now.moment = T0 + timedelta(days=31)
        deadline = time.monotonic() + 10
        while log.count() and time.monotonic() < deadline:
            time.sleep(0.01)
    assert log.count() == 0


def test_a_conversation_with_a_question_in_progress_is_not_purged(log):
    for conversation_id in ("busy", "idle"):
        log.add_turn(conversation_id, None, record(), new=True, now=T0)
    assert log.purge(T0 + timedelta(days=1), keep=("busy",)) == 1
    assert log.owner("busy", T0) == (None,) and log.owner("idle", T0) is None


def test_a_disabled_record_keeps_what_it_holds(tales, settings, now):
    log = ConversationLog(tales.path)
    log.add_turn("old", None, record(), new=True, now=T0)
    now.moment = T0 + timedelta(days=4000)
    api.create_api(tales, key=KEY, settings=settings, now=now)
    assert log.count() == 1


def test_a_deleted_text_does_not_stay_in_the_files(log):
    deleted_text = "texto-que-debe-desaparecer"
    log.add_turn("gone", deleted_text + "-code", record(deleted_text + " question", deleted_text), new=True, now=T0)
    log.add_turn("kept", None, record(), new=True, now=T0)
    reader = sqlite3.connect(log.path)          # keeps the write-ahead log on disk
    try:
        reader.execute("SELECT COUNT(*) FROM turns").fetchone()
        assert log.delete("gone") == 1
        found = b"".join(p.read_bytes() for p in log.path.parent.glob("conversations.db*"))
    finally:
        reader.close()
    assert deleted_text.encode() not in found


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no such permissions")
def test_only_the_owner_reads_the_file(log):
    log.add_turn("c", None, record(), new=True, now=T0)
    assert stat.S_IMODE(log.path.stat().st_mode) == 0o600


def test_reading_and_deleting_create_no_file(log):
    assert log.count() == 0 and log.summaries(Filters(), limit=5) == [] and list(log.export(Filters())) == []
    assert log.conversation("x") is None and log.history("x") is None and log.owner("x", T0) is None
    assert log.delete("x") == 0 and log.delete_user("x") == 0 and log.purge(T0) == 0
    log.check()
    assert not log.path.exists()


# ── CA9: the history of the wiki ─────────────────────────────────────────────

def test_going_back_to_a_point_and_reindexing_do_not_touch_the_record(recording, log, monkeypatch):
    monkeypatch.setenv("WIKI_AUTOCOMMIT", "1")
    ensure_history(recording.path)
    first = head_sha(recording.path)
    log.add_turn("c", CODE, record(), new=True, now=T0)
    (recording.wiki_dir / "concepts" / "prince.md").write_text("# Prince\n\nChanged.\n", encoding="utf-8")
    auto_commit(recording.path, "edit")
    assert head_sha(recording.path) != first
    before = log.path.read_bytes()
    revert_wiki(recording.path, first)
    assert log.path.read_bytes() == before
    reindex_from_disk(recording.path, recording.db_path)
    assert log.path.read_bytes() == before and log.conversation("c").user == CODE


# ── CA10: what cannot be read ────────────────────────────────────────────────

def edit_message(log, change) -> None:
    (text,), = raw(log, "SELECT message FROM turns")
    message = json.loads(text)
    change(message)
    raw(log, "UPDATE turns SET message = ?", (json.dumps(message),))


def bad_node(message):
    message["path"] = [{"node": 'x"]\n<script>', "attributes": {}}]


@pytest.mark.parametrize("damage, problem", [
    (lambda log: edit_message(log, lambda m: m.update(verification={"note": "<img src=x onerror=alert(1)>"})),
     HAS_VERIFICATION),
    (lambda log: raw(log, "UPDATE turns SET message_version = 2"), UNKNOWN_VERSION),
    (lambda log: raw(log, "UPDATE turns SET message = '{'"), INVALID),
    (lambda log: raw(log, "UPDATE turns SET message = '[1]'"), INVALID),
    (lambda log: edit_message(log, lambda m: m.update(context=7)), INVALID),
    (lambda log: edit_message(log, bad_node), INVALID),
    (lambda log: edit_message(log, lambda m: m.update(path=[{}])), INVALID),
])
def test_a_message_that_cannot_be_read_is_reported_and_kept(log, damage, problem):
    log.add_turn("c", CODE, record("question", "answer"), new=True, now=T0)
    damage(log)
    stored = raw(log, "SELECT message_version, message FROM turns")
    turn, = log.conversation("c").turns
    assert turn.message is None and turn.problem == problem
    assert (turn.question, turn.answer) == ("question", "answer")
    with pytest.raises(LogError) as failure:
        log.history("c")
    assert "question" not in str(failure.value)
    assert log.summaries(Filters(), limit=5)[0].answers == 1 and list(log.export(Filters()))
    assert raw(log, "SELECT message_version, message FROM turns") == stored


def test_a_file_of_a_newer_format_is_not_touched_and_the_api_does_not_start(build, log):
    log.add_turn("c", None, record(), new=True, now=T0)
    raw(log, "PRAGMA user_version = 2")
    before = log.path.read_bytes()
    for use in (log.count, lambda: log.delete("c"), lambda: log.add_turn("d", None, record(), new=True, now=T0)):
        with pytest.raises(LogError, match="newer"):
            use()
    with pytest.raises(ValueError, match="newer"):
        build()
    assert log.path.read_bytes() == before


# ── Filters ──────────────────────────────────────────────────────────────────

def test_the_filters_of_code_text_and_date(log):
    log.add_turn("a", "legajo-1", record("LICENCIA por ÉPOCA", "10 % de aumento"), new=True, now=T0)
    log.add_turn("b", "legajo-10", record("vacaciones", "a_b"), new=True, now=T0 + timedelta(days=10))
    log.add_turn("c", None, record("otra", "nada"), new=True, now=T0 + timedelta(days=20))

    def ids(**filters):
        return [s.id for s in log.summaries(Filters(**filters), limit=10)]

    assert ids() == ["c", "b", "a"]
    assert ids(user="legajo-1") == ["a"]
    assert ids(text="época") == ["a"] and ids(text="%") == ["a"] and ids(text="_") == ["b"]
    day = (T0 + timedelta(days=10)).astimezone().date()
    assert ids(date_from=day, date_to=day) == ["b"]
    assert ids(date_from=day) == ["c", "b"] and ids(date_to=day) == ["b", "a"]
    assert ids(text="vacaciones", date_to=T0.astimezone().date()) == []
    assert log.count(Filters(text="a")) == len(ids(text="a"))
    assert [r["conversation_id"] for r in log.export(Filters(), batch=1)] == ["a", "b", "c"]
    assert log.delete_user("legajo-1") == 1 and ids() == ["c", "b"]


# ── CA12: git ────────────────────────────────────────────────────────────────

FILES = [f".llmwiki/conversations.db{end}" for end in ("", "-wal", "-shm")]


def ignored(repository: Path, path: str) -> bool:
    return subprocess.run(["git", "check-ignore", "-q", path], cwd=repository, check=False).returncode == 0


@pytest.mark.parametrize("example", sorted(p.name for p in (ROOT / "examples").iterdir() if p.is_dir()))
@pytest.mark.parametrize("file", FILES)
def test_git_does_not_see_the_record_of_an_example_wiki(example, file):
    assert ignored(ROOT, f"examples/{example}/{file}")


def test_git_does_not_see_the_record_of_a_new_wiki(tmp_path, monkeypatch):
    monkeypatch.setenv("WIKI_AUTOCOMMIT", "1")
    wiki = open_wiki(tmp_path / WIKI_ID)
    ensure_history(wiki.path)
    assert all(ignored(wiki.path, file) for file in FILES)


# ── Configuration ────────────────────────────────────────────────────────────

@pytest.mark.parametrize("section", [
    'enabled = "yes"', "enabled = 1", "enabled = true\nkeep_days = 0", "enabled = true\nkeep_days = -1",
    'enabled = true\nkeep_days = "90"', "enabled = true\nkeep_days = 1.5", "enabled = true\nkeep_days = true",
    "keep_days = 1000000000", "enabled = ",
])
def test_the_api_does_not_start_with_a_value_that_is_not_valid(tales, settings, section):
    configure(tales, section)
    with pytest.raises(ValueError):
        api.create_api(tales, key=KEY, settings=settings)
    assert not ConversationLog(tales.path).path.exists()


def test_the_script_says_why_it_does_not_start(tales):
    configure(tales, "enabled = true\nkeep_days = 0")
    done = run_script(tales.path, KEY)
    assert done.returncode == 2 and "keep_days" in done.stderr and "Traceback" not in done.stderr


def test_the_default_term_is_90_days(tales, settings, agents, now):
    configure(tales, "enabled = true")
    client = client_of(api.create_api(tales, key=KEY, settings=settings, agents_factory=lambda w: agents, now=now))
    conversation_id = answered(client)["conversation_id"]
    now.moment = T0 + timedelta(days=90)
    answered(client, "And the prince?", conversation_id)
    now.moment += timedelta(days=90, seconds=1)
    error(ask(client, "And the prince?", conversation_id), 404, "conversation_not_found")
