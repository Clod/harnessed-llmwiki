"""The nutrition domain package (base/domain/extensions/nutrition/).

Spec: .trellis/tasks/12-03-nutrition-tools (prd.md, acceptance A1-A6). The
figures come from the example tables (examples/nutrition, examples/nutricion):
lentils, cooked 9.02 g protein and 7.9 g fibre per 100 g; skim milk 3.37 g
protein; spinach 2.71 mg iron; plain yogurt 121 mg calcium.

No test calls the model: the agent test builds the tool-return messages with the
pydantic-ai classes, as test_domain_tools_regression.py does.
"""

import shutil
from datetime import date
from pathlib import Path

import pytest
from pydantic_ai import Tool
from pydantic_ai.messages import ModelRequest, ToolReturnPart

from domain.chat.guardrail import _is_substantive
from domain.chat.postprocess import answer_with_table
from domain.extensions import domains, roles
from domain.extensions.nutrition import activate, describe
from domain.extensions.nutrition import calculations as calc
from domain.extensions.nutrition.tools import (
    MealItem,
    daily_share,
    grams_for_target,
    meal_totals,
    rank_foods,
)
from services import chat
from services.wiki import open_wiki

ROOT = Path(__file__).resolve().parents[2]
URL = dict(base_url="http://localhost:1234/v1", api_key="fake-key", model="fake-model")
TOOL_NAMES = ["daily_share", "grams_for_target", "meal_totals", "rank_foods"]


class _Ctx:
    """Minimal RunContext mock: the tools only need ctx.deps."""

    def __init__(self, workspace: Path) -> None:
        self.deps = str(workspace / ".llmwiki" / "index.db")


@pytest.fixture
def english(tmp_path) -> Path:
    return _copy(tmp_path, "nutrition")


@pytest.fixture
def spanish(tmp_path) -> Path:
    return _copy(tmp_path, "nutricion")


def _copy(tmp_path: Path, example: str) -> Path:
    target = tmp_path / example
    shutil.copytree(ROOT / "examples" / example, target, ignore=shutil.ignore_patterns(".git"))
    return target


# ── calculations ────────────────────────────────────────────────────────────────


def _food(name, values, energy=None):
    values = dict(values)
    if energy is not None:
        values["energy"] = energy
    return calc.Food(name, "t", values, {m: "g" for m in values}, date(2018, 4, 1))


def test_meal_totals_leave_a_missing_metric_out_of_the_total():
    lentils = _food("Lentils", {"protein": 9.02, "fibre": 7.9})
    milk = _food("Milk", {"protein": 3.37})
    result = calc.meal_totals([(lentils, 150), (milk, 200)], ["protein", "fibre"])
    assert round(result.totals["protein"], 2) == 20.27
    assert round(result.totals["fibre"], 2) == 11.85
    assert result.missing == {"fibre": ("Milk",)}


def test_rank_per_100_kcal_divides_by_energy_and_skips_zero_energy():
    foods = [_food("A", {"iron": 2.0}, energy=100), _food("B", {"iron": 1.0}, energy=20),
             _food("C", {"iron": 9.0}, energy=0), _food("D", {"protein": 1.0}, energy=50)]
    assert [(f.name, v) for f, v in calc.rank_foods(foods, "iron", "100 kcal")] == [("B", 5.0), ("A", 2.0)]
    assert [f.name for f, _ in calc.rank_foods(foods, "iron", "100 g", top=1)] == ["C"]


def test_grams_for_target_and_a_zero_value():
    assert round(calc.grams_for_target(_food("S", {"iron": 2.71}), "iron", 5), 1) == 184.5
    assert calc.grams_for_target(_food("S", {"iron": 0.0}), "iron", 5) is None
    assert calc.grams_for_target(_food("S", {}), "iron", 5) is None


def test_daily_share_is_a_percent_per_life_stage():
    rows = calc.daily_share(242, [("Adults 19–50 years", 1000), ("Teens", 1300)])
    assert [(r.life_stage, round(r.share, 1)) for r in rows] == [("Adults 19–50 years", 24.2), ("Teens", 18.6)]


# ── tools on the example wikis (A1-A5) ──────────────────────────────────────────


def test_a1_meal_totals(english):
    text = meal_totals(_Ctx(english), [MealItem(food="lentils", grams=150), MealItem(food="skim milk", grams=200)],
                       ["protein", "fibre"])
    assert "| Lentils, cooked | 150 | 13.53 | 11.85 |" in text
    assert "| Skim milk | 200 | 6.74 | — |" in text
    assert "| **Total** | 350 | **20.27** | **11.85** |" in text
    assert "Fibre: the table of Skim milk has no value" in text
    assert "datasets/legumes.md (as of 2018-04-01)" in text


def test_a2_rank_vegetables_by_iron_per_100_kcal(english):
    text = rank_foods(_Ctx(english), "iron", "vegetables", "100 kcal")
    assert "| 1 | Spinach | 11.78 |" in text


def test_a3_grams_of_spinach_for_5_mg_of_iron(english):
    assert "5 ÷ 2.71 × 100 = **184.5 g**" in grams_for_target(_Ctx(english), "spinach", "iron", 5)


