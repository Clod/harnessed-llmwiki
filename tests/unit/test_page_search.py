"""Tests for the text search of the reading screen (domain/tools/search.py, search_pages)."""

from domain.tools.search import search_pages, split_query
from domain.tools.wiki_fs import create_page
from tests.helpers.workspace import WorkspaceFixture

_PLAZO = (
    "# Plazo fijo\n\n## Definición\n"
    "Un plazo fijo es un depósito a una **tasa** fija pactada al inicio.\n\n"
    "## Contexto\nLa tasa del plazo fijo depende del banco.\n"
)
_CAUCION = (
    "# Caución bursátil\n\n## Definición\n"
    "Una caución es un préstamo de muy corto plazo con garantía en BYMA.\n"
)
_PLAZOS = "# Plazos fijos\n\nLos plazos fijos tradicionales pagan intereses al vencimiento.\n"


def _wiki(ws: WorkspaceFixture) -> str:
    for slug, title, body in (("plazo-fijo", "Plazo fijo", _PLAZO),
                              ("caucion", "Caución bursátil", _CAUCION),
                              ("plazos", "Plazos fijos", _PLAZOS)):
        create_page(ws.db_path, ws.workspace, "/wiki/concepts/", slug, title, body, [], language="es")
    return ws.db_path


def _pages(result) -> list[str]:
    return [h.page for h in result.hits]


def test_split_query_separates_phrases_and_loose_words() -> None:
    assert split_query('"plazo  fijo" tasa') == (["plazo fijo"], ["tasa"])
    assert split_query('"abc') == ([], ["abc"])
    assert split_query('"" tasa') == ([], ["tasa"])


def test_a_word_of_the_text_finds_the_page_once(tmp_workspace: WorkspaceFixture) -> None:
    result = search_pages(_wiki(tmp_workspace), "tasa", "es")
    assert _pages(result) == ["concepts/plazo-fijo"]
    assert not result.widened


def test_accents_do_not_count_without_quotes(tmp_workspace: WorkspaceFixture) -> None:
    db = _wiki(tmp_workspace)
    assert _pages(search_pages(db, "caucion", "es")) == _pages(search_pages(db, "caución", "es")) == ["concepts/caucion"]


def test_no_page_with_every_word_widens_to_any_word(tmp_workspace: WorkspaceFixture) -> None:
    result = search_pages(_wiki(tmp_workspace), "tasa caución", "es")
    assert result.widened
    assert set(_pages(result)) == {"concepts/plazo-fijo", "concepts/caucion"}


def test_a_phrase_must_appear_literally(tmp_workspace: WorkspaceFixture) -> None:
    db = _wiki(tmp_workspace)
    # The index compares stems, so "plazos fijos" reaches the stem of "plazo fijo"; the literal
    # filter keeps only the page that has the phrase as written.
    assert _pages(search_pages(db, '"plazos fijos"', "es")) == ["concepts/plazos"]
    assert _pages(search_pages(db, '"plazo fijó"', "es")) == []


def test_a_phrase_never_widens(tmp_workspace: WorkspaceFixture) -> None:
    result = search_pages(_wiki(tmp_workspace), '"plazo fijo" caución', "es")
    assert result.hits == [] and not result.widened


def test_markdown_marks_do_not_break_a_phrase(tmp_workspace: WorkspaceFixture) -> None:
    assert _pages(search_pages(_wiki(tmp_workspace), '"una tasa fija"', "es")) == ["concepts/plazo-fijo"]


def test_the_snippet_highlights_the_word_in_any_form(tmp_workspace: WorkspaceFixture) -> None:
    hit = search_pages(_wiki(tmp_workspace), "tasas", "es").hits[0]
    assert ("tasa", True) in hit.snippet
    assert hit.title == "Plazo fijo"


def test_an_empty_query_finds_nothing(tmp_workspace: WorkspaceFixture) -> None:
    assert search_pages(_wiki(tmp_workspace), '  "" ', "es").hits == []


def test_the_snippet_leaves_out_the_headings(tmp_workspace: WorkspaceFixture) -> None:
    hit = search_pages(_wiki(tmp_workspace), "depósito", "es").hits[0]
    text = "".join(t for t, _ in hit.snippet)
    assert "Definición" not in text and text.startswith("Un plazo fijo es un depósito")
    assert hit.section == "Definición"
