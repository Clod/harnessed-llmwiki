"""The conversations of the answers API in the web interface: History, the audit of a recorded
conversation, the deletions, the downloads and the settings. Simulated agents, no model call."""

# The fixtures of test_api are imported, and named again as parameters of the tests.
# ruff: noqa: F401, F811
from __future__ import annotations

import csv
import io
import json
import re
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from domain.chat.config import load_config
from tests.web.conftest import WIKI_ID
from tests.web.test_api import AUTH, KEY, OFF_TOPIC, QUESTION, tales
from tests.web.test_chat import ask as chat_ask
from tests.web.test_chat import stream
from tests.web.test_conversation_log import CODE, T0, ask, configure, raw, record
from web import api
from web.conversation_log import ConversationLog
from web.state import Message

BASE = f"/w/{WIKI_ID}"
HISTORY = f"{BASE}/history"


@pytest.fixture
def log(tales):
    return ConversationLog(tales.path)


def answers_api(tales, settings, agents, **options):
    configure(tales, "enabled = true")
    return TestClient(api.create_api(tales, key=KEY, settings=settings, agents_factory=lambda w: agents, **options),
                      headers=AUTH)


def add(log, conversation_id, user=CODE, now=None, **fields):
    log.add_turn(conversation_id, user, record(**fields), new=True, now=now or datetime.now(UTC))


def filtered(client, **form):
    response = client.post(f"{BASE}/conversations", data=form)
    assert response.status_code == 200, response.text
    return response.text


def listed(html) -> list[str]:
    """The ids of the conversations of the list, in order."""
    return re.findall(rf'<a href="{BASE}/conversations/([^"]+)">', html)


# ── CA4: the web application creates no file ─────────────────────────────────

@pytest.mark.parametrize("enabled", [False, True])
def test_the_web_application_creates_no_file_and_records_no_conversation(client, tales, agents, log, enabled):
    if enabled:
        configure(tales, "enabled = true")
    stream(client, chat_ask(client))
    assert client.get(HISTORY).status_code == 200
    assert client.post(f"{BASE}/conversations", data={"user": CODE}).status_code == 200
    assert client.get(f"{BASE}/conversations/x").status_code == 404
    client.post(f"{BASE}/conversations/x/delete")
    client.post(f"{BASE}/conversations/by-code/delete", data={"user": CODE})
    for name in ("csv", "jsonl"):
        client.post(f"{BASE}/conversations.{name}", data={})
    assert client.get(f"{BASE}/settings").status_code == 200
    assert not list((tales.path / ".llmwiki").glob("conversations*"))


def test_the_section_appears_when_the_record_is_enabled_or_holds_something(client, tales, log):
    assert 'id="conversations"' not in client.get(HISTORY).text
    configure(tales, "enabled = true")
    html = client.get(HISTORY).text
    assert "Conversaciones de la API" in html and "Todavía no hay conversaciones registradas." in html
    add(log, "c1")
    configure(tales, "enabled = false")
    html = client.get(HISTORY).text
    assert 'id="conversations"' in html and "El registro está apagado." in html and listed(html) == ["c1"]


# ── The list and its filters ─────────────────────────────────────────────────

def test_the_list_counts_and_filters_by_code_text_and_date(client, log):
    add(log, "a", "legajo-1", T0, question="Licencia por mudanza")
    add(log, "b", "legajo-10", T0 + timedelta(days=10), question="vacaciones", refusal_cause="model")
    add(log, "c", None, T0 + timedelta(days=20), question="otra", unsupported_figures=["37", "8"])
    html = client.get(HISTORY).text
    assert listed(html) == ["c", "b", "a"] and "sin código" in html
    row = re.search(r"<tr>\s*<td class=\"when\">.*?</tr>", html, re.S).group(0)
    assert re.findall(r"<td>(\d+)</td>", row) == ["1", "0", "2"]      # answers, refusals, figures of "c"
    assert listed(filtered(client, user="legajo-1")) == ["a"]
    assert listed(filtered(client, text="VACACIONES")) == ["b"]
    day = (T0 + timedelta(days=10)).astimezone().date().isoformat()
    assert listed(filtered(client, **{"from": day, "to": day})) == ["b"]
    assert "Ninguna conversación coincide" in filtered(client, text="nada de esto")
    assert listed(filtered(client, **{"from": "not a date", "to": "9999-12-31"})) == ["c", "b", "a"]


