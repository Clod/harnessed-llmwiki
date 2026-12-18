"""FTS5 full-text search over wiki and source document chunks."""

import logging
import re
import sqlite3
from dataclasses import dataclass, field

from domain.text.stemming import stem_fts_query, stem_text
from domain.tools.db import get_connection
from domain.wiki_settings import language_for_db

logger = logging.getLogger(__name__)


def search_chunks(
    db_path: str,
    query: str,
    limit: int = 10,
    scope: str = "all",
    language: str | None = None,
) -> list[dict]:
    """FTS5 full-text search over document chunks.

    The index holds stemmed text, so the query is stemmed here, in the wiki's
    language, before MATCH: no caller can forget to. `language` defaults to the
    language of the wiki that owns `db_path`.

    scope: "all" | "wiki" | "sources"
    Returns list of dicts with keys: content, page, filename, title, path,
    file_type, header_breadcrumb, chunk_index, score.
    Returns [] for empty queries or no matches.
    """
    if not query or not query.strip():
        return []

    sql = (
        "SELECT dc.content, dc.page, dc.header_breadcrumb, dc.chunk_index, "
        "d.filename, d.title, d.path, d.file_type, "
        "rank AS score "
        "FROM document_chunks dc "
        "JOIN chunks_fts fts ON dc.rowid = fts.rowid "
        "JOIN documents d ON dc.document_id = d.id "
        "WHERE chunks_fts MATCH ? AND d.status != 'failed'"
    )
    params: list = [stem_fts_query(query, language or language_for_db(db_path))]

    if scope == "wiki":
        sql += " AND d.source_kind = 'wiki'"
    elif scope == "sources":
        sql += " AND d.source_kind = 'source'"

    sql += " ORDER BY rank LIMIT ?"
    params.append(limit)

    with get_connection(db_path) as conn:
        try:
            rows = conn.execute(sql, params).fetchall()
        except sqlite3.Error:
            logger.warning("FTS5 search failed for query %r", query, exc_info=True)
            return []

    return [dict(row) for row in rows]


def any_word_query(text: str, db_path: str) -> str:
    """`text` as an FTS5 expression that matches ANY of its words: stop words of the
    wiki's language and 1–2 character words dropped, the rest quoted and joined with
    OR (the query of the pre-retrieval search, `_fts_query`). Empty when nothing
    meaningful remains. The search tools of the model use it when no fragment has
    every word of the query."""
    from domain.chat.preretrieval import _fts_query

    return _fts_query(text, language_for_db(db_path))


# ── Page search of the reading screen ─────────────────────────────────────────

# A phrase between double quotes; an unmatched quote is read as plain text.
_PHRASE_RE = re.compile(r'"([^"]*)"')
_WORD_RE = re.compile(r"\w+", flags=re.UNICODE)
# The front matter that opens the first fragment of a page.
_FRONTMATTER_RE = re.compile(r"\A---\n.*?\n---\n", flags=re.S)
_LINK_RE = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")
_HEADING_RE = re.compile(r"^#{1,6}\s.*$", flags=re.M)

# Fragments asked of the index: the literal filter of a phrase drops some after
# the query, so the query asks for more than the pages shown.
_CANDIDATES = 200
_SNIPPET_CHARS = 160
_SNIPPET_LEAD = 60


@dataclass(frozen=True)
class PageHit:
    """One page of the result: its id (`concepts/plazo-fijo`), title, section and
    the fragment of its text, as spans `(text, highlighted)`."""

    page: str
    title: str
    section: str
    snippet: list[tuple[str, bool]]


@dataclass(frozen=True)
class PageSearch:
    """The pages that match, most relevant first. `widened` is True when no page
    had every word and the pages match some of the words."""

    hits: list[PageHit] = field(default_factory=list)
    widened: bool = False


def split_query(text: str) -> tuple[list[str], list[str]]:
    """`(phrases, words)` of `text`: the phrases between double quotes, with their
    spaces collapsed, and the words outside them. A quote without its pair is
    dropped and its words count as loose words."""
    phrases = [" ".join(p.split()) for p in _PHRASE_RE.findall(text or "")]
    phrases = [p for p in phrases if _WORD_RE.search(p)]
    rest = _PHRASE_RE.sub(" ", text or "").replace('"', " ")
    return phrases, _WORD_RE.findall(rest)


