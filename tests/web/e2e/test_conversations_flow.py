"""The conversations of the answers API in a browser: filter by user code, open an audit, go
back to Read and delete every conversation of a code. Simulated agents, no model call."""

from __future__ import annotations

from fastapi.testclient import TestClient
from playwright.sync_api import expect

from domain.chat.config import load_config
from services.wiki import open_wiki
from tests.web.e2e.test_flows import CONCEPT, ask, goto
from web import api

KEY = "e2e-key"
QUESTION = "¿Qué es un plazo fijo UVA?"


def _record(live) -> None:
    """Two conversations of one code and one of another, written by the answers API."""
    config = live.wiki_dir / "wiki_config.toml"
    config.write_text(config.read_text(encoding="utf-8") + "\n[conversations]\nenabled = true\n", encoding="utf-8")
    assert load_config(live.wiki_dir).conversations.enabled
    application = api.create_api(open_wiki(live.wiki_dir), key=KEY, settings=live.app.state.web.settings,
                                 agents_factory=lambda wiki: live.agents)
    client = TestClient(application, headers={"Authorization": f"Bearer {KEY}"})
    for user, question in (("legajo-1", QUESTION), ("legajo-1", "¿Qué es una caución?"), ("legajo-2", QUESTION)):
        response = client.post("/v1/answers", json={"question": question, "user": user})
        assert response.json()["recorded"] is True, response.text


def _stored_conversation(page) -> str | None:
    return page.evaluate("() => sessionStorage.getItem('llmwiki.conversation.finanzas-argentinas')")


def test_filter_audit_back_to_read_and_delete_the_conversations_of_a_code(page, live):
    _record(live)
    # A conversation of the reading screen.
    goto(page, live, f"pages/{CONCEPT}")
    ask(page, "¿Qué es una caución?")
    expect(page.locator("#messages .a")).to_contain_text("caución bursátil")
    own = _stored_conversation(page)
    assert own

    goto(page, live, "history")
    section = page.locator("#conversations")
    rows = section.locator(".conversation-list tbody tr")
    expect(rows).to_have_count(3)
    section.get_by_label("Código de usuario").fill("legajo-1")
    section.get_by_role("button", name="Filtrar", exact=True).click()
    expect(rows).to_have_count(2)
    assert "legajo" not in page.url
    with page.expect_download() as download:
        section.get_by_role("button", name="Descargar CSV").click()
    assert download.value.suggested_filename == "conversations.csv"

    section.get_by_role("link", name=QUESTION).click()
    expect(page.get_by_role("heading", name="Auditoría de la conversación")).to_be_visible()
    expect(page.get_by_text("legajo-1")).to_be_visible()
    expect(page.locator("#audit-diagrams svg").first).to_be_visible()
    assert _stored_conversation(page) == own

    page.locator(".tabs").get_by_role("link", name="Leer").click()
    expect(page.locator("#messages")).to_contain_text("caución bursátil")
    assert _stored_conversation(page) == own

    goto(page, live, "history")
    section.get_by_label("Código de usuario").fill("legajo-1")
    section.get_by_role("button", name="Filtrar", exact=True).click()
    section.get_by_role("button", name="Borrar todas las conversaciones de este código").click()
    confirm = page.locator("#confirm-code .confirm")
    expect(confirm).to_contain_text("Se borran 2 conversaciones")
    confirm.get_by_role("button", name="Borrar", exact=True).click()
    expect(page.get_by_text("Se borraron 2 conversaciones.")).to_be_visible()
    expect(rows).to_have_count(1)
    expect(rows).to_contain_text("legajo-2")
