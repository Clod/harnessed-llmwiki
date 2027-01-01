"""Dataset markdown parser: file -> normalized DatasetRow list.

Implements the file contract in docs/contracts/datasets-format.md
exactly — §2 (signatures), §3 (front-matter contracts), §5 (Validation &
Error Matrix). Reject-file vs skip-row vs warn-and-continue are all logged
via the project's `wiki` logger (never silently swallowed) per
logging-guidelines.md. A caller that passes `problems` also receives each reason
as a translatable message, which the Data screen shows.
"""

from __future__ import annotations

import logging
from datetime import date, datetime

from domain.datasets.frontmatter import normalize_dataset_keys, parse_frontmatter, split_frontmatter
from domain.datasets.models import DatasetRow
from domain.messages import M_, Message

logger = logging.getLogger("wiki.domain.datasets.parser")

_REQUIRED_KEYS = ("categoria", "formato", "as_of", "fuente")
_MATRIZ_KEYS = ("clave", "columnas_dim", "metrica", "unidad")
_LARGO_REQUIRED_KEYS = ("clave", "metricas")


def parse_dataset_markdown(
    text: str, *, filename_slug: str, language: str | None = None, problems: list[Message] | None = None,
) -> list[DatasetRow]:
    """Parse one dataset markdown file's text into normalized rows.

    Args:
        text: Full file content (front-matter + one markdown table).
        filename_slug: The filename's slug (without extension) — authoritative
            for `categoria` (the join key to a concept page) per §5.
        language: The language of the wiki. When `claves_idioma` declares a name
            column for it, `clave` is the row's name in that column, or the name
            of the `clave` column when that cell is empty.
        problems: When given, receives the reason why the file is not read and
            one message per value or row that is left out or replaced.

    Returns:
        A list of DatasetRow. Returns [] when the file is not a dataset
        (missing `type: dataset`) or is rejected for a validation error
        (logged at ERROR). Individual bad cells/rows are skipped with a
        WARNING, never aborting the rest of the file.
    """
    report = _Report(filename_slug, problems)
    not_a_dataset = M_("there is no front matter with “type: dataset”")
    frontmatter_block, body = split_frontmatter(text)
    if frontmatter_block is None:
        report.note(not_a_dataset)
        return []

    try:
        meta = normalize_dataset_keys(parse_frontmatter(frontmatter_block))
    except ValueError as exc:
        # `normalize_dataset_keys` raises its own translatable message; a YAML error has none.
        reason = exc.args[0] if isinstance(exc.args[0], Message) else M_(
            "unparseable front matter: %(error)s", error=str(exc))
        report.reject(reason)
        return []

    if meta.get("type") != "dataset":
        report.note(not_a_dataset)
        return []  # not a dataset file — concept pages never match (§5)

    missing = [k for k in _REQUIRED_KEYS if k not in meta]
    if missing:
        report.reject(M_("missing required key(s): %(keys)s", keys=", ".join(missing)))
        return []

    formato = meta["formato"]
    if formato not in ("matriz", "largo"):
        report.reject(M_("unknown formato “%(formato)s” (expected matriz/matrix or largo/long)", formato=str(formato)))
        return []

    categoria = str(meta["categoria"])
    if categoria != filename_slug:
        logger.warning(
            "Dataset file %s: categoria %r != filename slug — filename is authoritative for the join",
            filename_slug,
            categoria,
        )

    as_of = _parse_date(meta["as_of"])
    if as_of is None:
        report.reject(M_("invalid date “%(date)s” (expected YYYY-MM-DD)", date=str(meta["as_of"]).strip()))
        return []
    fuente = str(meta["fuente"])

    header, data_rows = _parse_markdown_table(body)
    if header is None:
        report.reject(M_("no markdown table found"))
        return []

    # A row with fewer cells than the header gets empty ones: its other values are read.
    for row in data_rows:
        if len(row) < len(header):
            report.skip(M_("the row of “%(key)s” has fewer cells than the header", key=row[0]))
            row.extend([""] * (len(header) - len(row)))

    names = _NameColumns.build(meta, header, report, language)
    if names is None:
        return []

    if formato == "matriz":
        rows = _parse_matriz(meta, header, data_rows, report, as_of, fuente, names)
    else:
        rows = _parse_largo(meta, header, data_rows, report, as_of, fuente, names)

    return _dedupe_last_wins(rows, report)


