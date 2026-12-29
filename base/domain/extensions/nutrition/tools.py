"""The chat tools of the nutrition domain, and the prompt that introduces them.

Each tool reads the food tables of the wiki that pass their check
(`checks.py`: the data files that declare `per: 100 g`), finds the foods by any of their names or data aliases
(`resolve_key`), calls a function of `calculations.py` and returns the table of
`render.py`. A return that starts with "No dataset rows found" is not appended
to the answer (`postprocess._NEGATIVE_MARKERS`): the model reads it and asks again.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field
from pydantic_ai import RunContext

from domain import tracing
from domain.chat.dataset_tools import resolve_key
from domain.chat.guardrail import _is_substantive
from domain.datasets.source import LocalMarkdownSource
from domain.wiki_settings import load_wiki_language

from . import calculations as calc
from . import render
from .calculations import Food
from .checks import RECOMMENDED, check_tables, food_tables

# The order of the metrics in a table, when the model names none.
METRIC_ORDER = ("energy", "protein", "fibre", "iron", "calcium", "potassium", "vitamin_c", "vitamin_d")
# Other names a model may give a metric, normalized (lowercase, no accents, spaces).
METRIC_NAMES = {
    "energy": ("energia", "calories", "calorias", "kcal"),
    "protein": ("proteins", "proteina", "proteinas"),
    "fibre": ("fiber", "fibra", "dietary fibre", "dietary fiber", "fibra dietaria"),
    "iron": ("hierro",),
    "calcium": ("calcio",),
    "potassium": ("potasio",),
    "vitamin_c": ("vitamina c", "vit c", "ascorbic acid", "acido ascorbico"),
    "vitamin_d": ("vitamina d", "vit d"),
}
_UNITS = {"mcg": "µg", "ug": "µg"}

NOT_FOUND = "No dataset rows found"


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode()
    return " ".join(text.lower().replace("_", " ").replace("-", " ").split())


def _unit(unit: str) -> str:
    return _UNITS.get(unit.strip().lower(), unit.strip())


def _workspace(db_path: str) -> Path:
    """Workspace root, given the SQLite DB path (workspace/.llmwiki/index.db)."""
    return Path(db_path).parent.parent


def load_foods(source: LocalMarkdownSource, categories: list[str]) -> list[Food]:
    """The rows of the food tables, one `Food` per (table, name)."""
    grouped: dict[tuple[str, str], dict] = {}
    for category in categories:
        for row in source.query(category):
            entry = grouped.setdefault((category, row.clave), {"values": {}, "units": {}, "as_of": row.as_of})
            entry["values"][row.metrica] = row.valor
            entry["units"][row.metrica] = _unit(row.unidad)
    return [Food(name, category, e["values"], e["units"], e["as_of"]) for (category, name), e in grouped.items()]


def metric_of(name: str, known: set[str]) -> str | None:
    """The metric of the food tables that `name` names, or None."""
    wanted = _normalize(name)
    for metric in known:
        if wanted in {_normalize(metric), *METRIC_NAMES.get(metric, ())}:
            return metric
    return None


class _Data:
    """The food tables of one workspace, read once per tool call."""

    def __init__(self, workspace: Path) -> None:
        self.workspace = workspace
        self.source = LocalMarkdownSource(workspace / "datasets")
        self.language = load_wiki_language(workspace)
        self.tables = food_tables(check_tables(self.source))
        self.foods = load_foods(self.source, self.tables)
        self.metrics = {m for food in self.foods for m in food.values}

    def food(self, name: str) -> Food | None:
        for category in self.tables:
            shown = resolve_key(self.source, category, name, self.workspace)
            found = next((f for f in self.foods if f.category == category and f.name == shown), None)
            if found is not None:
                return found
        return None

    def unknown_food(self, name: str) -> str:
        names = ", ".join(sorted(f.name for f in self.foods))
        return f"{NOT_FOUND} for food {name!r}. Known foods: {names}."

    def metric(self, name: str) -> str | None:
        return metric_of(name, self.metrics)

    def unknown_metric(self, name: str) -> str:
        return f"{NOT_FOUND} for metric {name!r}. Known metrics: {', '.join(_ordered(self.metrics))}."


def _ordered(metrics) -> list[str]:
    return sorted(metrics, key=lambda m: (METRIC_ORDER.index(m) if m in METRIC_ORDER else len(METRIC_ORDER), m))


# ── meal_totals ─────────────────────────────────────────────────────────────────


class MealItem(BaseModel):
    food: str = Field(description="The name of the food, as the user wrote it.")
    grams: float = Field(description="The weight of the portion, in grams.")


def meal_totals(ctx: RunContext[str], items: list[MealItem], metrics: list[str] | None = None) -> str:
    """Add up the nutrients of a meal: each food with its weight in grams.

    Use it when the user asks how much of a nutrient, or how much energy, a
    combination of foods gives.

    Args:
        ctx: Run context (deps = the SQLite database path).
        items: The foods of the meal, each with its weight in grams.
        metrics: The nutrients to add up (e.g. "protein", "fibre"); all of them when omitted.
    """
    text = _meal_totals(_Data(_workspace(ctx.deps)), items, metrics)
    tracing.mark("K_MEAL_TOTALS", tracing.READING, foods=len(items), metrics=metrics, substantive=_is_substantive(text))
    return text


def _meal_totals(data: _Data, items: list[MealItem], metrics: list[str] | None) -> str:
    pairs = []
    for item in items:
        food = data.food(item.food)
        if food is None:
            return data.unknown_food(item.food)
        pairs.append((food, item.grams))
    chosen = []
    for name in metrics or []:
        metric = data.metric(name)
        if metric is None:
            return data.unknown_metric(name)
        chosen.append(metric)
    if not chosen:
        chosen = _ordered({m for food, _ in pairs for m in food.values})
    return render.render_meal(calc.meal_totals(pairs, chosen), data.language)


# ── rank_foods ──────────────────────────────────────────────────────────────────


def rank_foods(
    ctx: RunContext[str],
    metric: str,
    category: str | None = None,
    per: Literal["100 g", "100 kcal"] = "100 g",
    top: int = 5,
) -> str:
    """Rank the foods by one nutrient, per 100 g or per 100 kcal.

    Use it when the user asks which foods have the most of a nutrient.

    Args:
        ctx: Run context (deps = the SQLite database path).
        metric: The nutrient to rank by (e.g. "iron").
        category: One food table (e.g. "vegetables"); all the tables when omitted.
        per: "100 g" ranks by weight; "100 kcal" ranks by energy (nutrient density).
        top: How many foods to list.
    """
    text = _rank_foods(_Data(_workspace(ctx.deps)), metric, category, per, top)
    tracing.mark("K_RANK_FOODS", tracing.READING, metric=metric, category=category, per=per, top=top, substantive=_is_substantive(text))
    return text


def _rank_foods(data: _Data, metric: str, category: str | None, per: str, top: int) -> str:
    chosen = data.metric(metric)
    if chosen is None:
        return data.unknown_metric(metric)
    foods = data.foods
    if category:
        table = next((t for t in data.tables if _normalize(t) == _normalize(category)), None)
        if table is None:
            return f"{NOT_FOUND} for category {category!r}. Known categories: {', '.join(data.tables)}."
        foods = [f for f in foods if f.category == table]
    ranked = calc.rank_foods(foods, chosen, per, top)
    if not ranked:
        return f"{NOT_FOUND} for metric {chosen!r} in category {category!r}."
    unit = ranked[0][0].units[chosen]
    return render.render_ranking(ranked, chosen, unit, per, data.language)


# ── grams_for_target ────────────────────────────────────────────────────────────


def grams_for_target(ctx: RunContext[str], food: str, metric: str, target: float) -> str:
    """The grams of one food that give a target amount of a nutrient.

    Use it when the user asks how much of a food reaches an amount, e.g. how
    many grams of spinach give 5 mg of iron.

    Args:
        ctx: Run context (deps = the SQLite database path).
        food: The name of the food, as the user wrote it.
        metric: The nutrient (e.g. "iron").
        target: The amount to reach, in the unit of the nutrient in the table (e.g. mg).
    """
    text = _grams_for_target(_Data(_workspace(ctx.deps)), food, metric, target)
    tracing.mark("K_GRAMS_FOR_TARGET", tracing.READING, food=food, metric=metric, target=target, substantive=_is_substantive(text))
    return text


def _grams_for_target(data: _Data, food_name: str, metric: str, target: float) -> str:
    food = data.food(food_name)
    if food is None:
        return data.unknown_food(food_name)
    chosen = data.metric(metric)
    if chosen is None:
        return data.unknown_metric(metric)
    grams = calc.grams_for_target(food, chosen, target)
    if grams is None:
        return f"{NOT_FOUND} for metric {chosen!r} of food {food.name!r} (the table has no value, or 0)."
    return render.render_grams(food, chosen, target, grams, data.language)


# ── daily_share ─────────────────────────────────────────────────────────────────


def daily_share(ctx: RunContext[str], nutrient: str, food: str | None = None, grams: float = 100) -> str:
    """The recommended daily amount of a nutrient, and the share of it that a portion of a food gives.

    Use it when the user asks how much of a nutrient a person needs per day, or
    what part of the daily amount a portion covers. When the user names no food,
    leave `food` out: never choose a food for the user. The answer lists every
    life stage of the recommended amounts.

    Args:
        ctx: Run context (deps = the SQLite database path).
        nutrient: The nutrient (e.g. "calcium").
        food: The name of the food, as the user wrote it; omitted when the user names none.
        grams: The weight of the portion, in grams. Only with `food`.
    """
    text = _daily_share(_Data(_workspace(ctx.deps)), nutrient, food, grams)
    tracing.mark("K_DAILY_SHARE", tracing.READING, food=food, grams=grams if food else None, nutrient=nutrient,
                 substantive=_is_substantive(text))
    return text


def _daily_share(data: _Data, nutrient: str, food_name: str | None, grams: float) -> str:
    food = data.food(food_name) if food_name else None
    if food_name and food is None:
        return data.unknown_food(food_name)
    rows = data.source.query(RECOMMENDED)
    nutrients = {r.dims.get("nutrient", "") for r in rows}
    chosen = metric_of(nutrient, nutrients)
    if chosen is None:
        return f"{NOT_FOUND} for nutrient {nutrient!r}. Known nutrients: {', '.join(_ordered(nutrients))}."
    rows = [r for r in rows if r.dims.get("nutrient") == chosen]
    units = {_unit(r.dims.get("unit", "")) for r in rows}
    as_of: date = max(r.as_of for r in rows)
    if food is None:
        if len(units) != 1:
            return f"{NOT_FOUND}: {RECOMMENDED} gives {chosen} in more than one unit."
        stages = [(r.clave, r.valor) for r in rows]
        return render.render_recommended(chosen, units.pop(), stages, as_of, data.language)
    amount = calc.amount_in(food, chosen, grams)
    if amount is None:
        return f"{NOT_FOUND} for nutrient {chosen!r} of food {food.name!r}: its table has no {chosen} column."
    unit = food.units[chosen]
    if units != {unit}:
        return f"{NOT_FOUND}: the unit of {chosen} in the food table ({unit}) differs from {RECOMMENDED}."
    shares = calc.daily_share(amount, [(r.clave, r.valor) for r in rows])
    return render.render_share(food, grams, chosen, amount, unit, shares, as_of, data.language)


TOOLS: dict[str, Callable] = {
    "meal_totals": meal_totals,
    "rank_foods": rank_foods,
    "grams_for_target": grams_for_target,
    "daily_share": daily_share,
}

# ── prompt ──────────────────────────────────────────────────────────────────────

_PROMPT = {
    "en": """

