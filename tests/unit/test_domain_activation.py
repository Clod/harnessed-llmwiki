"""A domain runs in a wiki only when the owner enables it (`[domains] enabled`).

Spec: .trellis/tasks/12-03-domain-activation/prd.md (A1-A5). The registry
(`domain/extensions/__init__.py`) applies the choice; each domain checks its data.
"""

import shutil
from pathlib import Path

import pytest

from domain.chat.settings_writer import write_domain_enabled
from domain.extensions import activate_all, advisory_base, describe_all
from domain.extensions.description import NOT_ENABLED
from domain.wiki_settings import load_enabled_domains
from services import chat
from services.wiki import open_wiki

ROOT = Path(__file__).resolve().parents[2]
URL = dict(base_url="http://localhost:1234/v1", api_key="fake-key", model="fake-model")
NUTRITION_TOOLS = {"meal_totals", "rank_foods", "grams_for_target", "daily_share"}
FINANCE_TOOLS = {"estimar_alternativas", "tasa_plazo_fijo", "tasa_caucion", "cotizacion_dolar",
                 "precio_accion", "rendimiento_fci"}


def _copy(tmp_path: Path, source: Path) -> Path:
    target = tmp_path / source.name
    shutil.copytree(source, target, ignore=shutil.ignore_patterns(".git"))
    return target


def _without_domains(workspace: Path) -> Path:
    config = workspace / "wiki_config.toml"
    text = config.read_text(encoding="utf-8")
    config.write_text(text[:text.index("\n# The domains of tools")] + "\n", encoding="utf-8")
    return workspace


def _tools(workspace: Path) -> set[str]:
    agents = chat.build_agents(open_wiki(workspace), **URL)
    return set(agents.agent._function_toolset.tools)


# ── reading the choice ──────────────────────────────────────────────────────────


@pytest.mark.parametrize("text, expected", [
    (None, ()),
    ('[wiki]\nlanguage = "en"\n', ()),
    ('[domains]\nenabled = ["nutrition", "nutrition", " finance_argentina "]\n', ("nutrition", "finance_argentina")),
    ('[domains]\nenabled = "nutrition"\n', ()),
    ("[domains\n", ()),
])
def test_load_enabled_domains(tmp_path, text, expected):
    if text is not None:
        (tmp_path / "wiki_config.toml").write_text(text, encoding="utf-8")
    assert load_enabled_domains(tmp_path) == expected


# ── A1-A3: the tools follow the choice ──────────────────────────────────────────


def test_a1_nutrition_tools_only_when_enabled(tmp_path):
    workspace = _copy(tmp_path, ROOT / "examples" / "nutrition")
    assert NUTRITION_TOOLS <= _tools(workspace)
    _without_domains(workspace)
    assert not (NUTRITION_TOOLS & _tools(workspace))
    assert activate_all(workspace) is None


def test_a2_a_food_table_alone_enables_nothing(tmp_path):
    workspace = tmp_path / "recipes"
    (workspace / "datasets").mkdir(parents=True)
    shutil.copy(ROOT / "examples" / "nutrition" / "datasets" / "legumes.md", workspace / "datasets")
    assert activate_all(workspace) is None
    assert "query_dataset" in _tools(workspace)


def test_a3_finance_tools_only_when_enabled(tmp_path):
    workspace = _copy(tmp_path, ROOT / "tests" / "fixtures" / "wikis" / "finanzas-argentinas")
    tools = _tools(workspace)
    assert FINANCE_TOOLS <= tools and "query_dataset" not in tools
    assert advisory_base(workspace, "es")[0]
    _without_domains(workspace)
    tools = _tools(workspace)
    assert not (FINANCE_TOOLS & tools) and "query_dataset" in tools
    assert advisory_base(workspace, "es") == ((), ())


# ── the Tools tab description ───────────────────────────────────────────────────


def test_a_domain_not_enabled_has_every_tool_inactive_with_its_reason(tmp_path):
    workspace = _without_domains(_copy(tmp_path, ROOT / "examples" / "nutrition"))
    _generic, described, unknown = describe_all(workspace)
    nutrition = next(d for d in described if d.name == "nutrition")
    assert not nutrition.enabled and unknown == ()
    assert all(not t.active and t.reason == NOT_ENABLED for t in nutrition.tools)


def test_an_unknown_name_is_reported(tmp_path):
    (tmp_path / "wiki_config.toml").write_text('[domains]\nenabled = ["nutricion"]\n', encoding="utf-8")
    assert describe_all(tmp_path)[2] == ("nutricion",)


def test_a5_a_table_without_per_is_excluded_and_not_ranked(tmp_path):
    workspace = _copy(tmp_path, ROOT / "examples" / "nutrition")
    fruits = workspace / "datasets" / "fruits.md"
    fruits.write_text(fruits.read_text(encoding="utf-8").replace("per: 100 g\n", ""), encoding="utf-8")
    nutrition = next(d for d in describe_all(workspace)[1] if d.name == "nutrition")
    assert ("fruits", "does not declare `per: 100 g`") in nutrition.excluded
    assert "fruits" not in nutrition.passing and "legumes" in nutrition.passing
    assert {r.category: r.ok for r in nutrition.requirements} == {
        "dairy": True, "legumes": True, "recommended_amounts": True, "vegetables": True,
    }
    from domain.extensions.nutrition.tools import rank_foods

    class _Ctx:
        deps = str(workspace / ".llmwiki" / "index.db")

    assert "Avocado" not in rank_foods(_Ctx(), "energy", top=50)


def test_a_per_value_other_than_100_g_fails_its_check(tmp_path):
    workspace = _copy(tmp_path, ROOT / "examples" / "nutrition")
    dairy = workspace / "datasets" / "dairy.md"
    dairy.write_text(dairy.read_text(encoding="utf-8").replace("per: 100 g", "per: 1 cup"), encoding="utf-8")
    nutrition = next(d for d in describe_all(workspace)[1] if d.name == "nutrition")
    assert ("dairy", "declares `per: 1 cup`, not `per: 100 g`") in nutrition.excluded


# ── writing the choice ──────────────────────────────────────────────────────────


def test_write_domain_enabled_keeps_the_file_and_the_order(tmp_path):
    config = tmp_path / "wiki_config.toml"
    config.write_text('# my wiki\n[wiki]\nlanguage = "es"  # Spanish\n', encoding="utf-8")
    assert write_domain_enabled(tmp_path, "nutrition", True)
    assert write_domain_enabled(tmp_path, "finance_argentina", True)
    assert not write_domain_enabled(tmp_path, "nutrition", True)
    assert load_enabled_domains(tmp_path) == ("nutrition", "finance_argentina")
    assert write_domain_enabled(tmp_path, "nutrition", False)
    assert load_enabled_domains(tmp_path) == ("finance_argentina",)
    assert config.read_text(encoding="utf-8").startswith('# my wiki\n[wiki]\nlanguage = "es"  # Spanish\n')


def test_disabling_a_domain_that_is_not_enabled_writes_nothing(tmp_path):
    assert not write_domain_enabled(tmp_path, "nutrition", False)
    assert not (tmp_path / "wiki_config.toml").exists()
