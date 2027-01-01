"""The reasons that a dataset file is not read, or is read in part, which the Data screen shows.

Before, the reason was only in the log: a file with `as_of: april 2018` disappeared from the screen.
"""

from __future__ import annotations

import pytest

from domain.datasets.parser import parse_dataset_markdown
from domain.datasets.source import LocalMarkdownSource

META = {"type": "dataset", "categoria": "oils", "formato": "largo", "clave": "food",
        "metricas": "{iron: mg}", "as_of": "2026-01-01", "fuente": "usda"}
MATRIX = {"formato": "matriz", "columnas_dim": "term", "metrica": "iron", "unidad": "mg"}
TABLE = "| food | iron |\n|---|---|\n| Olive | 0.5 |\n"


def _file(changes: dict[str, str | None] | None = None, table: str = TABLE) -> str:
    meta = {**META, **(changes or {})}
    head = "".join(f"{key}: {value}\n" for key, value in meta.items() if value is not None)
    return f"---\n{head}---\n\n{table}"


def _read(text: str):
    problems = []
    rows = parse_dataset_markdown(text, filename_slug="oils", problems=problems)
    # The rows do not depend on who asks for the reasons.
    assert rows == parse_dataset_markdown(text, filename_slug="oils")
    return rows, problems


def test_a_valid_file_has_no_reason() -> None:
    rows, problems = _read(_file())
    assert len(rows) == 1 and problems == []


@pytest.mark.parametrize(("text", "reason"), [
    (TABLE, "there is no front matter"),
    (_file({"type": "concept"}), "there is no front matter"),
    (_file({"categoria": "[oils"}), "unparseable front matter"),
    (_file({"format": "long"}), "key written in English and in Spanish: format/formato"),
    (_file({"fuente": None}), "missing required key(s): fuente"),
    (_file({"formato": "wide"}), "unknown formato “wide”"),
    (_file({"as_of": "april 2018"}), "invalid date “april 2018”"),
    (_file(table="no table\n"), "no markdown table"),
    (_file(MATRIX | {"unidad": None}), "matriz missing key(s): unidad"),
    (_file(MATRIX | {"clave": "name"}), "clave column “name” absent"),
    (_file({"metricas": None}), "largo missing key(s): metricas"),
    (_file({"metricas": "iron"}), "non-empty mapping"),
    (_file({"clave": "name"}), "clave column “name” absent"),
    (_file({"metricas": "{zinc: mg}"}), "metric column “zinc” absent"),
    (_file({"claves_idioma": "es"}), "claves_idioma must map"),
    (_file({"claves_idioma": "{es: alimento}"}), "claves_idioma column(s) alimento absent"),
])
def test_a_rejected_file_says_why(text: str, reason: str) -> None:
    rows, problems = _read(text)
    assert rows == []
    assert len(problems) == 1 and reason in problems[0]


@pytest.mark.parametrize(("table", "changes", "reason"), [
    (TABLE + "| Corn | 3% |\n", {}, "non-numeric cell “3%” in the row of “Corn”, column “iron”"),
    (TABLE + "| Soy |\n", {}, "the row of “Soy” has fewer cells than the header"),
    (TABLE + "| Olive | 0.7 |\n", {}, "two values of “iron” for “Olive”"),
    ("| food | iron | as_of |\n|---|---|---|\n| Olive | 0.5 | may |\n", {}, "invalid date “may” in the row of “Olive”"),
])
def test_a_value_left_out_or_replaced_is_reported(table: str, changes: dict, reason: str) -> None:
    rows, problems = _read(_file(changes, table))
    assert [r.clave for r in rows] == ["Olive"]
    assert len(problems) == 1 and reason in problems[0]


def test_an_empty_cell_is_not_reported() -> None:
    rows, problems = _read(_file(table=TABLE + "| Corn | |\n"))
    assert len(rows) == 1 and problems == []


def test_the_source_lists_each_file_with_something_wrong(tmp_path) -> None:
    folder = tmp_path / "datasets"
    folder.mkdir()
    (folder / "oils.md").write_text(_file(), encoding="utf-8")
    (folder / "empty.md").write_text(_file({"categoria": "empty"}, "| food | iron |\n|---|---|\n"), encoding="utf-8")
    (folder / "binary.md").write_bytes(b"\xff\xfe\x00")
    (folder / "._oils.md").write_bytes(b"\xff")
    source = LocalMarkdownSource(folder, "en")
    assert source.categories() == ["oils"]
    problems = source.problems()
    assert sorted(problems) == ["binary", "empty"]
    assert problems["empty"] == ["the table has no row with a number"]
    assert "cannot be read" in problems["binary"][0]
    assert LocalMarkdownSource(tmp_path / "absent", "en").problems() == {}
