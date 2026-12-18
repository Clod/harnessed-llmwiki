"""The vectors of a wiki, as the interfaces compute and count them.

Every operation that writes fragments ends with `update`. A failure there does not undo the
operation: the fragments without a vector are still found by keywords, and the next operation, or
the task of the Maintain screen, computes them.
"""

from __future__ import annotations

import logging
from collections.abc import Callable

from domain import tracing
from domain.messages import M_
from domain.vectors import store
from domain.vectors.embedder import MODEL_NAME, Embedder
from domain.wiki_settings import load_vectors_config

from services.wiki import Wiki

logger = logging.getLogger(__name__)

Progress = Callable[[str], None]


def counts(wiki: Wiki, embedder: Embedder | None = None) -> tuple[int, int]:
    """`(with_vector, total)`: the fragments of the wiki that have a vector, and all of them."""
    return store.counts(wiki.db_path, embedder.name if embedder else MODEL_NAME)


def compute(wiki: Wiki, embedder: Embedder, progress: Progress | None = None) -> int:
    """Compute the missing vectors of the wiki, also when `[vectors] enabled` is off; return
    how many. The trace of the run has one node, W_EMBED."""
    done, total = counts(wiki, embedder)
    if done == total:
        return 0
    with (tracing.root("ingest", wiki.path, kind="vectors"),
          tracing.node("W_EMBED", tracing.WRITING, model=embedder.name) as node):
        computed = store.embed_missing(wiki.db_path, embedder, progress)
        node.set(fragments=computed)
    return computed


def update(wiki: Wiki, get_embedder: Callable[[], Embedder | None], progress: Progress | None = None) -> int:
    """The last step of an operation that wrote fragments: compute the missing vectors when the
    wiki asks for them (`[vectors] enabled`); return how many. `get_embedder` runs only then: it
    probes the installation, and returns None when the vector search is not installed. It never
    raises: a failure is a line of `progress`."""
    report = progress or (lambda _line: None)
    try:
        if not load_vectors_config(wiki.path).enabled:
            return 0
        embedder = get_embedder()
        if embedder is None:
            done, total = counts(wiki)
            if done < total:
                report(M_("⚠️ %(n)s fragment(s) have no vector: the vector search is not installed. "
                          "Install it from Maintain.", n=total - done))
            return 0
        return compute(wiki, embedder, progress)
    except Exception as exc:  # noqa: BLE001 — the operation is done; its result stands
        logger.warning("could not compute the vectors of %s", wiki.path, exc_info=True)
        report(M_("⚠️ The vectors were not computed: %(error)s. Those fragments are found by "
                  "keywords only.", error=exc))
        return 0
