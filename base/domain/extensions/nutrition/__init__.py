"""Nutrition domain: calculations on food tables with values per 100 g.

Domain interface (`domain/extensions/__init__.py`): `NAME`, `ROLES`, `NODES`,
`activate`, `describe`. In a wiki that enables the domain (`[domains] enabled`),
the tools are active when at least one food table passes its check (`checks.py`);
`daily_share` also needs `datasets/recommended_amounts.md` to pass.
"""

from pathlib import Path

from domain.datasets.source import LocalMarkdownSource
from domain.extensions import DomainTools, ToolRoles
from domain.extensions.description import (
    CATEGORY_EXCLUDED,
    NO_CATEGORY,
    DomainDescription,
    RequirementDescription,
    calculation,
    describe_tool,
    role_of,
)
from domain.wiki_settings import load_wiki_language

from . import calculations
from .checks import FOOD, RECOMMENDED, RECOMMENDED_KIND, check_tables, food_tables, recommended_ok
from .tools import TOOLS, load_foods, prompt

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


def _state(workspace: Path):
    source = LocalMarkdownSource(workspace / "datasets")
    checks = check_tables(source)
    tables = food_tables(checks)
    return source, checks, tables, bool(tables) and recommended_ok(checks)


def activate(workspace: Path) -> DomainTools | None:
    """The nutrition tools and prompt when a food table of `workspace` passes its
    check; None otherwise."""
    source, _checks, tables, with_share = _state(workspace)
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
    """The four tools, active or not in `workspace`, the check of each table and the
    calculation functions."""
    _source, checks, tables, with_share = _state(workspace)
    tools = []
    for name, function in TOOLS.items():
        active = bool(tables) and (name != "daily_share" or with_share)
        reason, detail = "", ""
        if not tables:
            reason, detail = NO_CATEGORY, "no food table passes its check"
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
        requirements=tuple(
            RequirementDescription(category=c.category, metrics=c.metrics, attributes=c.attributes, ok=c.ok)
            for c in checks if c.kind in (FOOD, RECOMMENDED_KIND)
        ),
        passing=tuple(c.category for c in checks if c.ok),
        excluded=tuple((c.category, c.reason) for c in checks if not c.ok),
    )


__all__ = ["NAME", "ROLES", "NODES", "activate", "describe"]
