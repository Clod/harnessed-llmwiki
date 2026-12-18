"""The vectors of the fragments: the table `chunk_vectors`, and the search of the nearest ones.

`chunk_vectors` is an ordinary table. `sqlite-vec`, a SQLite extension, only adds the function
that compares two vectors (`vec_distance_cosine`), so a wiki with vectors opens, ingests and
deletes on a computer where the extension does not load. The virtual table of the extension
(`vec0`) does not allow that: without the extension, deleting a fragment raises
"no such module: vec0".

The vectors are derived from the fragments. A deleted fragment takes its vector with it, and a
fragment whose text changes loses it (triggers of `database/sqlite_schema.sql`);
`embed_missing` computes the ones that are missing.
"""

from __future__ import annotations

import logging
import sqlite3
import struct
from collections.abc import Callable, Sequence

from domain.messages import M_
from domain.tools.db import get_connection
from domain.vectors.embedder import Embedder

logger = logging.getLogger(__name__)

# Fragments computed and written in one step: a failure or a stop keeps the earlier steps.
_STEP = 64


class ExtensionUnavailableError(RuntimeError):
    """This Python cannot load `sqlite-vec`: the package is missing, or the interpreter was
    built without extension loading (the installer of python.org, on macOS)."""


def python_loads_extensions() -> bool:
    """True if the `sqlite3` of this Python was built with extension loading."""
    return hasattr(sqlite3.Connection, "enable_load_extension")


def load_extension(conn: sqlite3.Connection) -> None:
    """Load `sqlite-vec` into `conn`. Raises `ExtensionUnavailableError` when it cannot."""
    if not python_loads_extensions():
        raise ExtensionUnavailableError("this Python does not load SQLite extensions")
    try:
        import sqlite_vec

        conn.enable_load_extension(True)
        try:
            sqlite_vec.load(conn)
        finally:
            conn.enable_load_extension(False)
    except (ImportError, sqlite3.Error) as exc:
        raise ExtensionUnavailableError(str(exc)) from exc


def extension_loads() -> bool:
    """True if `sqlite-vec` is installed and loads in this Python."""
    conn = sqlite3.connect(":memory:")
    try:
        load_extension(conn)
        return True
    except ExtensionUnavailableError:
        return False
    finally:
        conn.close()


def pack(vector: Sequence[float]) -> bytes:
    """A vector as the bytes `sqlite-vec` reads: 32-bit floats, little-endian."""
    return struct.pack(f"<{len(vector)}f", *vector)


def counts(db_path: str, model: str) -> tuple[int, int]:
    """`(with_vector, total)`: the searchable fragments of the wiki that have a vector of
    `model`, and all the searchable fragments."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT COUNT(v.chunk_id), COUNT(*) FROM document_chunks dc "
            "JOIN documents d ON d.id = dc.document_id "
            "LEFT JOIN chunk_vectors v ON v.chunk_id = dc.id AND v.model = ? "
            "WHERE d.status != 'failed'", (model,)).fetchone()
    return row[0], row[1]


def embed_missing(db_path: str, embedder: Embedder,
                  progress: Callable[[str], None] | None = None) -> int:
    """Compute the vector of every fragment that has none of `embedder`; return how many.

    It does not need the extension: it only writes rows. A vector of another model is
    replaced. Every operation that writes fragments ends with this call, so the places that
    insert fragments do not know about vectors.
    """
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT dc.id, dc.content FROM document_chunks dc "
            "JOIN documents d ON d.id = dc.document_id "
            "LEFT JOIN chunk_vectors v ON v.chunk_id = dc.id AND v.model = ? "
            "WHERE v.chunk_id IS NULL AND d.status != 'failed' "
            "ORDER BY d.relative_path, dc.chunk_index", (embedder.name,)).fetchall()
        if rows and progress:
            progress(M_("🧭 Computing the vectors of %(n)s fragment(s)", n=len(rows)))
        for first in range(0, len(rows), _STEP):
            step = rows[first:first + _STEP]
            vectors = embedder.passages([row["content"] for row in step])
            with conn:
                conn.executemany(
                    "INSERT OR REPLACE INTO chunk_vectors (chunk_id, model, embedding) VALUES (?,?,?)",
                    [(row["id"], embedder.name, pack(v)) for row, v in zip(step, vectors, strict=True)])
    return len(rows)


def nearest(db_path: str, vector: Sequence[float], model: str, *,
            scope: str = "all", limit: int = 10) -> list[dict]:
    """The `limit` fragments whose vectors are nearest to `vector`, nearest first.

    Same rows as `domain.tools.search.search_chunks`, with `distance` in place of `score`:
    the cosine distance, from 0 (same direction) to 2. It compares `vector` with every vector
    of the scope (18 ms with 20,000 fragments). It always returns the nearest fragments, also
    when none of them is about the question.

    scope: "all" | "wiki" | "sources"
    Raises `ExtensionUnavailableError` when `sqlite-vec` does not load.
    """
    sql = (
        "SELECT dc.id AS chunk_id, dc.content, dc.page, dc.header_breadcrumb, dc.chunk_index, "
        "d.filename, d.title, d.path, d.file_type, "
        "vec_distance_cosine(v.embedding, ?) AS distance "
        "FROM chunk_vectors v "
        "JOIN document_chunks dc ON dc.id = v.chunk_id "
        "JOIN documents d ON d.id = dc.document_id "
        "WHERE v.model = ? AND d.status != 'failed'"
    )
    if scope == "wiki":
        sql += " AND d.source_kind = 'wiki'"
    elif scope == "sources":
        sql += " AND d.source_kind = 'source'"
    sql += " ORDER BY distance, dc.id LIMIT ?"
    with get_connection(db_path) as conn:
        load_extension(conn)
        return [dict(row) for row in conn.execute(sql, (pack(vector), model, limit))]
