"""The two nutrition example wikis share their documents and data tables.

examples/nutrition/ (English) and examples/nutricion/ (Spanish) carry two copies of
the same files, because a symbolic link breaks the copy step of the Windows
installer. These tests keep the copies identical and check that each wiki reads
the shared tables in its own language.
"""

from pathlib import Path

import pytest

from domain.chat.config import load_config
from domain.chat.preretrieval import named_categories
from domain.datasets.source import LocalMarkdownSource

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"
ENGLISH, SPANISH = EXAMPLES / "nutrition", EXAMPLES / "nutricion"


@pytest.mark.parametrize("folder", ["datasets", "sources"])
def test_shared_files_are_identical(folder: str) -> None:
    english = {p.name: p.read_bytes() for p in (ENGLISH / folder).iterdir() if p.is_file()}
    spanish = {p.name: p.read_bytes() for p in (SPANISH / folder).iterdir() if p.is_file()}
    assert english, f"{folder}/ is empty"
    assert english.keys() == spanish.keys()
    assert [name for name in english if english[name] != spanish[name]] == []


def test_each_wiki_reads_the_names_of_its_language() -> None:
    english = LocalMarkdownSource(ENGLISH / "datasets")
    spanish = LocalMarkdownSource(SPANISH / "datasets")
    assert english.categories() == spanish.categories() == [
        "dairy", "fruits", "legumes", "recommended_amounts", "vegetables",
    ]
    assert [r.valor for r in english.query("fruits", clave="Avocado", metrica="energy")] == [160.0]
    assert [r.valor for r in spanish.query("fruits", clave="Aguacate", metrica="energy")] == [160.0]


@pytest.mark.parametrize(("wiki", "question", "expected"), [
    (ENGLISH, "How much protein do lentils have?", ("legumes", ["Lentils, cooked"])),
    (SPANISH, "¿Cuánta proteína tienen las lentejas?", ("legumes", ["Lentejas cocidas"])),
    (SPANISH, "¿Cuántas calorías tiene la palta?", ("fruits", ["Aguacate"])),
    (SPANISH, "¿Cuánto hierro tiene el choclo?", ("vegetables", ["Maíz dulce"])),
])
def test_a_question_names_its_row(wiki: Path, question: str, expected: tuple) -> None:
    config = load_config(wiki)
    named = named_categories(question, LocalMarkdownSource(wiki / "datasets"),
                             config.data_aliases, config.language)
    assert [(categoria, named_keys) for categoria, _keys, named_keys, _rows in named] == [expected]
