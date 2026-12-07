"""The text search of the index column: the "Text" switch and GET /w/{wiki}/search."""

from domain.tools.wiki_fs import create_page

from tests.web.conftest import WIKI_ID


def test_the_reading_screen_has_one_box_and_the_text_switch(client):
    html = client.get(f"/w/{WIKI_ID}/pages/concepts/cinderella").text
    assert html.count('type="search"') == 1
    assert 'id="index-mode"' in html and 'role="switch"' in html
    assert 'data-text-placeholder="Buscar en texto…"' in html
    assert 'id="search-results" hidden' in html


def test_the_search_lists_each_page_once_with_its_snippet(client):
    html = client.get(f"/w/{WIKI_ID}/search", params={"q": "slippers"}).text
    for page in ("concepts/cinderella", "concepts/prince", "summaries/tale"):
        assert html.count(f'href="/w/{WIKI_ID}/pages/{page}"') == 1
    assert "<mark>slipper</mark>" in html


def test_no_page_with_every_word_shows_the_widened_note(client):
    html = client.get(f"/w/{WIKI_ID}/search", params={"q": "slipper dragon"}).text
    assert "Ninguna página contiene todas las palabras." in html
    assert "concepts/cinderella" in html


def test_no_match_says_so(client):
    html = client.get(f"/w/{WIKI_ID}/search", params={"q": '"glass shoe"'}).text
    assert "Ninguna página contiene esas palabras." in html


def test_an_empty_query_returns_nothing(client):
    assert client.get(f"/w/{WIKI_ID}/search", params={"q": "  "}).text.strip() == ""


def test_the_text_of_a_page_is_escaped(client, wiki):
    create_page(wiki.db_path, wiki.path, "/wiki/concepts/", "markup", "Markup",
                "A dragon wrote <b>bold</b> here.", [])
    html = client.get(f"/w/{WIKI_ID}/search", params={"q": "dragon"}).text
    assert "<b>" not in html and "&lt;b" in html
