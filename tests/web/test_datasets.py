"""The Data screen: the data files of the wiki and the content of one of them, on the `tales` wiki
with the data files of the `finanzas-argentinas` demo copied in."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from tests.web.conftest import WIKI_ID

URL = f"/w/{WIKI_ID}/data"
DEMO_DATASETS = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "wikis" / "finanzas-argentinas" / "datasets"
DEMO_FILES = ("acciones", "caucion", "dolar", "fci_money_market", "plazo_fijo")


@pytest.fixture
def data_wiki(wiki):
    shutil.copytree(DEMO_DATASETS, wiki.path / "datasets")
    return wiki


def test_the_tab_is_in_the_nav_after_vocabulary_with_its_spanish_label(client, data_wiki):
    html = client.get(URL).text
    assert f'href="{URL}" aria-current="page"' in html and ">Datos</a>" in html
    assert html.index(f'href="/w/{WIKI_ID}/vocabulary"') < html.index(f'href="{URL}"') < html.index(f'href="/w/{WIKI_ID}/history"')


def test_the_tab_appears_on_the_other_screens_too(client, data_wiki):
    html = client.get(f"/w/{WIKI_ID}/vocabulary").text
    assert f'href="{URL}"' in html and ">Datos</a>" in html


def test_the_screen_lists_the_data_files_of_the_demo(client, data_wiki):
    response = client.get(URL)
    assert response.status_code == 200
    html = response.text
    assert "Archivos de datos · 5" in html
    for name in DEMO_FILES:
        assert f'href="{URL}?category={name}"' in html and f">{name}.md</a>" in html


def test_without_a_choice_the_first_file_is_shown(client, data_wiki):
    html = client.get(URL).text
    assert f'href="{URL}?category=acciones" aria-current="page"' in html
    assert '<h2 id="data-file-title" class="mono">datasets/acciones.md</h2>' in html


def test_a_chosen_file_shows_its_front_matter_and_its_table(client, data_wiki):
    html = client.get(URL, params={"category": "dolar"}).text
    assert '<h2 id="data-file-title" class="mono">datasets/dolar.md</h2>' in html
    for name, value in (("categoria", "dolar"), ("clave", "tipo"), ("metricas", "compra: ARS, venta: ARS"),
                        ("as_of", "2026-06-25"), ("fuente", "ambito.com")):
        assert f"<dt>{name}</dt><dd>{value}</dd>" in html
    assert '<section class="dataset-table" aria-label="dolar">' in html
    assert '<th scope="row">Blue</th><td class="num">1220</td><td class="num">1240</td>' in html


def test_a_matrix_file_shows_one_column_per_term(client, data_wiki):
    html = client.get(URL, params={"category": "plazo_fijo"}).text
    assert "<dt>plazos_dias</dt><dd>30, 60, 90, 180, 365</dd>" in html
    assert '<section class="dataset-table" aria-label="plazo_fijo">' in html and "<tbody>" in html


def test_an_unknown_file_is_a_404(client, data_wiki):
    assert client.get(URL, params={"category": "nada"}).status_code == 404
    assert client.get(URL, params={"category": "../wiki_config"}).status_code == 404


def test_a_wiki_without_datasets_shows_the_empty_state(client, wiki):
    response = client.get(URL)
    assert response.status_code == 200
    assert "Archivos de datos · 0" in response.text
    assert "Esta wiki no tiene archivos de datos." in response.text
    assert '<section class="dataset-table"' not in response.text


def test_the_screen_in_english(en_client, data_wiki):
    html = en_client.get(URL).text
    assert ">Data</a>" in html and "Data files · 5" in html


def test_the_screen_writes_nothing(client, data_wiki):
    before = {p: p.read_bytes() for p in (data_wiki.path / "datasets").iterdir()}
    client.get(URL, params={"category": "caucion"})
    assert {p: p.read_bytes() for p in (data_wiki.path / "datasets").iterdir()} == before
    assert client.post(URL).status_code == 405


# ── files that are not valid, or only in part ─────────────────────────────────

HEAD = "---\ntype: dataset\ncategoria: {name}\nformato: largo\nclave: food\nmetricas: {{iron: mg}}\nas_of: {as_of}\nfuente: usda\n---\n\n"


def _write(wiki, name: str, text: str) -> None:
    (wiki.path / "datasets" / f"{name}.md").write_text(text, encoding="utf-8")


def test_a_file_that_is_not_valid_is_listed_with_its_reason(client, data_wiki):
    _write(data_wiki, "oils", HEAD.format(name="oils", as_of="april 2018") + "| food | iron |\n|---|---|\n| Olive | 1 |\n")
    html = client.get(URL).text
    assert "Archivos de datos · 6" in html
    assert f'href="{URL}?category=oils"' in html and "no válido" in html
    response = client.get(URL, params={"category": "oils"})
    assert response.status_code == 200
    assert "fecha no válida «april 2018»" in response.text
    assert '<section class="dataset-table"' not in response.text


def test_a_file_without_the_dataset_type_is_listed(client, data_wiki):
    _write(data_wiki, "notes", "| food | iron |\n|---|---|\n| Olive | 1 |\n")
    html = client.get(URL, params={"category": "notes"}).text
    assert "no válido" in html and "type: dataset" in html


def test_a_file_with_some_rows_left_out_says_which(client, data_wiki):
    _write(data_wiki, "oils", HEAD.format(name="oils", as_of="2026-01-01")
           + "| food | iron |\n|---|---|\n| Olive | 0.5 |\n| Corn | 3% |\n| Soy |\n")
    html = client.get(URL, params={"category": "oils"}).text
    assert '<th scope="row">Olive</th>' in html and "incompleto" in html
    assert "«3%»" in html and "Corn" in html and "Soy" in html


def test_a_data_screen_with_only_an_invalid_file_does_not_say_it_has_none(client, wiki):
    (wiki.path / "datasets").mkdir()
    _write(wiki, "oils", HEAD.format(name="oils", as_of="april 2018") + "| food | iron |\n|---|---|\n| Olive | 1 |\n")
    html = client.get(URL).text
    assert "Esta wiki no tiene archivos de datos." not in html and "fecha no válida" in html