class _Report:
    """Logs what is wrong with one file and, when the caller asked, keeps the reasons."""

    def __init__(self, filename_slug: str, problems: list[Message] | None) -> None:
        self.slug = filename_slug
        self._problems = problems

    def note(self, reason: Message) -> None:
        """A reason that is not logged: a file that is not a dataset is not an error (§5)."""
        if self._problems is not None:
            self._problems.append(reason)

    def reject(self, reason: Message) -> None:
        logger.error("Dataset file %s: %s — file rejected", self.slug, reason)
        self.note(reason)

    def skip(self, reason: Message) -> None:
        logger.warning("Dataset file %s: %s", self.slug, reason)
        self.note(reason)


# ── matriz ─────────────────────────────────────────────────────────────────────


def _parse_matriz(
    meta: dict[str, object],
    header: list[str],
    data_rows: list[list[str]],
    report: _Report,
    as_of: date,
    fuente: str,
    names: _NameColumns,
) -> list[DatasetRow]:
    missing = [k for k in _MATRIZ_KEYS if k not in meta]
    if missing:
        report.reject(M_("matriz missing key(s): %(keys)s", keys=", ".join(missing)))
        return []

    clave_col = str(meta["clave"])
    columnas_dim = str(meta["columnas_dim"])
    metrica = str(meta["metrica"])
    unidad = str(meta["unidad"])

    if clave_col not in header:
        report.reject(M_("clave column “%(column)s” absent from table header", column=clave_col))
        return []

    clave_idx = header.index(clave_col)
    dim_columns = [h for i, h in enumerate(header) if i != clave_idx and h not in names.columns]

    rows: list[DatasetRow] = []
    for raw_row in data_rows:
        clave_value, row_names = names.of(raw_row, raw_row[clave_idx])
        for col_name in dim_columns:
            col_idx = header.index(col_name)
            cell = raw_row[col_idx]
            valor = _parse_numeric_cell(cell, report, clave_value, col_name)
            if valor is None:
                continue
            rows.append(
                DatasetRow(
                    categoria=report.slug,
                    clave=clave_value,
                    metrica=metrica,
                    valor=valor,
                    unidad=unidad,
                    dims={columnas_dim: col_name},
                    as_of=as_of,
                    fuente=fuente,
                    names=row_names,
                )
            )
    return rows


# ── largo ──────────────────────────────────────────────────────────────────────


def _parse_largo(
    meta: dict[str, object],
    header: list[str],
    data_rows: list[list[str]],
    report: _Report,
    as_of: date,
    fuente: str,
    names: _NameColumns,
) -> list[DatasetRow]:
    missing = [k for k in _LARGO_REQUIRED_KEYS if k not in meta]
    if missing:
        report.reject(M_("largo missing key(s): %(keys)s", keys=", ".join(missing)))
        return []

    clave_col = str(meta["clave"])
    metricas = meta["metricas"]
    if not isinstance(metricas, dict) or not metricas:
        report.reject(M_("largo “metricas” must be a non-empty mapping"))
        return []

    dimensiones = meta.get("dimensiones", [])
    if not isinstance(dimensiones, list):
        dimensiones = [dimensiones]

    if clave_col not in header:
        report.reject(M_("clave column “%(column)s” absent from table header", column=clave_col))
        return []
    for metric_col in metricas:
        if metric_col not in header:
            report.reject(M_("declared metric column “%(column)s” absent from table header", column=str(metric_col)))
            return []

    clave_idx = header.index(clave_col)
    has_as_of_col = "as_of" in header
    fuente_col = next((name for name in ("fuente", "source") if name in header), None)

    rows: list[DatasetRow] = []
    for raw_row in data_rows:
        clave_value, row_names = names.of(raw_row, raw_row[clave_idx])

        dims: dict[str, str] = {}
        for dim_col in dimensiones:
            # The header holds strings: a column named by a number or a date in the front matter is absent.
            if isinstance(dim_col, str) and dim_col in header:
                dims[dim_col] = raw_row[header.index(dim_col)]

        row_as_of = as_of
        if has_as_of_col:
            cell = raw_row[header.index("as_of")]
            parsed = _parse_date(cell)
            if parsed is not None:
                row_as_of = parsed
            elif cell.strip():  # an empty cell takes the date of the file
                report.skip(M_("invalid date “%(date)s” in the row of “%(key)s”: the date of the file is used",
                               date=cell, key=clave_value))
        row_fuente = raw_row[header.index(fuente_col)] if fuente_col else fuente

        for metric_col, unidad in metricas.items():
            cell = raw_row[header.index(metric_col)]
            valor = _parse_numeric_cell(cell, report, clave_value, metric_col)
            if valor is None:
                continue
            rows.append(
                DatasetRow(
                    categoria=report.slug,
                    clave=clave_value,
                    metrica=metric_col,
                    valor=valor,
                    unidad=str(unidad),
                    dims=dims,
                    as_of=row_as_of,
                    fuente=str(row_fuente),
                    names=row_names,
                )
            )
    return rows


