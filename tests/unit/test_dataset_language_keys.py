"""English key names and a name column per language in dataset files.

Spec: docs/contracts/datasets-format.md §3.0 (key names) and §3.7 (claves_idioma).
One shared file serves an English wiki and a Spanish wiki: each wiki shows the
names of its language, and a lookup with any name of a row finds the row.
"""

import logging
from pathlib import Path

from domain.chat.config import load_config
from domain.chat.dataset_tools import query_dataset
from domain.chat.preretrieval import named_categories
from domain.datasets.parser import parse_dataset_markdown
from domain.datasets.source import LocalMarkdownSource

# ── fixtures ────────────────────────────────────────────────────────────────────

_LEGUMES_EN = """\
---
type: dataset
category: legumes
format: long
key: food
key_languages:
  es: alimento
metrics:
  protein: g
  fibre: g
as_of: 2026-12-01
source: USDA FoodData Central
---

| food              | alimento          | protein | fibre |
|-------------------|-------------------|---------|-------|
| Lentils, cooked   | Lentejas cocidas  | 9.0     | 7.9   |
| Black beans       |                   | 8.9     | 8.7   |
"""

_LEGUMES_ES = """\
---
type: dataset
categoria: legumes
formato: largo
clave: food
claves_idioma:
  es: alimento
metricas:
  protein: g
  fibre: g
as_of: 2026-12-01
fuente: USDA FoodData Central
---

| food              | alimento          | protein | fibre |
|-------------------|-------------------|---------|-------|
| Lentils, cooked   | Lentejas cocidas  | 9.0     | 7.9   |
| Black beans       |                   | 8.9     | 8.7   |
"""

_FRUITS_MATRIX = """\
---
type: dataset
category: fruits
format: matrix
key: food
key_languages:
  es: alimento
column_dimension: portion
metric: energy
unit: kcal
as_of: 2026-12-01
source: USDA FoodData Central
---

| food     | alimento | 100g | 1 cup |
|----------|----------|------|-------|
| Avocado  | Aguacate | 160  | 240   |
"""


class _Ctx:
    """Minimal RunContext mock — the tools only need ctx.deps."""

    def __init__(self, deps: str) -> None:
        self.deps = deps


def _wiki(tmp_path: Path, language: str, aliases: str = "") -> Path:
    workspace = tmp_path / f"wiki-{language}"
    (workspace / "datasets").mkdir(parents=True)
    (workspace / ".llmwiki").mkdir()
    (workspace / "datasets" / "legumes.md").write_text(_LEGUMES_EN, encoding="utf-8")
    (workspace / "datasets" / "fruits.md").write_text(_FRUITS_MATRIX, encoding="utf-8")
    (workspace / "wiki_config.toml").write_text(
        f'[wiki]\nlanguage = "{language}"\n{aliases}', encoding="utf-8",
    )
    return workspace


def _ctx(workspace: Path) -> _Ctx:
    return _Ctx(deps=str(workspace / ".llmwiki" / "index.db"))


# ── English key names ───────────────────────────────────────────────────────────


def test_english_keys_parse_like_their_spanish_twin() -> None:
    english = parse_dataset_markdown(_LEGUMES_EN, filename_slug="legumes", language="es")
    spanish = parse_dataset_markdown(_LEGUMES_ES, filename_slug="legumes", language="es")
    assert english == spanish
    assert len(english) == 4   # 2 rows x 2 metrics


def test_english_matrix_value_is_read_as_matriz() -> None:
    rows = parse_dataset_markdown(_FRUITS_MATRIX, filename_slug="fruits", language="en")
    assert {(r.clave, r.dims["portion"], r.valor) for r in rows} == {
        ("Avocado", "100g", 160.0), ("Avocado", "1 cup", 240.0),
    }


def test_a_key_in_both_languages_rejects_the_file(caplog) -> None:
    text = _LEGUMES_EN.replace("format: long", "format: long\nformato: largo")
    with caplog.at_level(logging.ERROR, logger="wiki.domain.datasets.parser"):
        rows = parse_dataset_markdown(text, filename_slug="legumes")
    assert rows == []
    assert "format/formato" in caplog.text
    assert "file rejected" in caplog.text


def test_largo_accepts_a_source_column() -> None:
    text = """\
---
type: dataset
category: rates
format: long
key: name
metrics:
  rate: "%"
as_of: 2026-12-01
source: default
---

| name | rate | source  |
|------|------|---------|
| A    | 1.0  | row.org |
"""
    [row] = parse_dataset_markdown(text, filename_slug="rates")
    assert row.fuente == "row.org"


def test_attributes_return_the_spanish_names(tmp_path) -> None:
    workspace = _wiki(tmp_path, "en")
    attributes = LocalMarkdownSource(workspace / "datasets").attributes("legumes")
    assert attributes["clave"] == "food"
    assert attributes["formato"] == "largo"
    assert "key" not in attributes


