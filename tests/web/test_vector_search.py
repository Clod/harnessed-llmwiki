"""The vector search in the interface: the selector of the chat, the list of fragments below an
answer, the Settings fields, and the Maintain screen. The embedding model is simulated."""

from __future__ import annotations

import sqlite3
import tomllib
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from domain.tools.retrieval import Report, Retrieved
from domain.vectors import install, store
from services import chat as chat_service
from tests.helpers.embedding import FakeEmbedder
from tests.web.conftest import SPANISH, WIKI_ID, sse_events
from tests.web.test_ingest import lines_of
from web.app import create_app
from web.render import retrieved_html

pytestmark = pytest.mark.skipif(not store.extension_loads(), reason="sqlite-vec does not load in this Python")

PAGE = f"/w/{WIKI_ID}/pages/concepts/cinderella"
MAINTAIN = f"/w/{WIKI_ID}/maintain"
COMPUTE = f"/w/{WIKI_ID}/vectors/compute"


@pytest.fixture
def embedder():
    return FakeEmbedder()


@pytest.fixture
def app(settings, agents, embedder):
    return create_app(settings, agents_factory=lambda wiki: agents, embedder=embedder)


def enable(wiki, **keys) -> None:
    lines = [f"{k} = {str(v).lower() if isinstance(v, bool) else repr(v)}".replace("'", '"') for k, v in keys.items()]
    (wiki.path / "wiki_config.toml").write_text(
        '[wiki]\nlanguage = "es"\n\n[vectors]\n' + "\n".join(lines) + "\n", encoding="utf-8")


def counts(wiki) -> tuple[int, int]:
    return store.counts(wiki.db_path, "fake")


def orphans(wiki) -> int:
    with sqlite3.connect(wiki.db_path) as conn:
        return conn.execute("SELECT COUNT(*) FROM chunk_vectors WHERE chunk_id NOT IN "
                            "(SELECT id FROM document_chunks)").fetchone()[0]


def select_of(html: str, element_id: str) -> str:
    start = html.index(f'id="{element_id}"')
    return html[start:html.index("</select>", start)]


def ask(client, monkeypatch, **form) -> tuple[str, dict]:
    """Ask in the agent mode; return the stream and the arguments the service received."""
    seen = {}

    async def answer(wiki, agents, messages, **kwargs):
        seen.update(kwargs)
        return chat_service.ChatResult("Una respuesta.", retrieved=Report(
            kwargs["search"], (Retrieved("/wiki/concepts/prince.md", 2, "vector", 0.1834),), only_by_meaning=True))

    monkeypatch.setattr(chat_service, "chat_turn_with_context", answer)
    data = {"message": "¿Quién?", "conversation_id": "c1", "mode": "agent", **form}
    html = client.post(f"/w/{WIKI_ID}/chat", data=data).text
    turn = html.split("/stream")[0].rsplit("/", 1)[-1]
    return client.get(f"/w/{WIKI_ID}/chat/{turn}/stream").text, seen


# ── the selector ─────────────────────────────────────────────────────────────

def test_without_vectors_the_options_are_disabled_and_say_why(client):
    select = select_of(client.get(PAGE).text, "search-mode")
    assert select.count("disabled") == 2 and "todavía no tienen vectores" in select
    assert '<option value="lexical"' in select and 'value="lexical" title' in select


def test_without_the_installation_the_options_are_disabled(settings, agents, monkeypatch):
    monkeypatch.setattr(install, "status", lambda: "missing")
    client = TestClient(create_app(settings, agents_factory=lambda w: agents), cookies=SPANISH)
    select = select_of(client.get(PAGE).text, "search-mode")
    assert select.count("disabled") == 2 and "no está instalada" in select


def test_with_vectors_the_selector_starts_with_the_value_of_the_wiki(client, wiki, embedder):
    store.embed_missing(wiki.db_path, embedder)
    enable(wiki, search="hybrid")
    select = select_of(client.get(PAGE).text, "search-mode")
    assert "disabled" not in select
    assert select[select.index("selected") - 400:select.index("selected")].rfind('value="hybrid"') > 0


# ── the turn ─────────────────────────────────────────────────────────────────

def test_the_mode_of_the_form_reaches_the_service(client, wiki, embedder, monkeypatch):
    store.embed_missing(wiki.db_path, embedder)
    _body, seen = ask(client, monkeypatch, search="vector")
    assert seen["search"] == "vector" and seen["embedder"] is embedder


def test_without_vectors_the_value_of_the_wiki_searches_by_keywords(client, wiki, monkeypatch):
    enable(wiki, search="vector")
    _body, seen = ask(client, monkeypatch)
    assert seen["search"] == "lexical" and seen["embedder"] is None


def test_without_vectors_a_forced_mode_is_kept_so_the_answer_says_the_fallback(client, monkeypatch):
    _body, seen = ask(client, monkeypatch, search="vector")
    assert seen["search"] == "vector"


def test_the_answer_shows_the_list_and_the_warning_also_after_a_reload(client, wiki, embedder, monkeypatch):
    store.embed_missing(wiki.db_path, embedder)
    body, _seen = ask(client, monkeypatch, search="vector")
    answer = "".join(data for _name, data in sse_events(body))
    thread = client.get(f"/w/{WIKI_ID}/chat/c1/thread").text
    for html in (answer, thread):
        assert "Fragmentos que recibió el modelo (1)" in html
        assert "no encontró ningún fragmento" in html
        assert f"/w/{WIKI_ID}/pages/concepts/prince" in html and "0,183" in html and "significado" in html


