"""Nutrition domain: calculations on food tables with values per 100 g.

Domain interface (`domain/extensions/__init__.py`): `NAME`, `ROLES`, `NODES`,
`activate`, `describe`. The domain is active in a wiki with at least one data
file that declares `per: 100 g` (a food table); `daily_share` also needs
`datasets/recommended_amounts.md`.
"""

from pathlib import Path

from domain.datasets.source import LocalMarkdownSource
from domain.extensions import DomainTools, ToolRoles
from domain.extensions.description import (
    CATEGORY_EXCLUDED,
    NO_CATEGORY,
    DomainDescription,
    calculation,
    describe_tool,
    role_of,
)
from domain.wiki_settings import load_wiki_language

from . import calculations
from .tools import RECOMMENDED, TOOLS, food_tables, load_foods, prompt

NAME = "nutrition"

# Each tool table is appended to the answer verbatim (answer_with_table): the user
# reads the figures that the code computed.
ROLES = ToolRoles(verbatim=frozenset(TOOLS))

# The trace node of each tool (docs/query_nodes.md, the K nodes).
NODES = {
    "meal_totals": "K_MEAL_TOTALS",
    "rank_foods": "K_RANK_FOODS",
    "grams_for_target": "K_GRAMS_FOR_TARGET",
    "daily_share": "K_DAILY_SHARE",
}


def _state(workspace: Path) -> tuple[LocalMarkdownSource, list[str], bool]:
    source = LocalMarkdownSource(workspace / "datasets")
    tables = food_tables(source)
    with_share = bool(tables) and RECOMMENDED in source.categories() and bool(source.query(RECOMMENDED))
    return source, tables, with_share


def activate(workspace: Path) -> DomainTools | None:
    """The nutrition tools and prompt when `workspace` has a food table; None otherwise."""
    source, tables, with_share = _state(workspace)
    if not tables:
        return None
    names = [n for n in TOOLS if n != "daily_share" or with_share]
    metrics = {m for food in load_foods(source, tables) for m in food.values}
    return DomainTools(
        tools=[TOOLS[n] for n in names],
        prompt=prompt(load_wiki_language(workspace), tables, metrics, with_share),
        replaces_dataset_tool=False,
    )


def describe(workspace: Path) -> DomainDescription:
    """The four tools, active or not in `workspace`, and the calculation functions."""
    _source, tables, with_share = _state(workspace)
    tools = []
    for name, function in TOOLS.items():
        active = bool(tables) and (name != "daily_share" or with_share)
        reason, detail = "", ""
        if not tables:
            reason, detail = NO_CATEGORY, "no data file declares `per: 100 g`"
        elif not active:
            reason, detail = CATEGORY_EXCLUDED, f"datasets/{RECOMMENDED}.md is missing"
        tools.append(describe_tool(
            function, NODES[name], role_of(name, ROLES.evidence, ROLES.verbatim), active=active,
            reason=reason, detail=detail,
        ))
    return DomainDescription(
        name=NAME, tools=tuple(tools),
        calculations=tuple(calculation(f) for f in (
            calculations.meal_totals, calculations.rank_foods,
            calculations.grams_for_target, calculations.daily_share,
        )),
        passing=tuple(tables),
    )


__all__ = ["NAME", "ROLES", "NODES", "activate", "describe"]
