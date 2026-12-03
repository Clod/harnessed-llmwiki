"""What the nutrition domain requires from the data tables of a wiki.

A table is one of three kinds:

  - a food table: its front matter declares `per`. It passes when `per` is
    `100 g` and the table has rows;
  - the recommended amounts (`recommended_amounts`): it passes when its rows have
    the metric `amount` and the dimensions `nutrient` and `unit`;
  - any other table: the domain does not use it.

The Tools tab lists each check (`describe`); `activate` uses the tables that pass.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass

from domain.datasets.source import LocalMarkdownSource

PER_KEY, PER_VALUE = "per", "100 g"
RECOMMENDED = "recommended_amounts"
RECOMMENDED_METRIC = "amount"
RECOMMENDED_DIMS = ("nutrient", "unit")

FOOD, RECOMMENDED_KIND, OTHER = "food", "recommended", "other"


@dataclass(frozen=True)
class TableCheck:
    category: str
    kind: str                                  # FOOD, RECOMMENDED_KIND or OTHER
    ok: bool
    metrics: tuple[str, ...]                   # the metrics the domain requires
    attributes: tuple[tuple[str, str], ...]    # (front-matter key, the value the table declares)
    reason: str = ""                           # why the table fails, or why the domain does not use it


def _normalize(text: object) -> str:
    text = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode()
    return " ".join(text.lower().split())


def _declared(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return ", ".join(str(v) for v in value)
    return str(value)


def check_tables(source: LocalMarkdownSource) -> list[TableCheck]:
    """The check of every table of `source`, in the order of `categories()`."""
    checks = []
    for category in source.categories():
        attributes = source.attributes(category)
        if category == RECOMMENDED:
            checks.append(_check_recommended(source, attributes))
        elif PER_KEY in attributes:
            checks.append(_check_food(source, category, attributes))
        else:
            checks.append(TableCheck(category, OTHER, False, (), (),
                                     f"does not declare `{PER_KEY}: {PER_VALUE}`"))
    return checks


def _check_food(source: LocalMarkdownSource, category: str, attributes) -> TableCheck:
    per = _declared(attributes.get(PER_KEY))
    reason = ""
    if _normalize(per) != _normalize(PER_VALUE):
        reason = f"declares `{PER_KEY}: {per}`, not `{PER_KEY}: {PER_VALUE}`"
    elif not source.query(category):
        reason = "has no rows"
    return TableCheck(category, FOOD, not reason, (), ((PER_KEY, per),), reason)


def _check_recommended(source: LocalMarkdownSource, attributes) -> TableCheck:
    rows = source.query(RECOMMENDED)
    dims = attributes.get("dimensiones", [])
    missing = []
    if not any(r.metrica == RECOMMENDED_METRIC for r in rows):
        missing.append(f"the metric `{RECOMMENDED_METRIC}`")
    for dim in RECOMMENDED_DIMS:
        if not rows or any(dim not in r.dims for r in rows):
            missing.append(f"the dimension `{dim}`")
    reason = "lacks " + ", ".join(missing) if missing else ""
    return TableCheck(RECOMMENDED, RECOMMENDED_KIND, not missing, (RECOMMENDED_METRIC,),
                      (("dimensions", _declared(dims)),), reason)


def food_tables(checks: list[TableCheck]) -> list[str]:
    """The food tables that pass."""
    return [c.category for c in checks if c.kind == FOOD and c.ok]


def recommended_ok(checks: list[TableCheck]) -> bool:
    return any(c.kind == RECOMMENDED_KIND and c.ok for c in checks)
