"""The search modes of a chat turn (`domain/tools/retrieval.py`)."""

import asyncio
from datetime import date
from types import SimpleNamespace

import pytest

from domain.chat import preretrieval
from domain.chat.tools import search_source_chunks
from domain.chat.wiki_tools import search_wiki_fts
from domain.chat.workflow import catalog
from domain.tools import retrieval
from domain.tools.db import get_connection, open_db, seed_workspace_row
from domain.tools.wiki_fs import create_page
from domain.vectors import store
from tests.helpers.embedding import FakeEmbedder

needs_extension = pytest.mark.skipif(
    not store.extension_loads(), reason="sqlite-vec does not load in this Python")

QUESTION = "¿Cómo castigaron a la reina al final del cuento?"
PAGES = {
    "zapatos": "Le pusieron zapatos de hierro y tuvo que bailar.\n",      # answers, shares no word
    "cuento": "Este cuento tiene un final conocido.\n",                 # shares two words
    "ahorro": "El banco paga interés por el depósito.\n",
}


def row(name, index=0, **extra):
    return {"path": "/sources/", "filename": name, "chunk_index": index, "content": name, **extra}


def names(rows):
    return [r["filename"] for r in rows]


@pytest.fixture
def wiki(tmp_path):
    """The same three texts as wiki pages and as source documents, with their vectors."""
    (tmp_path / "wiki_config.toml").write_text('[wiki]\nlanguage = "es"\n', encoding="utf-8")
    db = str(tmp_path / ".llmwiki" / "index.db")
    open_db(db).close()
    seed_workspace_row(db, "w")
    (tmp_path / "wiki").mkdir()
    for kind in ("concepts", "copies"):
        for slug, body in PAGES.items():
            create_page(db, tmp_path, f"/wiki/{kind}/", slug, slug.title(), body, [], language="es")
    with get_connection(db) as conn, conn:
        conn.execute("UPDATE documents SET source_kind = 'source' WHERE path = '/wiki/copies/'")
    store.embed_missing(db, FakeEmbedder())
    return db


# ── the merge ────────────────────────────────────────────────────────────────

def test_alternate_takes_turns_and_repeats_nothing():
    near = [row("a"), row("b"), row("c")]
    words = [row("x"), row("a"), row("y"), row("z")]
    assert names(retrieval.alternate(near, words)) == ["a", "x", "b", "c", "y", "z"]


def test_two_fragments_of_one_document_are_different():
    assert len(retrieval.alternate([row("a", 0)], [row("a", 1)])) == 2


@pytest.mark.parametrize("value, mode", [
    ("vector", "vector"), ("hybrid", "hybrid"), ("lexical", "lexical"),
    (None, "lexical"), ("", "lexical"), ("otro", "lexical"), (3, "lexical"),
])
def test_an_invalid_mode_is_the_keyword_search(value, mode):
    assert retrieval.search_mode(value) == mode


def test_the_search_of_the_model_loses_its_fts_syntax():
    assert retrieval._plain('"plazo fijo" AND (uva OR cer*)') == "plazo fijo uva cer"


# ── the mode of the turn ─────────────────────────────────────────────────────

def test_without_a_session_or_by_keywords_the_rows_are_the_same_object(wiki):
    lexical = [row("a")]
    assert retrieval.combine(wiki, "x", lexical, scope="all", limit=4) is lexical
    with retrieval.using("lexical", FakeEmbedder()):
        assert retrieval.combine(wiki, "x", lexical, scope="all", limit=4) is lexical
    with retrieval.using("vector", None) as session:      # no model: by keywords
        assert session.mode == "lexical"
        assert retrieval.combine(wiki, "x", lexical, scope="all", limit=4) is lexical
    assert retrieval.current() is None


def test_a_failure_of_the_vector_search_goes_on_by_keywords(wiki, monkeypatch):
    def fails(*args, **kwargs):
        raise store.ExtensionUnavailableError("no")

    monkeypatch.setattr(store, "nearest", fails)
    with retrieval.using("vector", FakeEmbedder()) as session:
        blocks = preretrieval.retrieve_source_chunks(wiki, QUESTION, language="es")
    assert [b.split("\n")[0] for b in blocks] == ["[/wiki/copies/cuento.md]"]
    report = session.report()
    assert report.failed and not report.only_by_meaning


