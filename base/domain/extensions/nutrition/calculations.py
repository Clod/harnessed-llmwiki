"""The calculations of the nutrition tools, on values per 100 g.

Pure functions over `Food` values: no PydanticAI, no files. `tools.py` reads
the data tables, builds the `Food` values and renders the results.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

# The metric that `rank_foods` divides by for a ranking per 100 kcal.
ENERGY = "energy"


@dataclass(frozen=True)
class Food:
    """One row of a food table: the values per 100 g of edible portion."""

    name: str                                  # the name in the wiki language
    category: str                              # the table, e.g. "legumes"
    values: dict[str, float]                   # metric -> value per 100 g
    units: dict[str, str]                      # metric -> unit
    as_of: date


@dataclass(frozen=True)
class MealLine:
    food: Food
    grams: float
    amounts: dict[str, float | None]           # metric -> amount in the portion; None: not in the table


@dataclass(frozen=True)
class MealTotals:
    lines: tuple[MealLine, ...]
    metrics: tuple[str, ...]
    totals: dict[str, float]                   # metric -> sum of the known amounts
    units: dict[str, str]
    missing: dict[str, tuple[str, ...]] = field(default_factory=dict)  # metric -> foods without it


@dataclass(frozen=True)
class ShareRow:
    life_stage: str
    recommended: float
    share: float                               # percent of the recommended amount


def amount_in(food: Food, metric: str, grams: float) -> float | None:
    """The amount of `metric` in `grams` of `food`; None when the table has no `metric`."""
    value = food.values.get(metric)
    return None if value is None else value * grams / 100


def meal_totals(items: list[tuple[Food, float]], metrics: list[str]) -> MealTotals:
    """The amount of each metric in each (food, grams) portion, and their sum.

    A metric that a food's table does not have counts as missing for that food:
    the total adds only the foods that have it, and `missing` names the others.
    """
    lines = tuple(
        MealLine(food, grams, {m: amount_in(food, m, grams) for m in metrics}) for food, grams in items
    )
    totals: dict[str, float] = {}
    units: dict[str, str] = {}
    missing: dict[str, tuple[str, ...]] = {}
    for metric in metrics:
        known = [amount for amount in (line.amounts[metric] for line in lines) if amount is not None]
        totals[metric] = sum(known)
        units[metric] = next((f.units[metric] for f, _ in items if metric in f.units), "")
        absent = tuple(line.food.name for line in lines if line.amounts[metric] is None)
        if absent:
            missing[metric] = absent
    return MealTotals(lines, tuple(metrics), totals, units, missing)


def rank_foods(foods: list[Food], metric: str, per: str = "100 g", top: int = 5) -> list[tuple[Food, float]]:
    """The `top` foods with the most `metric`, per 100 g or per 100 kcal.

    Per 100 kcal, the value is metric ÷ energy × 100; a food without energy, or
    with energy 0, is left out. A food without `metric` is left out.
    """
    ranked: list[tuple[Food, float]] = []
    for food in foods:
        value = food.values.get(metric)
        if value is None:
            continue
        if per == "100 kcal":
            energy = food.values.get(ENERGY)
            if not energy:
                continue
            value = value / energy * 100
        ranked.append((food, value))
    ranked.sort(key=lambda pair: (-pair[1], pair[0].name))
    return ranked[:max(top, 1)]


def grams_for_target(food: Food, metric: str, target: float) -> float | None:
    """The grams of `food` that give `target` of `metric`: target ÷ value per 100 g × 100.

    None when the table has no `metric` for the food or the value is 0.
    """
    value = food.values.get(metric)
    if not value:
        return None
    return target / value * 100


def daily_share(amount: float, recommended: list[tuple[str, float]]) -> list[ShareRow]:
    """The share of each recommended daily amount that `amount` covers, in percent."""
    return [
        ShareRow(stage, rda, amount / rda * 100) for stage, rda in recommended if rda > 0
    ]
