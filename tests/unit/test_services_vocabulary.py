"""services.vocabulary on a copy of the finance example."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from domain.chat.config import load_config
from domain.chat.scope import is_blacklisted
from services import vocabulary as vocab
from services.wiki import open_wiki

ROOT = Path(__file__).resolve().parents[2]

EXAMPLE = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "wikis" / "finanzas-argentinas"


@pytest.fixture
def wiki(tmp_path, monkeypatch):
    monkeypatch.delenv("WIKI_AUTOCOMMIT", raising=False)
    folder = tmp_path / "finanzas"
    shutil.copytree(EXAMPLE, folder, ignore=shutil.ignore_patterns("cache", "traces"))
    return open_wiki(folder)


def last_commit(wiki) -> tuple[str, list[str]]:
    message = subprocess.run(["git", "log", "-1", "--format=%s"], cwd=wiki.path, capture_output=True, text=True).stdout
    files = subprocess.run(["git", "show", "--name-only", "--format=", "HEAD"], cwd=wiki.path,
                           capture_output=True, text=True).stdout.split()
    return message.strip(), files


def test_the_roster_holds_the_datasets_and_the_concept_pages_with_their_origin(wiki):
    entries = {e.name: e for e in vocab.read_vocabulary(wiki).roster}
    assert entries["Plazo fijo UVA"].origin == "concept" and entries["Plazo fijo UVA"].page == "concepts/plazo-fijo-uva"
    assert {e.origin for e in entries.values()} == {"category", "key", "concept", "topic"}
    assert entries["liquidez"].origin == "topic"
    names = [e.name for e in vocab.read_vocabulary(wiki).roster]
    assert len(names) == len({n.casefold() for n in names})


def test_the_aliases_carry_their_origin(wiki):
    by_canonical = {c.canonical: {a.alias: a.origin for a in c.aliases} for c in vocab.read_vocabulary(wiki).aliases}
    assert by_canonical["dolar"] == {"billete verde": "hand", "divisa": "hand", "USD": "generated"}
    assert by_canonical["Bonos Duales"] == {"Duales": "generated", "Dual": "generated"}


def test_the_lists_and_the_findings(wiki):
    v = vocab.read_vocabulary(wiki)
    assert v.blacklist == ("cedear", "cedears", "cripto", "bitcoin")
    # «UVA» is the unit, not another name of the deposit: a curator rejected it.
    assert v.rejected == (("cedear", "accion"), ("cedear", "acciones"), ("Plazo fijo UVA", "UVA"))
    # The ingestion gave «Galicia» to the bank and to the ticker, and «cauciones» to the
    # concept and to the dataset category: a curator decides.
    assert [f.terms for f in v.findings if f.check == "vocab_ambiguous"] == [
        ("galici", "Banco Galicia", "GGAL"), ("caucion", "Cauciones bursátiles", "caucion")]


def test_a_blacklist_term_is_committed_and_refuses_the_next_question(wiki):
    vocab.add_blacklist_term(wiki, "futuros")
    assert is_blacklisted("¿Conviene operar futuros?", load_config(wiki.path).blacklist)
    message, files = last_commit(wiki)
    assert message == 'vocabulary: blacklist "futuros"' and "wiki_config.toml" in files


def test_a_covered_name_cannot_go_to_the_blacklist(wiki):
    with pytest.raises(vocab.VocabularyEditError) as refused:
        vocab.add_blacklist_term(wiki, "plazo fijo uva")
    assert refused.value.code == "covered"
    with pytest.raises(vocab.VocabularyEditError):
        vocab.add_blacklist_term(wiki, "Acciones")      # a dataset category of the example


def test_a_hand_alias_needs_a_covered_canonical_and_may_name_another_one(wiki):
    with pytest.raises(vocab.VocabularyEditError) as refused:
        vocab.add_alias(wiki, "Bitcoin", "BTC")
    assert refused.value.code == "unknown_canonical"
    # The curator writes the alias: the screen does not judge whether it is false.
    vocab.add_alias(wiki, "Bonos CER y UVA", "Bono indexado")
    assert "Bono indexado" in load_config(wiki.path).data_aliases["Bonos CER y UVA"]
    vocab.add_alias(wiki, "Plazo fijo UVA", "PF UVA")
    assert "PF UVA" in load_config(wiki.path).data_aliases["Plazo fijo UVA"]


def test_a_hand_alias_belongs_to_the_name_the_user_typed(wiki):
    # The page "FCI Money Market" and the category `fci_money_market` are equal once
    # normalized; the alias goes to the page, the name the user typed.
    vocab.add_alias(wiki, "FCI Money Market", "FCI")
    aliases = load_config(wiki.path).data_aliases
    assert "FCI" in aliases["FCI Money Market"] and "fci_money_market" not in aliases
    # A name typed with another spelling takes the roster's spelling.
    vocab.add_alias(wiki, "plazo fijo uva", "PF UVA")
    assert "PF UVA" in load_config(wiki.path).data_aliases["Plazo fijo UVA"]


def test_rejecting_a_generated_alias_removes_it_for_good(wiki):
    vocab.reject_alias(wiki, "CER", "Coeficiente de Estabilización de Referencia")
    v = vocab.read_vocabulary(wiki)
    assert ("CER", "Coeficiente de Estabilización de Referencia") in v.rejected
    assert "CER" not in {c.canonical for c in v.aliases}
    assert last_commit(wiki)[0] == 'vocabulary: reject alias "Coeficiente de Estabilización de Referencia" of "CER"'
    vocab.unreject_alias(wiki, "CER", "Coeficiente de Estabilización de Referencia")
    assert "CER" in {c.canonical for c in vocab.read_vocabulary(wiki).aliases}


def test_rejecting_a_hand_alias_also_removes_the_hand_copy(wiki):
    vocab.reject_alias(wiki, "dolar", "divisa")
    by_canonical = {c.canonical: [a.alias for a in c.aliases] for c in vocab.read_vocabulary(wiki).aliases}
    assert by_canonical["dolar"] == ["USD", "billete verde"]
    assert "divisa" not in (wiki.path / "wiki_config.toml").read_text().split("[falsos_sinonimos]")[0]


def test_a_key_opens_the_whole_dataset_of_its_category_with_its_row_marked(wiki):
    (table,) = vocab.dataset_tables(wiki, key="banco nacion")
    assert table.category == "plazo_fijo" and table.marked == "Banco Nación"
    assert table.path == "datasets/plazo_fijo.md"
    assert table.metrics == ("TNA",) and table.unit == "%" and table.source == "bcra.gob.ar"
    assert table.columns == ("30d", "60d", "90d", "180d", "365d")
    assert len(table.rows) == 8 and dict(table.rows)["Banco Nación"] == ("33", "34", "35", "36", "37")


def test_a_dataset_with_two_metrics_names_its_columns_by_metric(wiki):
    (table,) = vocab.dataset_tables(wiki, category="dolar")
    assert table.columns == ("compra", "venta") and table.marked == "" and len(table.rows) == 5


def test_a_dimension_with_one_value_per_key_is_a_column_of_its_own(tmp_path):
    """The id of each food (`fdc_id`) does not split the metric columns: one row per food."""
    workspace = tmp_path / "nutrition"
    shutil.copytree(ROOT / "examples" / "nutrition" / "datasets", workspace / "datasets")
    (table,) = vocab.dataset_tables(open_wiki(workspace), category="legumes")
    assert table.columns == ("energy", "protein", "fibre", "iron", "fdc_id")
    assert dict(table.rows)["Lentils, cooked"] == ("116", "9.02", "7.9", "3.33", "172421")


def test_the_data_screen_shows_the_front_matter_keys_as_the_file_writes_them(tmp_path):
    workspace = tmp_path / "nutrition"
    shutil.copytree(ROOT / "examples" / "nutrition" / "datasets", workspace / "datasets")
    attributes = vocab.dataset_attributes(open_wiki(workspace), "legumes")
    assert attributes["category"] == "legumes" and attributes["key_languages"] == {"es": "alimento"}
    assert "categoria" not in attributes
    assert vocab.dataset_attributes(open_wiki(workspace), "../wiki_config") == {}


@pytest.mark.parametrize("written, shown", [
    ("0.0254", "0.0254"), ("1234567.891", "1234567.891"), ("9.50", "9.5"), ("10", "10"), ("100", "100"),
    ("1e-7", "0.0000001"), ("1e16", "10000000000000000"), ("-3.25", "-3.25"), ("NaN", ""),
])
def test_a_table_shows_the_value_of_the_file_without_rounding(tmp_path, written, shown):
    workspace = tmp_path / "oils"
    (workspace / "datasets").mkdir(parents=True)
    (workspace / "datasets" / "oils.md").write_text(
        "---\ntype: dataset\ncategory: oils\nformat: long\nas_of: 2027-01-01\nsource: test\n"
        f"key: food\nmetrics:\n  iron: mg\n---\n\n| food | iron |\n|---|---|\n| Paprika | {written} |\n",
        encoding="utf-8")
    (table,) = vocab.dataset_tables(open_wiki(workspace), category="oils")
    assert table.rows == (("Paprika", (shown,)),)


def test_an_unknown_key_or_category_has_no_table(wiki):
    assert vocab.dataset_tables(wiki, key="Banco Inexistente") == ()
    assert vocab.dataset_tables(wiki, category="../wiki_config") == ()