# ── the four searches of the chat ────────────────────────────────────────────

def sources(wiki, mode, limit=4, question=QUESTION):
    with retrieval.using(mode, FakeEmbedder()) as session:
        blocks = preretrieval.retrieve_source_chunks(wiki, question, limit=limit, language="es")
    return [b.split("\n")[0].rsplit("/", 1)[-1].rstrip("]") for b in blocks], session.report()


@needs_extension
def test_the_source_search_in_the_three_modes(wiki):
    found, report = sources(wiki, "lexical")
    assert found == ["cuento.md"]                            # the page that answers is not there
    assert [(f.origin, f.distance) for f in report.fragments] == [("lexical", None)]

    found, report = sources(wiki, "vector", limit=2)
    assert found[0] == "zapatos.md" and len(found) == 2
    assert report.fragments[0].origin == "vector" and report.fragments[0].distance < 0.01
    assert not report.only_by_meaning                        # the keyword search found "cuento"

    found, report = sources(wiki, "hybrid", limit=2)
    assert found == ["zapatos.md", "cuento.md"]


@needs_extension
def test_a_fragment_of_the_two_searches_says_so_and_keeps_its_distance(wiki):
    _, report = sources(wiki, "hybrid", limit=4)
    cuento = next(f for f in report.fragments if f.page.endswith("cuento.md"))
    assert cuento.origin == "both" and cuento.distance is not None


@needs_extension
def test_only_by_meaning_when_the_keyword_search_finds_nothing(wiki):
    _, report = sources(wiki, "vector", question="castigaron reina")
    assert report.only_by_meaning and report.fragments
    _, report = sources(wiki, "lexical", question="castigaron reina")
    assert not report.only_by_meaning and report.fragments == ()


@needs_extension
def test_the_pages_the_question_names_come_first_in_every_mode(wiki):
    named = ["[/wiki/concepts/ahorro.md]\nEl banco paga interés por el depósito."]
    for mode in retrieval.SEARCH_MODES:
        with retrieval.using(mode, FakeEmbedder()) as session:
            blocks = preretrieval.retrieve_wiki(wiki, QUESTION, limit=2, language="es", named=named)
        assert blocks[0] == named[0] and len(blocks) == 2
        first, second = session.report().fragments
        assert (first.page, first.origin, first.chunk_index) == ("/wiki/concepts/ahorro.md", "named", None)
        assert second.page == ("/wiki/concepts/cuento.md" if mode == "lexical" else "/wiki/concepts/zapatos.md")


@needs_extension
def test_the_tools_of_the_agent_follow_the_mode_of_the_turn(wiki):
    ctx = SimpleNamespace(deps=wiki)
    search = "castigaron reina"
    assert search_wiki_fts(ctx, search).startswith("No wiki pages found")
    assert asyncio.run(search_source_chunks(ctx, search)).startswith("No results found")
    with retrieval.using("vector", FakeEmbedder()) as session:
        pages = search_wiki_fts(ctx, search, limit=1)
        documents = asyncio.run(search_source_chunks(ctx, search, limit=1))
    assert "zapatos de hierro" in pages and "the nearest by meaning" in pages
    assert "zapatos de hierro" in documents and "the nearest by meaning" in documents
    report = session.report()
    assert [f.page for f in report.fragments] == ["/wiki/concepts/zapatos.md", "/wiki/copies/zapatos.md"]
    assert report.only_by_meaning


# ── the report ───────────────────────────────────────────────────────────────

def test_the_report_counts_only_the_searches_that_reached_the_model():
    with retrieval.using("vector", FakeEmbedder()) as session:
        retrieval.record([row("a.md")], [row("a.md")])
        retrieval.record([row("b.pdf", distance=0.2)], [])
    assert not session.report().only_by_meaning
    report = session.report(["b.pdf"])
    assert [f.page for f in report.fragments] == ["/sources/b.pdf"] and report.only_by_meaning
    assert session.report([]).fragments == ()