def test_a4_daily_share_of_yogurt_calcium(english):
    text = daily_share(_Ctx(english), "calcium", "plain yogurt", 200)
    assert "**242 mg** of calcium" in text
    assert "| Adults 19–50 years | 1000 | 24.2 % |" in text
    assert "not medical advice" in text
    assert "datasets/recommended_amounts.md (as of 2023-09-14)" in text


def test_daily_share_with_no_food_gives_the_recommended_amounts(english, spanish):
    """«How much calcium does an adult need?» names no food, so the answer names none."""
    text = daily_share(_Ctx(english), "calcium")
    assert "**Recommended daily amount of calcium**" in text
    assert "| Life stage | Recommended amount (mg) |" in text
    assert "| Adults 19–50 years | 1000 |" in text
    assert "%" not in text and "datasets/dairy.md" not in text
    assert "datasets/recommended_amounts.md (as of 2023-09-14)" in text and "not medical advice" in text
    assert "| Mujeres de 19 a 50 años | 18 |" in daily_share(_Ctx(spanish), "hierro")
    assert daily_share(_Ctx(english), "magnesium").startswith("No dataset rows found")


def test_the_model_can_leave_the_food_out(english):
    """The schema the model reads: with `food` required, the model chose a food nobody named."""
    tool = next(t for t in activate(english).tools if t.__name__ == "daily_share")
    assert Tool(tool).tool_def.parameters_json_schema["required"] == ["nutrient"]


def test_a5_spanish_names_aliases_and_metric_names(spanish):
    ctx = _Ctx(spanish)
    text = meal_totals(ctx, [MealItem(food="lentejas", grams=150), MealItem(food="leche descremada", grams=200)],
                       ["proteína", "fibra"])
    assert "| **Total** | 350 | **20.27** | **11.85** |" in text
    assert "Fibra: la tabla de Leche descremada no tiene el valor" in text
    assert "184.5 g" in grams_for_target(ctx, "espinaca", "hierro", 5)
    share = daily_share(ctx, "calcio", "yogur natural", 200)
    assert "| Adultos de 19 a 50 años | 1000 | 24.2 % |" in share
    assert "no un consejo médico" in share
    assert "Aguacate" in meal_totals(ctx, [MealItem(food="palta", grams=100)], ["energy"])


@pytest.mark.parametrize("call", [
    lambda ctx: meal_totals(ctx, [MealItem(food="quinoa", grams=100)]),
    lambda ctx: rank_foods(ctx, "magnesium"),
    lambda ctx: rank_foods(ctx, "iron", "cereals"),
    lambda ctx: grams_for_target(ctx, "spinach", "calcium", 100),
    lambda ctx: daily_share(ctx, "calcium", "spinach", 100),
])
def test_a_lookup_that_fails_is_not_substantive(english, call):
    text = call(_Ctx(english))
    assert text.startswith("No dataset rows found")
    assert not _is_substantive(text)


def test_an_unknown_food_lists_the_known_foods(english):
    text = meal_totals(_Ctx(english), [MealItem(food="quinoa", grams=100)])
    assert "Known foods:" in text and "Lentils, cooked" in text


# ── activation (A6) ─────────────────────────────────────────────────────────────


def test_active_in_both_nutrition_wikis(english, spanish):
    for workspace in (english, spanish):
        tools = activate(workspace)
        assert sorted(t.__name__ for t in tools.tools) == TOOL_NAMES
        assert tools.replaces_dataset_tool is False
    assert "Tablas de alimentos" in activate(spanish).prompt


def test_daily_share_needs_the_recommended_amounts(english):
    (english / "datasets" / "recommended_amounts.md").unlink()
    assert "daily_share" not in [t.__name__ for t in activate(english).tools]
    share = next(t for t in describe(english).tools if t.name == "daily_share")
    assert not share.active and "recommended_amounts.md" in share.detail


@pytest.mark.parametrize("example", ["finanzas-argentinas", "fairy-tales"])
def test_inactive_without_a_food_table(example):
    workspace = ROOT / "examples" / example
    assert activate(workspace) is None
    assert not any(t.active for t in describe(workspace).tools)


def test_the_registry_finds_the_domain_and_its_verbatim_roles():
    assert "nutrition" in domains()
    assert set(TOOL_NAMES) <= roles().verbatim


def test_build_agents_registers_the_tools(english):
    agents = chat.build_agents(open_wiki(english), **URL)
    for agent in (agents.agent, agents.agent_pre_retrieval):
        assert set(TOOL_NAMES) <= set(agent._function_toolset.tools)
        assert "query_dataset" in agent._function_toolset.tools


# ── the table reaches the answer ────────────────────────────────────────────────


def test_the_tool_table_is_appended_to_the_answer(english):
    table = grams_for_target(_Ctx(english), "spinach", "iron", 5)
    messages = [ModelRequest(parts=[ToolReturnPart(tool_name="grams_for_target", content=table, tool_call_id="c1")])]
    answer = answer_with_table("Spinach is a good source of iron.", messages, "en")
    assert answer.startswith("Spinach is a good source of iron.")
    assert answer.endswith(table.strip())
