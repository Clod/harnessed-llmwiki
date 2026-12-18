"""How a chat turn searches: by keywords, by vectors, or both; and what it found.

The four searches of the chat (the two of the pre-retrieval mode, the two tools of the agent)
run their keyword search as before and pass its rows to `combine`, which returns the rows the
model receives:

- `lexical`: the rows of the keyword search, unchanged.
- `vector`:  the nearest fragments by vector. The rows of the keyword search only say which of
             them hold the words of the search.
- `hybrid`:  one row of the vector search, one of the keyword search, and so on, without
             repeats: the first row of each list always enters. Reciprocal rank fusion
             (Cormack, Clarke and Büttcher, SIGIR 2009) orders the rows by the sum of
             1 / (60 + position) over the two lists instead. `scripts/evaluate_search.py`
             compares the two methods on 44 questions of the example wikis. The model receives
             4 fragments of the source documents. One of them answers in 19 of 22 questions
             with the alternation, and in 17 with the fusion. Of the 6 fragments of the wiki
             pages, one answers in 22 of 22 questions with both methods. 44 questions do not
             show that one method is better in general.

The mode of the turn is a `Session`, in a context variable: the tools of the agent receive only
the path of the index. The session also records each search, for the list of fragments below the
answer. Without a session, the search is by keywords and nothing is recorded: lint, repair, the
suggestions of a refusal and the search box of the reading screen do not come through here.
"""

from __future__ import annotations

import contextlib
import logging
import re
from collections.abc import Iterable, Iterator, Sequence
from contextvars import ContextVar
from dataclasses import dataclass, field

from domain.vectors import store
from domain.vectors.embedder import Embedder
from domain.wiki_settings import HYBRID, LEXICAL, SEARCH_MODES, VECTOR, search_mode

__all__ = ["BOTH", "HYBRID", "LEXICAL", "NAMED", "SEARCH_MODES", "VECTOR", "Report", "Retrieved",
           "Search", "Session", "alternate", "attributes", "by_vector", "combine", "current",
           "current_mode", "record", "dropped_to_keywords", "record_data_rows", "search_mode", "using"]

logger = logging.getLogger(__name__)

# The origin of a fragment, besides LEXICAL and VECTOR.
BOTH = "both"
NAMED = "named"      # a whole page that enters because the question names it


@dataclass(frozen=True)
class Retrieved:
    """One fragment that a search gave the model: its page (`/wiki/concepts/x.md`) or source
    file, its number within the document (None for a whole page), the search that found it, and
    its cosine distance to the question when the vector search found it."""

    page: str
    chunk_index: int | None
    origin: str
    distance: float | None = None


@dataclass(frozen=True)
class Search:
    """One search of the turn: the fragments it gave the model, and how many its keyword search
    found."""

    fragments: tuple[Retrieved, ...]
    lexical_hits: int


@dataclass(frozen=True)
class Report:
    """What the searches of a turn gave the model, each fragment once. `only_by_meaning` is
    True when no keyword search found a fragment: the vector search gave the nearest ones, and
    they may not answer. It is False when the code gave the model the data rows of a key that the
    question names: the answer comes from those rows. `failed` is True when the vector search failed and the turn went on
    by keywords. `no_vectors` is True when a search went on by keywords because the fragments it
    looks in have no vectors yet."""

    mode: str = LEXICAL
    fragments: tuple[Retrieved, ...] = ()
    only_by_meaning: bool = False
    failed: bool = False
    no_vectors: bool = False


@dataclass
class Session:
    """The search of one chat turn: its mode, its embedding model, and its searches."""

    mode: str = LEXICAL
    embedder: Embedder | None = None
    searches: list[Search] = field(default_factory=list)
    failed: bool = False
    no_vectors: bool = False
    vector_query: str = ""       # the text of the last vector search
    fallback: str = ""           # why the last search went on by keywords: "failed" or "no vectors"
    data_rows: bool = False      # the code gave the model the rows of a key the question names

    def __post_init__(self) -> None:
        self.mode = search_mode(self.mode)
        if self.embedder is None:
            self.mode = LEXICAL

    def report(self, pages: Iterable[str] | None = None) -> Report:
        """The report of the turn. With `pages`, only the searches that gave one of those
        pages count: the pre-retrieval mode searches the pages first, and the model receives
        either the pages or the source fragments. A page is compared by its file name."""
        searches = self.searches
        if pages is not None:
            names = {page.rsplit("/", 1)[-1] for page in pages}
            searches = [s for s in searches
                        if any(f.page.rsplit("/", 1)[-1] in names for f in s.fragments)]
        fragments = {(f.page, f.chunk_index): f for s in reversed(searches) for f in reversed(s.fragments)}
        shown = tuple(reversed(fragments.values()))
        return Report(
            self.mode, shown,
            only_by_meaning=(not self.data_rows and any(f.origin == VECTOR for f in shown)
                             and not any(s.lexical_hits for s in searches)),
            failed=self.failed, no_vectors=self.no_vectors)


_session: ContextVar[Session | None] = ContextVar("_retrieval_session", default=None)


