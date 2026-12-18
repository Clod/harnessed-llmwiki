#!/usr/bin/env python3
"""Measure the four searches of the chat: how often the fragment that answers reaches the model.

    uv run --group vector python scripts/evaluate_search.py [--positions]

For each question of `scripts/evaluate_search_questions.toml`, the script runs the keyword
search and the vector search of the application, and joins their two lists in two ways: the
alternation of the hybrid mode (`retrieval.alternate`) and reciprocal rank fusion with k = 60
(Cormack, Clarke and Büttcher, SIGIR 2009). It prints, for 2, 4, 6, 8, 10 and 15 fragments,
how many questions have a fragment that answers among the first ones of each list. The chat
sends 4 fragments of the source documents and 6 of the wiki pages, unless the wiki sets other
numbers.

The script copies the example wikis to a temporary directory and computes their vectors there,
with the embedding model of the application: `examples/` is never written. It asks no chat model,
and the embedding model runs on this computer.

It does not measure the answer of the chat model. It does not run the checks that come before
the search in the pre-retrieval mode (the vocabulary of the wiki, the pages the question names).

Exit code 0 = measured, 2 = could not measure: the vector search is not installed or failed, or
no fragment of a wiki answers one of the questions.
"""

from __future__ import annotations

import argparse
import re
import sys
import tempfile
import tomllib
from collections.abc import Callable, Sequence
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_PROJECT_ROOT / "base"))

from domain.tools import retrieval  # noqa: E402
from domain.tools.search import any_word_query, search_chunks  # noqa: E402
from domain.vectors import store  # noqa: E402

QUESTIONS = Path(__file__).resolve().parent / "evaluate_search_questions.toml"
EXAMPLES = _PROJECT_ROOT / "examples"

# How many fragments of each list count: the columns of the table.
CUTOFFS = (2, 4, 6, 8, 10, 15)
# How many fragments each search returns before the two lists are joined. The first n fragments
# of the alternation are the same for any number from n up; the fusion depends on it.
CANDIDATES = 20
# The constant of reciprocal rank fusion, the value of Cormack, Clarke and Büttcher.
RRF_K = 60

SCOPES = {"sources": "Source documents", "wiki": "Wiki pages"}
METHODS = ("keywords", "vector", "alternation", "rrf")
HEADERS = {"keywords": "Keywords", "vector": "Vector", "alternation": "Hybrid: alternation",
           "rrf": f"Hybrid: RRF, k = {RRF_K}"}


class CannotMeasureError(RuntimeError):
    """The measurement would not be valid."""


def load_questions(path: Path = QUESTIONS) -> list[dict]:
    """The questions of the TOML file, in its order."""
    return tomllib.loads(path.read_text(encoding="utf-8"))["question"]


def page_id(row: dict) -> str:
    """The page id of a fragment of a wiki page: `/wiki/concepts/` + `aforo.md` is
    `concepts/aforo`."""
    return f"{row.get('path') or ''}{row.get('filename') or ''}".removeprefix("/wiki/").removesuffix(".md")


def answers(question: dict, row: dict) -> bool:
    """Whether the fragment `row` answers `question` (the format of the TOML file)."""
    if question["scope"] == "wiki":
        return page_id(row) in question["pages"]
    return bool(re.search(question["source"], row.get("filename") or "", re.I)
                and re.search(question["text"], row.get("content") or "", re.I | re.S))


def position(question: dict, rows: Sequence[dict]) -> int | None:
    """The position, from 1, of the first fragment of `rows` that answers; None when none does."""
    return next((n for n, row in enumerate(rows, 1) if answers(question, row)), None)


def reciprocal_rank_fusion(*lists: Sequence[dict], k: int = RRF_K) -> list[dict]:
    """The fragments of `lists`, ordered by the sum of 1 / (k + position) over the lists where
    each fragment appears, the position counted from 1. A tie keeps the order in which the
    fragments first appear, reading the lists one after the other."""
    scores: dict[tuple, float] = {}
    rows: dict[tuple, dict] = {}
    for ranking in lists:
        for rank, row in enumerate(ranking, 1):
            key = (row.get("path"), row.get("filename"), row.get("chunk_index"))
            scores[key] = scores.get(key, 0.0) + 1 / (k + rank)
            rows.setdefault(key, row)
    return [rows[key] for key in sorted(scores, key=lambda key: -scores[key])]


def _combined(wiki, question: dict, keywords: list[dict], mode: str, embedder) -> list[dict]:
    """The rows that `retrieval.combine` gives in the search mode `mode`: the vector search
    alone (`vector`), or its rows alternated with `keywords` (`hybrid`)."""
    with retrieval.using(mode, embedder) as session:
        rows = retrieval.combine(wiki.db_path, question["question"], keywords,
                                 scope=question["scope"], limit=CANDIDATES)
    if session.fallback:
        raise CannotMeasureError(f"{wiki.path.name}: the vector search went on by keywords "
                                 f"({session.fallback})")
    return rows


