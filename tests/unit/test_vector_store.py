"""The vectors of the fragments (`domain/vectors/store.py`), with a simulated model."""

import sqlite3

import pytest

from domain.tools.db import get_connection, open_db, seed_workspace_row
from domain.tools.wiki_fs import create_page, delete_page, write_page_content
from domain.vectors import store
from tests.helpers.embedding import FakeEmbedder

needs_extension = pytest.mark.skipif(
    not store.extension_loads(), reason="sqlite-vec does not load in this Python")

PAGES = {
    "final": "Le pusieron zapatos de hierro y tuvo que bailar.\n",
    "oficio": "Los enanos sacaban metal de las minas.\n",
    "ahorro": "El banco paga interés por el depósito.\n",
}


@pytest.fixture
def wiki(tmp_path):
    db = str(tmp_path / ".llmwiki" / "index.db")
    open_db(db).close()
    seed_workspace_row(db, "w")
    (tmp_path / "wiki").mkdir()
    for slug, body in PAGES.items():
        create_page(db, tmp_path, "/wiki/concepts/", slug, slug.title(), body, [], language="es")
    return db, tmp_path


def vectors(db):
    with get_connection(db) as conn:
        return conn.execute("SELECT COUNT(*) FROM chunk_vectors").fetchone()[0]


def test_an_old_index_gets_the_table_when_it_opens(tmp_path):
    db = str(tmp_path / "old.db")
    conn = open_db(db)
    conn.executescript("DROP TRIGGER chunk_vectors_stale; DROP TABLE chunk_vectors;")
    conn.close()
    assert vectors(db) == 0


def test_embed_missing_computes_each_fragment_once(wiki):
    db, _ = wiki
    embedder = FakeEmbedder()
    lines = []
    assert store.counts(db, "fake") == (0, 3)
    assert store.embed_missing(db, embedder, lines.append) == 3
    assert store.counts(db, "fake") == (3, 3)
    assert len(lines) == 1
    assert store.embed_missing(db, embedder, lines.append) == 0
    assert embedder.calls == [3]
    assert len(lines) == 1          # nothing to compute, nothing to say


def test_a_long_run_is_written_in_steps(wiki, monkeypatch):
    """A stop in the middle keeps what was computed, and the next call goes on from there."""
    db, _ = wiki
    monkeypatch.setattr(store, "_STEP", 2)

    class Stops(FakeEmbedder):
        def passages(self, texts):
            if self.calls:
                raise RuntimeError("stopped")
            return super().passages(texts)

    with pytest.raises(RuntimeError):
        store.embed_missing(db, Stops())
    assert store.counts(db, "fake") == (2, 3)
    assert store.embed_missing(db, FakeEmbedder()) == 1


def test_a_vector_of_another_model_does_not_count_and_is_replaced(wiki):
    db, _ = wiki
    store.embed_missing(db, FakeEmbedder("old"))
    assert store.counts(db, "new") == (0, 3)
    assert store.embed_missing(db, FakeEmbedder("new")) == 3
    assert vectors(db) == 3


def test_an_edited_page_loses_its_vector_and_gets_a_new_one(wiki):
    db, root = wiki
    store.embed_missing(db, FakeEmbedder())
    write_page_content(db, root, "/wiki/concepts/", "oficio", "Los enanos cantaban.\n")
    assert store.counts(db, "fake") == (2, 3)
    assert store.embed_missing(db, FakeEmbedder()) == 1


def test_a_fragment_whose_text_changes_in_place_loses_its_vector(wiki):
    """`repair` rewrites the image links of a fragment with an UPDATE."""
    db, _ = wiki
    store.embed_missing(db, FakeEmbedder())
    with get_connection(db) as conn, conn:
        conn.execute("UPDATE document_chunks SET content = content")
        assert conn.execute("SELECT COUNT(*) FROM chunk_vectors").fetchone()[0] == 3
        conn.execute("UPDATE document_chunks SET content = 'otro' WHERE content LIKE '%enanos%'")
    assert store.counts(db, "fake") == (2, 3)


def test_without_the_extension_the_wiki_writes_and_deletes(wiki, monkeypatch):
    """The reason for an ordinary table: only the search needs `sqlite-vec`."""
    monkeypatch.setattr(store, "python_loads_extensions", lambda: False)
    db, root = wiki
    assert not store.extension_loads()
    store.embed_missing(db, FakeEmbedder())
    assert delete_page(db, root, "/wiki/concepts/", "oficio")
    assert store.counts(db, "fake") == (2, 2)
    assert vectors(db) == 2          # no vector stays without its fragment
    with pytest.raises(store.ExtensionUnavailableError):
        store.nearest(db, [1, 0, 0], "fake")


def test_a_failure_of_the_extension_is_reported_as_unavailable(monkeypatch):
    if not store.python_loads_extensions():
        pytest.skip("this Python does not load extensions")
    sqlite_vec = pytest.importorskip("sqlite_vec")

    def fails(conn):
        raise sqlite3.OperationalError("not authorized")

    monkeypatch.setattr(sqlite_vec, "load", fails)
    assert not store.extension_loads()


@needs_extension
def test_nearest_finds_the_subject_without_a_shared_word(wiki):
    db, _ = wiki
    embedder = FakeEmbedder()
    store.embed_missing(db, embedder)
    rows = store.nearest(db, embedder.query("¿Cómo castigaron a la reina?"), "fake", limit=2)
    assert [row["filename"] for row in rows][0] == "final.md"
    assert len(rows) == 2
    assert rows[0]["distance"] < 0.01 < rows[1]["distance"]
    assert {"content", "page", "filename", "title", "path", "file_type", "header_breadcrumb",
            "chunk_index"} <= rows[0].keys()


@needs_extension
def test_nearest_respects_the_scope_the_model_and_the_failed_documents(wiki):
    db, _ = wiki
    embedder = FakeEmbedder()
    store.embed_missing(db, embedder)
    query = embedder.query("reina")
    assert len(store.nearest(db, query, "fake", scope="wiki")) == 3
    assert store.nearest(db, query, "fake", scope="sources") == []
    assert store.nearest(db, query, "other") == []
    with get_connection(db) as conn, conn:
        conn.execute("UPDATE documents SET status = 'failed' WHERE filename = 'final.md'")
    assert "final.md" not in [row["filename"] for row in store.nearest(db, query, "fake")]