# ── name column per language ────────────────────────────────────────────────────


def test_spanish_wiki_shows_the_spanish_name_and_falls_back() -> None:
    rows = parse_dataset_markdown(_LEGUMES_EN, filename_slug="legumes", language="es")
    assert {r.clave for r in rows} == {"Lentejas cocidas", "Black beans"}
    lentils = next(r for r in rows if r.clave == "Lentejas cocidas")
    assert lentils.names == ("Lentejas cocidas", "Lentils, cooked")


def test_english_wiki_shows_the_mandatory_name() -> None:
    rows = parse_dataset_markdown(_LEGUMES_EN, filename_slug="legumes", language="en")
    assert {r.clave for r in rows} == {"Lentils, cooked", "Black beans"}


def test_matrix_name_column_is_not_a_dimension() -> None:
    rows = parse_dataset_markdown(_FRUITS_MATRIX, filename_slug="fruits", language="es")
    assert {r.dims["portion"] for r in rows} == {"100g", "1 cup"}
    assert {r.clave for r in rows} == {"Aguacate"}


def test_a_declared_name_column_missing_from_the_table_rejects_the_file(caplog) -> None:
    text = _LEGUMES_EN.replace("es: alimento", "es: nombre")
    with caplog.at_level(logging.ERROR, logger="wiki.domain.datasets.parser"):
        assert parse_dataset_markdown(text, filename_slug="legumes") == []
    assert "nombre" in caplog.text


def test_a_file_without_key_languages_has_no_names() -> None:
    rows = parse_dataset_markdown(_LEGUMES_EN.replace("key_languages:\n  es: alimento\n", ""),
                                  filename_slug="legumes", language="es")
    assert {r.clave for r in rows} == {"Lentils, cooked", "Black beans"}
    assert all(r.names == () for r in rows)


def test_source_reads_the_language_of_the_wiki(tmp_path) -> None:
    spanish = LocalMarkdownSource(_wiki(tmp_path, "es") / "datasets")
    english = LocalMarkdownSource(_wiki(tmp_path, "en") / "datasets")
    assert {r.clave for r in spanish.query("legumes")} == {"Lentejas cocidas", "Black beans"}
    assert {r.clave for r in english.query("legumes")} == {"Lentils, cooked", "Black beans"}


def test_source_filter_accepts_any_name(tmp_path) -> None:
    source = LocalMarkdownSource(_wiki(tmp_path, "es") / "datasets")
    by_english = source.query("legumes", clave="Lentils, cooked", metrica="protein")
    by_spanish = source.query("legumes", clave="Lentejas cocidas", metrica="protein")
    assert by_english == by_spanish
    assert [r.valor for r in by_spanish] == [9.0]


def test_key_aliases_map_the_shown_name_to_the_others(tmp_path) -> None:
    source = LocalMarkdownSource(_wiki(tmp_path, "es") / "datasets")
    assert source.key_aliases() == {
        "Lentejas cocidas": ["Lentils, cooked"],
        "Aguacate": ["Avocado"],
    }


# ── recognition and lookup ──────────────────────────────────────────────────────


def test_a_spanish_question_with_the_english_name_names_the_row(tmp_path) -> None:
    workspace = _wiki(tmp_path, "es")
    config = load_config(workspace)
    source = LocalMarkdownSource(workspace / "datasets")
    named = named_categories("¿Cuánta proteína tienen los lentils, cooked?", source,
                             config.data_aliases, "es")
    assert [(categoria, named_keys) for categoria, _keys, named_keys, _rows in named] == [
        ("legumes", ["Lentejas cocidas"]),
    ]


def test_query_dataset_finds_the_row_by_either_name(tmp_path) -> None:
    ctx = _ctx(_wiki(tmp_path, "es"))
    for name in ("Lentejas cocidas", "Lentils, cooked", "lentejas COCIDAS"):
        result = query_dataset(ctx, "legumes", clave=name, metrica="protein")
        assert "Lentejas cocidas" in result and "9.0" in result, name


def test_query_dataset_resolves_a_hand_written_alias(tmp_path) -> None:
    workspace = _wiki(tmp_path, "es", '[alias_datos]\nAguacate = ["palta"]\n')
    result = query_dataset(_ctx(workspace), "fruits", clave="palta")
    assert "Aguacate" in result and "160.0" in result


def test_query_dataset_unknown_key_keeps_the_message(tmp_path) -> None:
    result = query_dataset(_ctx(_wiki(tmp_path, "es")), "legumes", clave="quinoa")
    assert result.startswith("No dataset rows found for categoria='legumes', clave='quinoa'")
    assert "Lentejas cocidas" in result
