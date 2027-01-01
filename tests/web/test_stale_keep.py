"""A stale page that the user reviewed can be kept: the page says it is stale, and **Keep the
page** removes the mark without deleting or rewriting the page."""

from __future__ import annotations

from domain.tools.db import get_connection
from services.wiki import list_pages, page_version, read_page, save_page
from tests.web.conftest import WIKI_ID

PAGE = "concepts/prince"
PAGE_URL = f"/w/{WIKI_ID}/pages/{PAGE}"
KEEP_URL = f"/w/{WIKI_ID}/stale/keep/{PAGE}"
NOTICE = "Esta página está obsoleta desde el 2026-10-01"
KEPT = "Se conservó la página «Prince»"


def mark_stale(wiki, page: str = PAGE) -> None:
    with get_connection(wiki.db_path) as conn:
        conn.execute("UPDATE documents SET stale_since = '2026-10-01 10:00:00' WHERE relative_path = ?",
                     (f"wiki/{page}.md",))
        conn.commit()


def stale_since(wiki, page: str = PAGE) -> str | None:
    with get_connection(wiki.db_path) as conn:
        return conn.execute("SELECT stale_since FROM documents WHERE relative_path = ?",
                            (f"wiki/{page}.md",)).fetchone()["stale_since"]


def test_only_a_stale_page_shows_the_notice_and_the_button(client, wiki):
    mark_stale(wiki)
    html = client.get(PAGE_URL).text
    assert NOTICE in html and f'action="{KEEP_URL}"' in html
    other = client.get(f"/w/{WIKI_ID}/pages/concepts/cinderella").text
    assert "Esta página está obsoleta" not in other and "/stale/keep/" not in other


def test_maintain_offers_to_keep_each_stale_page(client, wiki):
    mark_stale(wiki)
    mark_stale(wiki, "summaries/tale")
    html = client.get(f"/w/{WIKI_ID}/maintain").text
    assert f'action="{KEEP_URL}"' in html and f'action="/w/{WIKI_ID}/stale/keep/summaries/tale"' in html


def test_keeping_from_the_page_returns_to_it_and_the_deletion_spares_it(client, wiki):
    mark_stale(wiki)
    mark_stale(wiki, "summaries/tale")
    text, version = read_page(wiki, PAGE), page_version(wiki, PAGE)
    response = client.post(KEEP_URL)
    assert response.status_code == 303
    assert response.headers["location"] == f"{PAGE_URL}?notice=stale-kept&title=Prince"
    shown = client.get(response.headers["location"]).text
    assert KEPT in shown and "Esta página está obsoleta" not in shown
    assert stale_since(wiki) is None
    assert read_page(wiki, PAGE) == text and page_version(wiki, PAGE) == version
    assert client.post(f"/w/{WIKI_ID}/stale/delete").headers["location"].endswith("n=1")
    pages = list_pages(wiki)
    assert PAGE in pages and "summaries/tale" not in pages


def test_keeping_from_maintain_returns_to_maintain(client, wiki):
    mark_stale(wiki)
    response = client.post(KEEP_URL, data={"screen": "maintain"})
    assert response.headers["location"] == f"/w/{WIKI_ID}/maintain?notice=stale-kept&title=Prince"
    shown = client.get(response.headers["location"]).text
    assert KEPT in shown and "No hay páginas obsoletas." in shown


def test_saving_an_edit_does_not_remove_the_mark(client, wiki):
    mark_stale(wiki)
    save_page(wiki, PAGE, "A corrected spelling.", page_version(wiki, PAGE))
    assert stale_since(wiki) is not None


def test_keeping_a_page_that_does_not_exist_is_a_404(client, wiki):
    for page in ("concepts/nobody", "index", "../sources/x"):
        assert client.post(f"/w/{WIKI_ID}/stale/keep/{page}").status_code == 404


def test_a_busy_wiki_keeps_the_mark(client, app, wiki):
    mark_stale(wiki)
    entry = app.state.web.get_wiki(WIKI_ID)
    assert entry.busy.acquire(blocking=False)
    try:
        response = client.post(KEEP_URL)
    finally:
        entry.busy.release()
    assert response.headers["location"] == f"{PAGE_URL}?notice=busy"
    assert stale_since(wiki) is not None
