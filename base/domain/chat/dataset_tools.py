"""query_dataset — generic dataset-lookup tool for the chat agent.

PURPOSE FOR BEGINNERS:
This tool lets the agent answer questions about structured, periodically
refreshed tabular data (rates, prices, stats) — the kind of fact that goes
stale daily and must never be paraphrased by an LLM. It reads normalized rows
via DatasetSource (LocalMarkdownSource today) and renders them as a compact
markdown table, always carrying `valor`+`unidad`, `as_of`, and `fuente` so the
agent can cite an exact value and its freshness date.

The engine has no domain vocabulary: `categoria`/`clave`/`metrica` are opaque
strings supplied by the caller (the LLM, guided by the system prompt's
dataset-routing lines — see domain/chat/agent.py).

Dependency contract: ctx.deps is the SQLite DB path (str), matching the other
chat tools in domain/chat/wiki_tools.py. Workspace is derived the same way:
Path(db_path).parent.parent.
"""

from __future__ import annotations

import logging
from pathlib import Path

from pydantic_ai import RunContext

from domain import tracing
from domain.chat.config import load_config
from domain.chat.guardrail import _is_substantive
from domain.chat.scope import _normalize
from domain.datasets.models import DatasetRow
from domain.datasets.source import LocalMarkdownSource

logger = logging.getLogger("wiki.domain.chat.dataset_tools")


def _workspace(db_path: str) -> Path:
    """Workspace root, given the SQLite DB path (workspace/.llmwiki/index.db)."""
    return Path(db_path).parent.parent


def query_dataset(
    ctx: RunContext[str],
    categoria: str,
    clave: str | None = None,
    metrica: str | None = None,
) -> str:
    """Look up current structured dataset values for a category.

    Use this for periodically-refreshed numeric facts (rates, prices, stats)
    rather than recalling them from memory or from concept-page prose — those
    values go stale and must always be quoted verbatim with their date.

    Args:
        ctx: The runtime context containing system dependencies (the database path).
        categoria: Dataset category slug, e.g. "plazo_fijo", "dolar".
        clave: Optional item key to filter by, e.g. "Banco Nación", "MEP".
        metrica: Optional metric name to filter by, e.g. "TNA", "compra".

    Returns:
        A compact markdown table of matching rows (clave, metrica, valor+unidad,
        as_of, fuente), or an honest "no data" message when the category or
        filter combination has no rows. Never invents a value.
    """
    text = _query_dataset(ctx, categoria, clave, metrica)
    tracing.mark("K_READ_DATASET", tracing.READING, categoria=categoria, clave=clave, metrica=metrica,
                 substantive=_is_substantive(text))
    return text


def _query_dataset(
    ctx: RunContext[str],
    categoria: str,
    clave: str | None = None,
    metrica: str | None = None,
) -> str:
    """The body of `query_dataset`; `query_dataset` records node K_READ_DATASET with the returned text."""
    db_path = ctx.deps
    datasets_dir = _workspace(db_path) / "datasets"
    source = LocalMarkdownSource(datasets_dir)

    try:
        if clave:
            clave = resolve_key(source, categoria, clave, _workspace(db_path))
        rows = source.query(categoria, clave=clave, metrica=metrica)
    except Exception as exc:  # noqa: BLE001 — the model reads the failure as the tool result
        logger.warning("query_dataset failed for categoria=%r: %s", categoria, exc)
        return f"Dataset lookup failed for '{categoria}': {exc}"

    if not rows:
        return f"No dataset rows found for categoria='{categoria}'" + (
            f", clave='{clave}'" if clave else ""
        ) + (f", metrica='{metrica}'" if metrica else "") + "." + _existing_values(source, categoria, clave, metrica)

    return format_rows_as_table(categoria, rows, basis_of(source, categoria), ranges=True)


def resolve_key(source, categoria: str, clave: str, workspace: Path) -> str:
    """The `clave` of the row that `clave` names, or `clave` unchanged when no row matches.

    The model may write a key in another case, with or without accents, in the
    other language of the file (`claves_idioma`), or as a data alias of the wiki
    («palta» for «Aguacate»). The names are compared after `_normalize`; an
    alias is mapped to its canonical name, and the names are compared again.
    """
    rows = source.query(categoria)

    def row_named(name: str) -> str | None:
        wanted = _normalize(name)
        return next((r.clave for r in rows if wanted in {_normalize(n) for n in r.all_names()}), None)

    found = row_named(clave)
    if found is not None:
        return found
    wanted = _normalize(clave)
    for canonical, aliases in load_config(workspace).data_aliases.items():
        if wanted in {_normalize(a) for a in aliases} and (found := row_named(canonical)):
            return found
    return clave


