"""The basis of a data table (`per: 100 g`) reaches the rows the model receives.

The answer «Leche entera: 113 mg de calcio por 100 g» over the rows of
`examples/nutricion/datasets/dairy.md` showed the «100» in red, as a figure without
support: the rows table did not carry the basis the file declares. No model, no network.
"""

from pathlib import Path

from domain.chat.dataset_tools import basis_of, format_rows_as_table
from domain.chat.preretrieval import rows_block
from domain.datasets.source import LocalMarkdownSource
from domain.verify.figures import UNSUPPORTED, check_figures

ROOT = Path(__file__).resolve().parents[2]
DAIRY = LocalMarkdownSource(ROOT / "examples" / "nutricion" / "datasets")
ANSWER = "La leche entera aporta 113 mg de calcio por 100 g (datasets/dairy.md)."


def _unsupported(answer: str, block: str) -> list[str]:
    report = check_figures(answer, [("datasets/dairy.md", block)], skip=(), tolerance=0.05)
    return [f.figure.text for f in report.findings if f.status == UNSUPPORTED]


def test_the_basis_of_a_food_table_is_the_setting_per():
    assert basis_of(DAIRY, "dairy") == "100 g"
    assert basis_of(DAIRY, "no_such_category") is None


def test_the_rows_injected_by_pre_retrieval_state_the_basis_and_authorise_it():
    rows = DAIRY.query("dairy")
    block, _, _ = rows_block("dairy", ["Leche entera"], rows, DAIRY)
    assert "Values per 100 g." in block
    assert _unsupported(ANSWER, block) == []


def test_without_the_basis_the_100_is_a_figure_without_support():
    rows = [r for r in DAIRY.query("dairy") if r.clave == "Leche entera"]
    assert _unsupported(ANSWER, format_rows_as_table("dairy", rows)) == ["100"]


def test_a_table_whose_file_declares_no_basis_is_unchanged():
    rows = DAIRY.query("dairy")[:1]
    assert format_rows_as_table("dairy", rows, None) == format_rows_as_table("dairy", rows)
    assert "Values per" not in format_rows_as_table("dairy", rows)