def test_the_list_is_paged(client, log):
    for i in range(53):
        add(log, f"c{i:02}", "code", T0 + timedelta(minutes=i), question="q")
    assert listed(client.get(HISTORY).text) == [f"c{i:02}" for i in range(52, 2, -1)]
    assert listed(filtered(client, user="code", page="2")) == ["c02", "c01", "c00"]
    assert listed(filtered(client, page="99")) == ["c02", "c01", "c00"]
    assert len(listed(filtered(client, page="x"))) == 50


def test_no_code_and_no_searched_text_travels_in_a_url(client, log):
    """The web server writes each URL to its log."""
    add(log, "a")
    html = filtered(client, user=CODE, text="q")
    assert CODE not in "".join(re.findall(r'(?:href|action|formaction|hx-get|hx-post)="([^"]*)"', html))
    assert 'method="post"' in html and 'method="get"' not in html
    response = client.get(f"{BASE}/conversations")
    assert response.status_code == 303 and response.headers["location"] == f"{HISTORY}#conversations"


# ── CA2: the audit ───────────────────────────────────────────────────────────

def sections(html) -> list[str]:
    """The criterion, the passages and the text of the model of each turn."""
    return re.findall(r'<section class="panel audit-section" id="t\d+-(?:criterio|wiki|modelo)".*?</section>',
                      html, re.S)


def test_the_audit_of_a_recorded_conversation_is_the_one_of_its_messages(client, app, tales, settings, agents, log,
                                                                         monkeypatch):
    written = []
    add_turn = ConversationLog.add_turn

    def spy(self, conversation_id, user, turn, **kwargs):
        written.extend([Message("user", turn.question), turn.message])
        return add_turn(self, conversation_id, user, turn, **kwargs)

    monkeypatch.setattr(ConversationLog, "add_turn", spy)
    chatbot = answers_api(tales, settings, agents)
    agents.agent_pre_retrieval.output = "Cinderella lost a glass slipper [P1]."
    conversation_id = ask(chatbot, user=CODE).json()["conversation_id"]
    ask(chatbot, OFF_TOPIC, conversation_id, user=CODE)
    agents.agent_pre_retrieval.output = "Cinderella lost 37 slippers [P1]."
    assert ask(chatbot, "And the slipper of Cinderella?", conversation_id, user=CODE).json()["unsupported_figures"]

    # The audit page of the web chat, with the messages still in memory.
    app.state.web.conversations[(WIKI_ID, "memory")] = written
    in_memory = sections(client.get(f"{BASE}/audit/memory").text)
    html = client.get(f"{BASE}/conversations/{conversation_id}").text
    assert len(in_memory) == 9 and sections(html) == in_memory

    assert ask(answers_api(tales, settings, agents), "Will it rain tomorrow?", user=CODE).status_code == 200
    assert client.get(f"{BASE}/conversations/{conversation_id}").text == html
    assert CODE in html and "llmwiki" in html and "model" in html and "not_in_roster" in html
    assert "37" in html and "Respuesta que recibió el chatbot" in html


def test_help_opens_the_chapter_of_each_screen_of_the_record(client, log):
    add(log, "c1")
    chapter = re.compile(r'help-link"[^>]*href="/help/(\d+)"')
    audit = client.get(f"{BASE}/conversations/c1").text
    assert chapter.findall(audit) == ["11"]
    assert re.search(rf'<a href="{HISTORY}" aria-current="page"', audit), "the tab is still History"
    assert chapter.findall(client.get(HISTORY).text) == ["9"]
    assert chapter.findall(filtered(client, user=CODE)) == ["9"]


def test_the_audit_does_not_change_the_conversation_of_the_reading_screen(client, log, tales):
    add(log, "c1")
    html = client.get(f"{BASE}/conversations/c1").text
    assert "audit-conversation.js" not in html and "audit-columns.js" in html
    assert f'hx-get="{BASE}/conversations/c1/diagram/1"' in html
    assert client.get(f"{BASE}/conversations/c1/diagram/1").status_code == 200
    assert client.get(f"{BASE}/conversations/c1/diagram/2").status_code == 404
    assert client.get(f"{BASE}/conversations/c1/diagram/0").status_code == 404


def test_the_roster_is_the_one_of_the_day_of_the_answer(client, tales, settings, agents, log):
    chatbot = answers_api(tales, settings, agents)
    conversation_id = ask(chatbot, OFF_TOPIC).json()["conversation_id"]
    from domain.tools.wiki_fs import create_page
    create_page(tales.db_path, tales.path, "/wiki/concepts/", "dragon", "Dragonlater", "Text.", [])
    assert "Dragonlater" not in client.get(f"{BASE}/conversations/{conversation_id}").text