def _existing_values(source, categoria: str, clave: str | None, metrica: str | None) -> str:
    """The values the category does have, for a filter that matched no row: a model that
    asked for metrica='7_dias' learns the existing metricas and can ask again, instead of
    answering with no evidence. '' when the category itself has no rows or no filter was
    given."""
    if not (clave or metrica):
        return ""
    try:
        rows = source.query(categoria)
    except Exception:   # noqa: BLE001 — the hint is optional; the "no rows" sentence stands
        return ""
    if not rows:
        return ""
    parts = []
    if metrica:
        parts.append("metrica: " + ", ".join(dict.fromkeys(r.metrica for r in rows)))
    if clave:
        parts.append("clave: " + ", ".join(dict.fromkeys(r.clave for r in rows)))
    return " Existing values of the category — " + "; ".join(parts) + "."


def basis_of(source, categoria: str) -> str | None:
    """The `per` setting of a category file (`per: 100 g`), or None when it declares none.

    The unit of `valor` holds only on that basis: «113 mg» of a food table is 113 mg
    per 100 g. The value is copied as the file writes it; nothing interprets it."""
    per = source.attributes(categoria).get("per")
    return str(per).strip() or None if per is not None else None


def range_lines(rows: list[DatasetRow]) -> list[str]:
    """The lowest and the highest value of each group of `rows`, one line per group:
    «- TNA, plazo=30d: min 30.0 % (Brubank); max 34.5 % (Banco Credicoop)».

    A group holds the rows with the same metric, unit, dims and date. A group with one key
    gets no line: there is nothing to compare. Keys with the same value are all named. The
    words are `min` and `max`, which read the same in every language of a wiki.
    """
    groups: dict[tuple, list[DatasetRow]] = {}
    for row in rows:
        dims = tuple((row.dims or {}).items())
        groups.setdefault((row.metrica, row.unidad, dims, row.as_of), []).append(row)
    several_dates = len({row.as_of for row in rows}) > 1
    lines = []
    for (metrica, unidad, dims, as_of), group in groups.items():
        if len({row.clave for row in group}) < 2:
            continue
        name = ", ".join([metrica, *(f"{k}={v}" for k, v in dims), *([as_of.isoformat()] if several_dates else [])])
        ends = []
        for label, value in (("min", min(r.valor for r in group)), ("max", max(r.valor for r in group))):
            keys = ", ".join(dict.fromkeys(r.clave for r in group if r.valor == value))
            ends.append(f"{label} {value} {unidad} ({keys})")
        lines.append(f"- {name}: " + "; ".join(ends))
    return lines


def format_rows_as_table(categoria: str, rows: list[DatasetRow], per: str | None = None, *,
                         ranges: bool = False) -> str:
    """Render dataset rows as the markdown table `query_dataset` returns.

    Also used by the pre-retrieval flow to inject rows into a Tier-1 context
    (decision 16), so the model sees the same table either way. With `per`, the basis
    the file declares, a line «Values per <per>.» precedes the table: the model reads
    the basis of each value, and the figure check (`verify/figures.py`) authorises the
    number of the basis («100» of «per 100 g»), which is a line outside the table.

    With `ranges`, the lowest and the highest value of each group follow the table
    (`range_lines`). The model compared 40 rates by itself and named 34.0 % as the highest
    one, with a 34.5 % in the table. A caller that passes the rows of some keys only leaves
    it off: the model would take the highest of those rows for the highest of the category.
    """
    lines = [f"**{len(rows)} dataset row(s)** for categoria='{categoria}':\n"]
    if per:
        lines.append(f"Values per {per}.\n")
    lines.append("| clave | metrica | valor | unidad | dims | as_of | fuente |")
    lines.append("|---|---|---|---|---|---|---|")
    for row in rows:
        dims_str = ", ".join(f"{k}={v}" for k, v in row.dims.items()) if row.dims else "-"
        lines.append(
            f"| {row.clave} | {row.metrica} | {row.valor} | {row.unidad} | "
            f"{dims_str} | {row.as_of.isoformat()} | {row.fuente} |"
        )
    if ranges and (found := range_lines(rows)):
        lines += ["", *found]
    return "\n".join(lines)