def test_a_failed_vector_search_is_said_and_nothing_else_is_shown():
    assert "La búsqueda vectorial falló" in retrieved_html("w", Report("vector", failed=True))
    assert retrieved_html("w", Report()) == "" and retrieved_html("w", None) == ""


def test_a_search_without_vectors_is_said():
    html = retrieved_html("w", Report("vector", no_vectors=True))
    assert "no tenía vectores para comparar" in html and "falló" not in html


def test_the_list_escapes_the_name_of_a_document():
    html = retrieved_html("w", Report("lexical", (Retrieved("/<b>x</b>.pdf", 0, "lexical"),)))
    assert "<b>" not in html


# ── writing (AC5) ────────────────────────────────────────────────────────────

def test_editing_and_deleting_a_page_keep_a_vector_per_fragment(client, wiki):
    enable(wiki, enabled=True)
    text = "La reina bailó con los zapatos de hierro hasta el final de la fiesta. " * 5
    assert client.post(f"/w/{WIKI_ID}/edit/concepts/prince", data={"body": text}).status_code == 303
    done, total = counts(wiki)
    assert done == total > 0
    assert client.post(f"/w/{WIKI_ID}/delete/concepts/prince").status_code == 303
    done, after = counts(wiki)
    assert done == after < total and orphans(wiki) == 0


def test_rebuilding_the_index_computes_the_vectors_and_reports_it(client, wiki):
    enable(wiki, enabled=True)
    lines = lines_of(client, client.post(f"/w/{WIKI_ID}/reindex"))
    done, total = counts(wiki)
    assert done == total > 0 and orphans(wiki) == 0
    assert any("Calculando los vectores" in line for line in lines[:-1])


def test_with_the_switch_off_nothing_is_computed(client, wiki, embedder):
    client.post(f"/w/{WIKI_ID}/edit/concepts/prince", data={"body": "Otro texto. " * 20})
    lines_of(client, client.post(f"/w/{WIKI_ID}/reindex"))
    assert counts(wiki)[0] == 0 and embedder.calls == []


def test_a_failure_is_a_line_and_the_operation_ends_well(client, wiki, embedder, monkeypatch):
    enable(wiki, enabled=True)

    def broken(_texts):
        raise RuntimeError("no memory")

    monkeypatch.setattr(embedder, "passages", broken)
    lines = lines_of(client, client.post(f"/w/{WIKI_ID}/reindex"))
    assert any("no memory" in line and line.startswith("⚠️") for line in lines)
    assert lines[-1].startswith("🏁")


# ── Maintain ─────────────────────────────────────────────────────────────────

def test_maintain_counts_and_computes_the_vectors(client, wiki):
    total = counts(wiki)[1]
    assert f"Vectores de los fragmentos · 0/{total}" in client.get(MAINTAIN).text
    lines = lines_of(client, client.post(COMPUTE))
    assert lines[-1] == f"🏁 Vectores: {total} calculados; {total} de {total} fragmentos tienen el suyo"
    html = client.get(MAINTAIN).text
    assert f"· {total}/{total}" in html and COMPUTE not in html


@pytest.mark.parametrize("value, shown, button", [
    ("missing", "No está instalado", True), ("packages", "falta el modelo", True),
    ("unsupported", "Este Python no la puede usar", False)])
def test_maintain_shows_the_status_of_the_installation(settings, agents, monkeypatch, value, shown, button):
    monkeypatch.setattr(install, "status", lambda: value)
    client = TestClient(create_app(settings, agents_factory=lambda w: agents), cookies=SPANISH)
    html = client.get(MAINTAIN).text
    assert shown in html and ('id="install-vectors"' in html) is button
    assert "no está instalada" in client.post(COMPUTE).text


def test_the_installation_runs_every_step_and_is_found_without_a_restart(settings, agents, monkeypatch):
    current = SimpleNamespace(value="missing")
    monkeypatch.setattr(install, "status", lambda: current.value)
    app = create_app(settings, agents_factory=lambda w: agents)
    client = TestClient(app, cookies=SPANISH)
    assert app.state.web.get_embedder() is None
    ran = []

    def run(command, progress):
        ran.append(command)
        if command[1] == "-c":
            current.value = "installed"
        return 0

    app.state.web.run_command = run
    lines = lines_of(client, client.post(f"/w/{WIKI_ID}/vectors/install"))
    assert "domain.vectors.embedder" in ran[-1][2] and str(install.REQUIREMENTS) in ran[-2]
    assert lines[-1].startswith("✓ La búsqueda vectorial está instalada")
    assert app.state.web.get_embedder() is not None


# ── Settings ─────────────────────────────────────────────────────────────────

def test_settings_saves_the_vectors_and_the_number_of_fragments(client, wiki):
    url = f"/w/{WIKI_ID}/settings"
    client.post(url, data={"vectors_enabled": "on", "vectors_search": "hybrid",
                           "wiki_fragments": "3", "source_fragments": "8", "ignore": "on", "condense_question": "on"})
    data = tomllib.loads((wiki.path / "wiki_config.toml").read_text(encoding="utf-8"))
    assert data["vectors"] == {"enabled": True, "search": "hybrid"}
    assert data["pre_retrieval"] == {"wiki_fragments": 3, "source_fragments": 8}


def test_settings_refuses_a_number_of_fragments_out_of_range(client, wiki):
    html = client.post(f"/w/{WIKI_ID}/settings", data={"wiki_fragments": "21", "ignore": "on",
                                                       "condense_question": "on"}).text
    assert "Escribí un número entero, de 1 a 20." in html
    assert not (wiki.path / "wiki_config.toml").exists()