def test_a_page_that_no_longer_exists_is_not_a_link(client, tales, settings, agents):
    chatbot = answers_api(tales, settings, agents)
    conversation_id = ask(chatbot).json()["conversation_id"]
    link = f'<a class="mono" href="{BASE}/pages/concepts/cinderella">'
    assert link in client.get(f"{BASE}/conversations/{conversation_id}").text
    (tales.wiki_dir / "concepts" / "cinderella.md").unlink()
    html = client.get(f"{BASE}/conversations/{conversation_id}").text
    assert link not in html and '<span class="mono">/wiki/concepts/cinderella.md</span>' in html


# ── CA10: the screen ─────────────────────────────────────────────────────────

def test_html_in_a_question_and_in_a_code_is_shown_as_text(client, tales, settings, agents):
    chatbot = answers_api(tales, settings, agents)
    code = '<img src=x onerror=alert(1)>"'
    question = "Cinderella <script>alert(2)</script>?"
    conversation_id = ask(chatbot, question, user=code).json()["conversation_id"]
    for html in (client.get(HISTORY).text, filtered(client, user=code, text="<script>"),
                 client.get(f"{BASE}/conversations/{conversation_id}").text,
                 client.post(f"{BASE}/conversations/by-code/confirm", data={"user": code}).text):
        assert "<script>alert" not in html and "<img src=x" not in html
        assert "&lt;" in html


@pytest.mark.parametrize("sql, notice", [
    ("UPDATE turns SET message = json_set(message, '$.verification', json('{\"note\": \"<b>evil</b>\"}'))",
     "tienen HTML"),
    ("UPDATE turns SET message_version = 7", "un formato que esta versión no conoce"),
    ("UPDATE turns SET message = '{<b>evil</b>'", "no se pueden leer"),
])
def test_an_answer_that_cannot_be_read_is_reported_and_not_shown_as_audit(client, log, sql, notice):
    add(log, "c1", question="question", answer="answer")
    raw(log, sql)
    response = client.get(f"{BASE}/conversations/c1")
    assert response.status_code == 200
    html = response.text
    assert notice in html and "question" in html and "answer" in html
    assert not sections(html) and "evil" not in html and "audit-select" not in html
    assert client.get(f"{BASE}/conversations/c1/diagram/1").status_code == 404
    assert listed(client.get(HISTORY).text) == ["c1"] and log.count() == 1


@pytest.mark.parametrize("damage", ["newer", "garbage"])
def test_a_file_that_cannot_be_used_does_not_break_history(client, tales, log, damage):
    add(log, "c1")
    if damage == "newer":
        raw(log, "PRAGMA user_version = 9")
    else:
        log.path.write_bytes(b"not a database" * 200)
        for end in ("-wal", "-shm"):
            log.path.with_name(log.path.name + end).unlink(missing_ok=True)
    before = log.path.read_bytes()
    html = client.get(HISTORY).text
    assert "No se pudieron leer las conversaciones." in html and 'id="history-list"' in html
    assert client.get(f"{BASE}/conversations/c1").status_code == 500
    for path in ("conversations/c1/delete", "conversations/by-code/delete", "conversations.csv"):
        response = client.post(f"{BASE}/{path}", data={"user": CODE})
        assert response.status_code == 303 and "conversations-unusable" in response.headers["location"]
    assert client.post(f"{BASE}/conversations/by-code/confirm", data={"user": CODE}).status_code == 200
    assert log.path.read_bytes() == before


# ── Deletions ────────────────────────────────────────────────────────────────

def test_one_conversation_is_deleted_after_a_confirmation(client, log):
    add(log, "a")
    add(log, "b")
    confirm = client.get(f"{BASE}/conversations/a/confirm").text
    assert "Se borra 1 conversación" in confirm and f'action="{BASE}/conversations/a/delete"' in confirm
    response = client.post(f"{BASE}/conversations/a/delete")
    assert response.status_code == 303
    assert "Se borró 1 conversación." in client.get(response.headers["location"].split("#")[0]).text
    assert listed(client.get(HISTORY).text) == ["b"]


def test_every_conversation_of_the_exact_code_is_deleted(client, log):
    for conversation_id, user in (("a", "legajo-1"), ("b", "legajo-1"), ("c", "legajo-10"), ("d", None)):
        add(log, conversation_id, user)
    html = filtered(client, user="legajo-1", text="no conversation has this")
    assert "Borrar todas las conversaciones de este código" in html
    confirm = client.post(f"{BASE}/conversations/by-code/confirm", data={"user": "legajo-1"}).text
    assert "Se borran 2 conversaciones" in confirm
    assert "Ninguna conversación tiene ese código." in client.post(
        f"{BASE}/conversations/by-code/confirm", data={"user": "legajo"}).text
    response = client.post(f"{BASE}/conversations/by-code/delete", data={"user": "legajo-1"})
    assert "n=2" in response.headers["location"]
    assert sorted(listed(client.get(HISTORY).text)) == ["c", "d"]
    client.post(f"{BASE}/conversations/by-code/delete", data={"user": ""})
    assert log.count() == 2