@pytest.mark.parametrize("key, warned", [("Blue", False), ("Cripto", True)])
def test_the_data_rows_of_a_named_key_answer_so_the_report_does_not_warn(key, warned):
    """"¿Y el blue?": the keyword search finds no fragment, and the price comes from the dataset.
    A key without rows leaves the warning."""
    rows = [SimpleNamespace(clave="Blue", metrica="venta", valor=1240.0, unidad="ARS", dims={},
                            as_of=date(2026, 6, 25), fuente="ambito.com")]
    turn = preretrieval.PreRetrievalTurn.__new__(preretrieval.PreRetrievalTurn)
    turn.category, turn.source = ("dolar", ["Blue"], [key], rows), None
    turn.injection = preretrieval.DatasetInjection([], [], [])
    turn.plan = preretrieval.tier1_plan(["[/wiki/concepts/bcra.md]\nEl BCRA."])
    with retrieval.using("vector", FakeEmbedder()) as session:
        retrieval.record([row("bcra.md", distance=0.18)], [])
        asyncio.run(catalog.dataset_rows(SimpleNamespace(state=turn)))
    report = session.report(["bcra.md"])
    assert report.fragments and report.only_by_meaning is warned


def test_a_fragment_found_twice_appears_once():
    with retrieval.using("vector", FakeEmbedder()) as session:
        retrieval.record([row("a"), row("b")], [])
        retrieval.record([row("b"), row("c")], [])
    assert [f.page for f in session.report().fragments] == ["/sources/a", "/sources/b", "/sources/c"]


# ── the number of fragments ──────────────────────────────────────────────────

def test_the_number_of_fragments_comes_from_the_wiki():
    turn = SimpleNamespace(config=SimpleNamespace())
    assert (preretrieval.wiki_limit(turn), preretrieval.source_limit(turn)) == (6, 4)
    turn.config = SimpleNamespace(wiki_fragments=2, source_fragments=8)
    assert (preretrieval.wiki_limit(turn), preretrieval.source_limit(turn)) == (2, 8)


def test_the_trace_attributes_exist_only_when_vectors_search():
    rows = [{"path": "/", "filename": "a.pdf", "chunk_index": 1, "distance": 0.12345}]
    with retrieval.using("vector", FakeEmbedder()):
        assert retrieval.record(rows, []) == {
            "search": "vector", "vector_query": "", "lexical_hits": 0,
            "found_by": ["/a.pdf#1: vector, 0.123"], "distances": [0.123]}
    with retrieval.using("lexical", None):
        assert retrieval.record(rows, rows) == {}
    assert retrieval.record(rows, rows) == {}


def test_without_any_vector_the_keyword_rows_stay(tmp_path):
    from services.wiki import open_wiki

    if not store.extension_loads():
        pytest.skip("sqlite-vec does not load in this Python")
    wiki = open_wiki(tmp_path / "empty")
    rows = [{"filename": "a.pdf", "chunk_index": 1}]
    with retrieval.using("vector", FakeEmbedder()) as session:
        assert retrieval.combine(wiki.db_path, "x", rows, scope="all", limit=4) is rows
        assert not session.failed and not session.report().no_vectors      # no fragment lacks its vector


@needs_extension
def test_a_scope_without_vectors_goes_on_by_keywords_and_is_reported(wiki):
    """The calculation stopped halfway: other fragments may have their vector, these do not."""
    with get_connection(wiki) as conn:
        conn.execute("DELETE FROM chunk_vectors")
        conn.commit()
    with retrieval.using("vector", FakeEmbedder()) as session:
        blocks = preretrieval.retrieve_source_chunks(wiki, QUESTION, language="es")
        assert retrieval.attributes()["fallback"] == "no vectors"
    report = session.report()
    assert blocks and report.no_vectors and not report.failed and not report.only_by_meaning