def _display_text(content: str) -> str:
    """The text of a fragment as the reader sees it: no front matter and no heading
    lines (the entry shows the section apart), links reduced to their text, no
    Markdown marks, spaces and line breaks collapsed."""
    text = _FRONTMATTER_RE.sub("", content)
    text = _HEADING_RE.sub("", text)
    text = _LINK_RE.sub(r"\1", text)
    text = re.sub(r"[*`\[\]]", "", text)
    text = re.sub(r"[_#>|]", " ", text)
    return " ".join(text.split())


def _phrase_spans(display: str, phrases: list[str]) -> list[tuple[int, int]]:
    lower = display.lower()
    spans = []
    for phrase in phrases:
        needle, start = phrase.lower(), 0
        while (pos := lower.find(needle, start)) >= 0:
            spans.append((pos, pos + len(needle)))
            start = pos + len(needle)
    return spans


def _word_spans(display: str, stems: set[str], language: str) -> list[tuple[int, int]]:
    return [(m.start(), m.end()) for m in _WORD_RE.finditer(display)
            if stem_text(m.group(0), language) in stems]


def _snippet(display: str, spans: list[tuple[int, int]]) -> list[tuple[str, bool]]:
    """About `_SNIPPET_CHARS` characters of `display` around the first span, cut at
    word boundaries, with every span inside marked as highlighted."""
    spans = sorted(spans)
    first = spans[0][0] if spans else 0
    start = max(0, first - _SNIPPET_LEAD)
    end = min(len(display), start + _SNIPPET_CHARS)
    if start > 0 and (cut := display.find(" ", start, first)) >= 0:
        start = cut + 1
    if end < len(display) and (cut := display.rfind(" ", start, end)) > first:
        end = cut
    parts: list[tuple[str, bool]] = [("…", False)] if start > 0 else []
    pos = start
    for s, e in spans:
        if e <= pos or s >= end:
            continue
        s, e = max(s, pos), min(e, end)
        if s > pos:
            parts.append((display[pos:s], False))
        parts.append((display[s:e], True))
        pos = e
    if pos < end:
        parts.append((display[pos:end], False))
    if end < len(display):
        parts.append(("…", False))
    return parts


def search_pages(db_path: str, text: str, language: str, limit: int = 30) -> PageSearch:
    """The wiki pages whose text matches `text`, one entry per page.

    Loose words match in any form: the index compares stems without accents or
    case, and every word must be present. A phrase between double quotes must
    appear literally in the text (accents count, case does not). When no page has
    every loose word and `text` has no phrase, the search takes any of the words
    and `widened` is True.
    """
    phrases, words = split_query(text)
    if not phrases and not words:
        return PageSearch()
    expr = " ".join([f'"{" ".join(_WORD_RE.findall(p))}"' for p in phrases]
                    + [f'"{w}"' for w in words])
    rows = search_chunks(db_path, expr, limit=_CANDIDATES, scope="wiki", language=language)
    widened = False
    if not rows and not phrases:
        wide = any_word_query(text, db_path)
        if wide:
            rows = search_chunks(db_path, wide, limit=_CANDIDATES, scope="wiki", language=language)
            widened = bool(rows)

    stems = {stem_text(w, language) for w in words}
    hits: list[PageHit] = []
    seen: set[str] = set()
    for row in rows:
        page = (row.get("path", "") + row.get("filename", "")).removeprefix("/").removeprefix("wiki/")
        page = page.removesuffix(".md")
        if page in seen:
            continue
        display = _display_text(row.get("content") or "")
        literal = _phrase_spans(display, phrases)
        if phrases and not all(p.lower() in display.lower() for p in phrases):
            continue
        seen.add(page)
        crumb = row.get("header_breadcrumb") or ""
        section = crumb.split(" > ", 1)[1] if " > " in crumb else ""
        hits.append(PageHit(page=page, title=row.get("title") or page, section=section,
                            snippet=_snippet(display, literal + _word_spans(display, stems, language))))
        if len(hits) >= limit:
            break
    return PageSearch(hits=hits, widened=widened)