def test_another_site_cannot_delete(client, log):
    add(log, "a")
    for path in ("conversations/a/delete", "conversations/by-code/delete"):
        response = client.post(f"{BASE}/{path}", data={"user": CODE}, headers={"Sec-Fetch-Site": "cross-site"})
        assert response.status_code == 403
    assert log.count() == 1


# ── CA11 and the downloads ───────────────────────────────────────────────────

def rows(response) -> list[dict]:
    assert response.status_code == 200, response.text
    assert response.headers["content-disposition"] == 'attachment; filename="conversations.csv"'
    assert response.headers["cache-control"] == "no-store"
    return list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))


@pytest.mark.parametrize("start", ["=", "+", "-", "@", "\t", "\r", "\n"])
def test_a_cell_that_a_spreadsheet_would_run_starts_with_an_apostrophe(client, log, start):
    text = start + 'HYPERLINK("x")'
    add(log, "c", text, question=text, answer=text, unsupported_figures=[start + "1"],
        sources={"determined": True, "pages": [{"id": text, "title": "t"}]}, model=text)
    row, = rows(client.post(f"{BASE}/conversations.csv", data={}))
    for column in ("user", "question", "answer", "unsupported_figures", "sources", "model"):
        assert row[column].startswith("'" + start), column
    assert row["turn"] == "1"


def test_the_downloads_follow_the_filters(client, log):
    add(log, "a", "legajo-1", T0, question="licencia, con «coma»\ny salto")
    log.add_turn("a", "legajo-1", record("segunda"), new=False, now=T0 + timedelta(minutes=1))
    add(log, "b", "legajo-2", T0, question="otra")
    found = rows(client.post(f"{BASE}/conversations.csv", data={"user": "legajo-1"}))
    assert [(r["conversation_id"], r["turn"]) for r in found] == [("a", "1"), ("a", "2")]
    assert found[0]["question"] == "licencia, con «coma»\ny salto" and found[0]["date"].endswith("+00:00")
    response = client.post(f"{BASE}/conversations.jsonl", data={"user": "legajo-1"})
    lines = [json.loads(line) for line in response.content.decode().split("\n") if line]
    assert [(line["turn"], line["user"]) for line in lines] == [(1, "legajo-1"), (2, "legajo-1")]
    assert lines[0]["message"]["role"] == "assistant" and lines[0]["message_version"] == 1
    assert len(rows(client.post(f"{BASE}/conversations.csv", data={}))) == 3


# ── Settings (R5) ────────────────────────────────────────────────────────────

def test_the_settings_enable_the_record_and_set_the_term(client, tales):
    html = client.get(f"{BASE}/settings").text
    assert 'name="conversations_enabled"' in html and re.search(r'name="keep_days"[^>]*value="90"', html)
    form = {"conversations_enabled": "on", "keep_days": "30", "ignore": "on", "condense_question": "on"}
    assert "Guardado" in client.post(f"{BASE}/settings", data=form).text
    saved = load_config(tales.path).conversations
    assert (saved.enabled, saved.keep_days) == (True, 30)
    assert not ConversationLog(tales.path).path.exists()
    del form["conversations_enabled"]
    client.post(f"{BASE}/settings", data=form)
    assert load_config(tales.path).conversations.enabled is False


@pytest.mark.parametrize("value", ["0", "-1", "36501", "1.5", "many", ""])
def test_the_settings_refuse_a_term_that_is_not_valid(client, tales, value):
    before = (tales.path / "wiki_config.toml").read_text() if (tales.path / "wiki_config.toml").exists() else None
    html = client.post(f"{BASE}/settings", data={"keep_days": value, "ignore": "on"}).text
    assert "Escribir un número entero, de 1 a 36500." in html or "de 1 a 36500" in html
    after = (tales.path / "wiki_config.toml").read_text() if (tales.path / "wiki_config.toml").exists() else None
    assert before == after


def test_history_says_that_the_api_will_not_start_with_a_bad_value(client, tales, log):
    add(log, "c1")
    configure(tales, 'enabled = "yes"')
    assert "La API de respuestas no va a arrancar" in client.get(HISTORY).text