def rankings(wiki, question: dict, embedder) -> dict[str, list[dict]]:
    """The four lists of fragments for `question`, best first, as the chat searches: the keyword
    search builds its query as the pre-retrieval mode does (`any_word_query`)."""
    keywords = search_chunks(wiki.db_path, any_word_query(question["question"], wiki.db_path),
                             limit=CANDIDATES, scope=question["scope"], language=wiki.language)
    vector = _combined(wiki, question, keywords, retrieval.VECTOR, embedder)
    return {"keywords": keywords, "vector": vector,
            "alternation": _combined(wiki, question, keywords, retrieval.HYBRID, embedder),
            "rrf": reciprocal_rank_fusion(keywords, vector)}


def every_fragment(wiki, question: dict, embedder) -> list[dict]:
    """Every fragment of the scope of `question`: the vector search with no limit below their
    number."""
    _done, total = store.counts(wiki.db_path, embedder.name)
    return store.nearest(wiki.db_path, embedder.query(question["question"]), embedder.name,
                         scope=question["scope"], limit=total)


def open_copies(questions: list[dict], folder: Path, embedder,
                report: Callable[[str], None] = print) -> dict:
    """Each wiki of `questions`, copied into `folder` and with its vectors computed."""
    from services import vectors
    from services.wiki import copy_example, open_wiki

    wikis = {}
    for name in dict.fromkeys(q["wiki"] for q in questions):
        wikis[name] = open_wiki(copy_example(EXAMPLES / name, folder))
        vectors.compute(wikis[name], embedder)
        _done, total = vectors.counts(wikis[name], embedder)
        report(f"- `{name}`: {total} fragments.")
    return wikis


def measure(questions: list[dict], wikis: dict, embedder) -> list[dict]:
    """Per question, the position of the first fragment that answers in each list."""
    measured = []
    for question in questions:
        wiki = wikis[question["wiki"]]
        if position(question, every_fragment(wiki, question, embedder)) is None:
            raise CannotMeasureError(f"{question['wiki']}: no fragment answers «{question['question']}»;"
                                     f" correct {QUESTIONS.name}")
        lists = rankings(wiki, question, embedder)
        measured.append({**question, **{m: position(question, lists[m]) for m in METHODS}})
    return measured


def table(measured: list[dict], scope: str) -> str:
    """How many questions of `scope` have a fragment that answers among the first n of each list."""
    own = [row for row in measured if row["scope"] == scope]
    lines = [f"{SCOPES[scope]}: {len(own)} questions.", "",
             "| Fragments | " + " | ".join(HEADERS[m] for m in METHODS) + " |",
             "| ---: |" + " ---: |" * len(METHODS)]
    for n in CUTOFFS:
        lines.append(f"| {n} | " + " | ".join(str(sum(1 for row in own if row[m] and row[m] <= n))
                                             for m in METHODS) + " |")
    return "\n".join(lines)


def positions(measured: list[dict]) -> str:
    """The position of the first fragment that answers, per question and list."""
    lines = ["| Wiki | Scope | Question | " + " | ".join(HEADERS[m] for m in METHODS) + " |",
             "| --- | --- | --- |" + " ---: |" * len(METHODS)]
    lines += [f"| {row['wiki']} | {row['scope']} | {row['question']} | "
              + " | ".join(str(row[m] or "—") for m in METHODS) + " |" for row in measured]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--positions", action="store_true",
                        help="also print the position of the first fragment that answers, per question")
    args = parser.parse_args(argv)

    from domain.vectors.embedder import LocalEmbedder, is_installed, model_is_cached

    if not (is_installed() and model_is_cached() and store.extension_loads()):
        print("✗ the vector search is not installed: run `uv sync --group vector` and download the "
              "embedding model from the Maintain screen")
        return 2
    from transformers.utils import logging as transformers_logging

    # The bar and the report of the model loading would print before the table.
    transformers_logging.set_verbosity_error()
    transformers_logging.disable_progress_bar()
    questions = load_questions()
    embedder = LocalEmbedder()
    try:
        with tempfile.TemporaryDirectory(prefix="evaluate-search-") as folder:
            wikis = open_copies(questions, Path(folder), embedder)
            measured = measure(questions, wikis, embedder)
    except CannotMeasureError as exc:
        print(f"✗ {exc}")
        return 2
    print()
    print("\n\n".join(table(measured, scope) for scope in SCOPES))
    if args.positions:
        print()
        print(positions(measured))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