# ── shared helpers ─────────────────────────────────────────────────────────────


class _NameColumns:
    """The name columns of `claves_idioma` (language code -> column) of one file."""

    def __init__(self, columns: dict[str, int], shown: int | None) -> None:
        self._columns = columns   # column name -> index, for every declared language
        self._shown = shown       # index of the column of the wiki language, if declared

    @property
    def columns(self) -> tuple[str, ...]:
        return tuple(self._columns)

    @classmethod
    def build(
        cls, meta: dict[str, object], header: list[str], report: _Report, language: str | None,
    ) -> _NameColumns | None:
        """The name columns the file declares; None (file rejected, logged) when
        `claves_idioma` is not a mapping or names a column the table lacks."""
        declared = meta.get("claves_idioma")
        if declared is None:
            return cls({}, None)
        if not isinstance(declared, dict) or not all(isinstance(c, str) for c in declared.values()):
            report.reject(M_("claves_idioma must map language codes to column names"))
            return None
        absent = [column for column in declared.values() if column not in header]
        if absent:
            report.reject(M_("claves_idioma column(s) %(columns)s absent from table header",
                             columns=", ".join(absent)))
            return None
        by_language = {str(code).lower(): column for code, column in declared.items()}
        shown = by_language.get((language or "").lower())
        return cls(
            {column: header.index(column) for column in declared.values()},
            header.index(shown) if shown else None,
        )

    def of(self, raw_row: list[str], mandatory: str) -> tuple[str, tuple[str, ...]]:
        """The `clave` of a row and its `names`: the cell of the wiki language when it is
        not empty, else the mandatory name; `names` is () when no column is declared."""
        if not self._columns:
            return mandatory, ()
        shown = raw_row[self._shown].strip() if self._shown is not None else ""
        clave = shown or mandatory
        others = [raw_row[i].strip() for i in self._columns.values()]
        return clave, tuple(dict.fromkeys(n for n in (clave, mandatory, *others) if n))


def _parse_numeric_cell(cell: str, report: _Report, clave_value: str, col_name: str) -> float | None:
    cell = cell.strip()
    try:
        return float(cell)
    except ValueError:
        reason = M_("non-numeric cell “%(value)s” in the row of “%(key)s”, column “%(column)s”",
                    value=cell, key=clave_value, column=col_name)
        if cell:
            report.skip(reason)
        else:  # an empty cell is a value the file does not have: logged, not reported
            logger.warning("Dataset file %s: %s", report.slug, reason)
        return None


def _parse_date(raw: object) -> date | None:
    try:
        return datetime.strptime(str(raw).strip(), "%Y-%m-%d").date()
    except ValueError:
        return None


def _dedupe_last_wins(rows: list[DatasetRow], report: _Report) -> list[DatasetRow]:
    """Duplicate (clave, dims, metrica) within a file -> last wins, log warning (§5)."""
    seen: dict[tuple[str, tuple[tuple[str, str], ...], str], int] = {}
    deduped: list[DatasetRow] = []
    for row in rows:
        key = (row.clave, tuple(sorted(row.dims.items())), row.metrica)
        if key in seen:
            report.skip(M_("two values of “%(column)s” for “%(key)s”: the last one is used",
                           column=" · ".join((row.metrica, *row.dims.values())), key=row.clave))
            deduped[seen[key]] = row
        else:
            seen[key] = len(deduped)
            deduped.append(row)
    return deduped


# ── markdown table parsing ──────────────────────────────────────────────────────


def _parse_markdown_table(body: str) -> tuple[list[str] | None, list[list[str]]]:
    """Parse the single markdown pipe-table in `body`.

    Returns (header_cells, data_rows) or (None, []) if no table is found.
    The separator row (e.g. |---|---|) is detected and skipped.
    """
    table_lines = [line for line in body.splitlines() if line.strip().startswith("|")]
    if len(table_lines) < 2:
        return None, []

    header = _split_table_row(table_lines[0])
    data_rows = [
        _split_table_row(line) for line in table_lines[1:] if not _is_separator_row(line)
    ]
    return header, data_rows


def _split_table_row(line: str) -> list[str]:
    stripped = line.strip().strip("|")
    return [cell.strip() for cell in stripped.split("|")]


def _is_separator_row(line: str) -> bool:
    stripped = line.strip().strip("|")
    cells = [c.strip() for c in stripped.split("|")]
    return all(c and set(c) <= set("-: ") for c in cells)