## Nutrition calculations (tools)
For a calculation on the food tables use the tools, never your own arithmetic:
`meal_totals` (the nutrients of a meal), `rank_foods` (the foods with the most of a
nutrient), `grams_for_target` (the grams of a food for an amount of a nutrient){share}.
Food tables: {tables}. Nutrients: {metrics}. Pass food names as the user wrote them.
Do not copy the table of a tool: the system appends the table of the last tool you
call below your answer. Comment on the result without repeating its figures, and do
not give medical advice.
""",
    "es": """

## Cálculos de nutrición (herramientas)
Para un cálculo sobre las tablas de alimentos usá las herramientas, nunca tu propia
aritmética: `meal_totals` (los nutrientes de una comida), `rank_foods` (los alimentos
con más de un nutriente), `grams_for_target` (los gramos de un alimento para una
cantidad de un nutriente){share}. Tablas de alimentos: {tables}. Nutrientes:
{metrics}. Pasá los nombres de los alimentos como los escribió el usuario. Los
argumentos de las herramientas van en inglés (`metric="iron"`). No copies la tabla de
una herramienta: el sistema agrega debajo de tu respuesta la tabla de la última
herramienta que llames. Comentá el resultado sin repetir sus cifras, y no des
consejos médicos.
""",
}
_SHARE = {
    "en": (" and `daily_share` (the recommended daily amount of a nutrient, and the share of it that a "
           "portion gives; leave `food` out when the user names no food)"),
    "es": (" y `daily_share` (la cantidad diaria recomendada de un nutriente, y el porcentaje que da "
           "una porción; sin `food` cuando el usuario no nombra un alimento)"),
}


def prompt(language: str, tables: list[str], metrics: set[str], with_share: bool) -> str:
    lang = language if language in _PROMPT else "en"
    return _PROMPT[lang].format(
        share=_SHARE[lang] if with_share else "", tables=", ".join(tables), metrics=", ".join(_ordered(metrics)),
    )