def current() -> Session | None:
    """The session of the turn in progress, or None."""
    return _session.get()


@contextlib.contextmanager
def using(mode: str, embedder: Embedder | None) -> Iterator[Session]:
    """Open the session of a turn. Without an embedding model the mode is `lexical`."""
    session = Session(mode, embedder)
    token = _session.set(session)
    try:
        yield session
    finally:
        try:
            _session.reset(token)
        except ValueError:   # reset in another context (an async generator): drop the session instead
            _session.set(None)


def current_mode() -> str:
    """The search mode of the turn in progress; `lexical` without a session."""
    session = current()
    return session.mode if session else LEXICAL


def by_vector() -> bool:
    """Whether the turn in progress searches by vectors, alone or with the keyword search."""
    return current_mode() != LEXICAL


def dropped_to_keywords() -> bool:
    """Whether the last search of the turn went on by keywords: the vector search failed, or no
    fragment of its scope has a vector."""
    session = current()
    return session is not None and bool(session.fallback)


def _key(row: dict) -> tuple:
    return row.get("path"), row.get("filename"), row.get("chunk_index")


def _plain(text: str) -> str:
    """A search of the model without the syntax of FTS5: no quotes, no operators."""
    return " ".join(re.sub(r"\b(?:AND|OR|NOT|NEAR)\b|[\"()*]", " ", text).split())


def alternate(first: Sequence[dict], second: Sequence[dict]) -> list[dict]:
    """One row of `first`, one of `second`, and so on, each fragment once."""
    merged: dict[tuple, dict] = {}
    for position in range(max(len(first), len(second))):
        for rows in (first, second):
            if position < len(rows):
                merged.setdefault(_key(rows[position]), rows[position])
    return list(merged.values())


def combine(db_path: str, text: str, lexical: list[dict], *, scope: str, limit: int) -> list[dict]:
    """The rows the model receives for a search of `text`, at most `limit`, best first.

    `lexical` holds the rows of the keyword search, already run. A row that the vector search
    found has its `distance`. When the vector search fails, or no fragment of the scope has a
    vector, the turn goes on with `lexical`.
    """
    session = current()
    if session is None or session.mode == LEXICAL or session.embedder is None:
        return lexical
    session.vector_query, session.fallback = _plain(text) or text, ""
    try:
        near = store.nearest(db_path, session.embedder.query(session.vector_query),
                             session.embedder.name, scope=scope, limit=limit)
    except Exception:  # noqa: BLE001 — the turn goes on with the keyword search
        logger.warning("vector search failed for %r; searching by keywords", text, exc_info=True)
        session.failed, session.fallback = True, "failed"
        return lexical
    if not near:
        done, total = store.counts(db_path, session.embedder.name)
        if done < total:             # otherwise the scope has no fragments, and nothing is missing
            session.no_vectors, session.fallback = True, "no vectors"
        return lexical
    if session.mode == VECTOR:
        return near
    distances = {_key(row): row["distance"] for row in near}
    by_words = [{**row, "distance": distances[_key(row)]} if _key(row) in distances else row
                for row in lexical]
    return alternate(near, by_words)[:limit]


def record(rows: Sequence[dict], lexical: Sequence[dict], named: Sequence[str] = ()) -> dict:
    """Record in the session the fragments the model receives: the pages the question names
    (`named`, their labels), then `rows`. `lexical` holds the rows of the keyword search.
    Return the attributes of the search for its trace node (`attributes`)."""
    session = current()
    if session is None:
        return {}
    words = {_key(row) for row in lexical}
    found = [Retrieved(label, None, NAMED) for label in named]
    for row in rows:
        distance = row.get("distance")
        by_words = _key(row) in words
        origin = BOTH if by_words and distance is not None else LEXICAL if by_words else VECTOR
        found.append(Retrieved(f"{row.get('path') or ''}{row.get('filename') or ''}",
                               row.get("chunk_index"), origin, distance))
    session.searches.append(Search(tuple(found), len(words)))
    return attributes()


def record_data_rows() -> None:
    """Record in the session that the model receives the data rows of a key that the question
    names (node Q_KEY_ROWS)."""
    session = current()
    if session is not None:
        session.data_rows = True


def attributes() -> dict:
    """What the trace node of the last search adds: its mode, the text of the vector search, how
    many fragments the keyword search found, each fragment the model receives with the search that
    found it and its distance, the distances of the ones the vector search found, and `fallback`, the reason when
    the search went on by keywords. Empty for a search by keywords, whose node does not change."""
    session = current()
    if session is None or session.mode == LEXICAL or not session.searches:
        return {}
    search = session.searches[-1]
    return {"search": session.mode, "vector_query": session.vector_query,
            "lexical_hits": search.lexical_hits,
            "found_by": [f"{f.page}#{'page' if f.chunk_index is None else f.chunk_index}: {f.origin}"
                         + ("" if f.distance is None else f", {f.distance:.3f}")
                         for f in search.fragments],
            **({"fallback": session.fallback} if session.fallback else {}),
            "distances": [round(f.distance, 3) for f in search.fragments if f.distance is not None]}
