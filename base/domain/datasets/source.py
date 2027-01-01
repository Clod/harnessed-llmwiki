"""LocalMarkdownSource — parse-on-read DatasetSource backed by datasets/*.md.

PURPOSE FOR BEGINNERS:
This is the only DatasetSource implementation today. It re-parses the
workspace's `datasets/` directory on every query() call (no caching, no
SQLite) — files are small and infrequently read, so the simplicity is worth
the repeat parsing. A future `RemoteServiceSource` would implement the same
Protocol against a remote API instead.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from pathlib import Path

from domain.datasets.frontmatter import normalize_dataset_keys, parse_frontmatter, split_frontmatter
from domain.datasets.models import DatasetRow
from domain.datasets.parser import parse_dataset_markdown
from domain.messages import M_, Message
from domain.wiki_settings import load_wiki_language

logger = logging.getLogger("wiki.domain.datasets.source")


class LocalMarkdownSource:
    """Reads normalized dataset rows from `datasets_dir/<categoria>.md` files.

    Implements the `DatasetSource` Protocol (domain.datasets.models). Current
    only — no date parameter, no history; each query reflects the latest
    on-disk content (replace-latest semantics).
    """

    def __init__(self, datasets_dir: Path, language: str | None = None) -> None:
        self._datasets_dir = Path(datasets_dir)
        # The wiki language picks the name column of `claves_idioma`; by default it is
        # the language of the wiki that holds `datasets/`.
        self._language = language or load_wiki_language(self._datasets_dir.parent)

    def categories(self) -> list[str]:
        """Return filename slugs of files that parse as valid datasets."""
        if not self._datasets_dir.is_dir():
            return []
        return [path.stem for path in self._files() if self._rows_for_file(path)]

    def problems(self) -> dict[str, list[Message]]:
        """What is wrong with each file of `datasets/`, by filename slug; a file with
        nothing wrong is absent. A file that is listed here and not in `categories()`
        is not read at all; one listed in both is read in part."""
        found = {}
        for path in self._files():
            reasons: list[Message] = []
            if not self._rows_for_file(path, reasons) and not reasons:
                reasons.append(M_("the table has no row with a number"))
            if reasons:
                found[path.stem] = reasons
        return found

    def _files(self) -> list[Path]:
        if not self._datasets_dir.is_dir():
            return []
        # A name that starts with a dot is not a dataset: macOS writes `._name.md`
        # (AppleDouble metadata, binary) next to each file copied to some disks.
        return sorted(p for p in self._datasets_dir.glob("*.md") if not p.name.startswith("."))

    def query(
        self,
        categoria: str,
        *,
        clave: str | None = None,
        metrica: str | None = None,
        dims: dict[str, str] | None = None,
    ) -> list[DatasetRow]:
        """Return rows for `categoria`, optionally filtered. Unknown -> [].

        `categoria` may be LLM-supplied (via the query_dataset tool), so it is
        confined to the datasets directory: a value with path separators or `..`
        that would escape `datasets/` is rejected and returns [] — the same
        traversal guard read_wiki_page uses.
        """
        path = self._path_for(categoria)
        if path is None:
            return []
        rows = self._rows_for_file(path)
        if clave is not None:
            rows = [r for r in rows if clave in r.all_names()]
        if metrica is not None:
            rows = [r for r in rows if r.metrica == metrica]
        if dims is not None:
            rows = [r for r in rows if r.dims == dims]
        return rows

    def attributes(self, categoria: str) -> Mapping[str, object]:
        """Return the category file's raw front-matter mapping. Unknown -> {}.

        A domain overlay (e.g. finance) reads its own keys from this mapping;
        this source stays domain-neutral and just surfaces the front-matter
        the same `datasets/<categoria>.md` file already carries for its rows.
        Same path-traversal guard as `query`.
        """
        path = self._path_for(categoria)
        if path is None or not path.is_file():
            return {}
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            logger.warning("Could not read dataset file %s: %s", path, exc)
            return {}
        block, _body = split_frontmatter(text)
        if block is None:
            return {}
        try:
            return normalize_dataset_keys(parse_frontmatter(block))
        except ValueError as exc:
            logger.warning("Dataset file %s: unparseable front-matter: %s", path, exc)
            return {}

    def key_aliases(self) -> dict[str, list[str]]:
        """The other names of each row, by the name the wiki shows (`clave`).

        Only the files that declare `claves_idioma` contribute. The chat merges
        this map into the data aliases, so a question with any name of a row
        names the row.
        """
        aliases: dict[str, list[str]] = {}
        for categoria in self.categories():
            for row in self.query(categoria):
                others = [name for name in row.names if name != row.clave]
                if others:
                    known = aliases.setdefault(row.clave, [])
                    known.extend(name for name in others if name not in known)
        return aliases

    def _path_for(self, categoria: str) -> Path | None:
        """Resolve `datasets/<categoria>.md`, guarding against path traversal.

        `categoria` may be LLM-supplied (via the query_dataset tool), so a
        value with separators or `..` that would escape `datasets/` is
        rejected (returns None) — the same guard read_wiki_page uses.
        """
        base = self._datasets_dir.resolve()
        path = (base / f"{categoria}.md").resolve()
        if not path.is_relative_to(base):
            logger.warning("rejected out-of-bounds categoria: %r", categoria)
            return None
        return path

    def _rows_for_file(self, path: Path, problems: list[Message] | None = None) -> list[DatasetRow]:
        if not path.is_file():
            return []
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            logger.warning("Could not read dataset file %s: %s", path, exc)
            if problems is not None:
                problems.append(M_("the file cannot be read: %(error)s", error=str(exc)))
            return []
        return parse_dataset_markdown(text, filename_slug=path.stem, language=self._language, problems=problems)


def has_active_datasets(workspace: Path) -> bool:
    """True when `workspace/datasets/` exists and contains >=1 valid dataset file.

    This is the activation trigger (§4): presence of a datasets/ directory
    alone is not enough — at least one file must actually parse as a valid
    dataset, otherwise the capability stays dormant.
    """
    datasets_dir = Path(workspace) / "datasets"
    if not datasets_dir.is_dir():
        return False
    return bool(LocalMarkdownSource(datasets_dir).categories())


def datasets_fingerprint(datasets_dir: Path) -> tuple:
    """The name, size and modification time of each file of `datasets_dir`: it changes
    when a dataset file is added, removed or edited. One directory listing, no file read.
    The web rebuilds the agents of a wiki when it changes (`web/state.py`), and
    `extensions.advisory_base` recomputes the advisory lists."""
    folder = Path(datasets_dir)
    if not folder.is_dir():
        return ()
    return tuple(sorted((p.name, p.stat().st_size, p.stat().st_mtime_ns)
                        for p in folder.iterdir() if p.is_file()))
