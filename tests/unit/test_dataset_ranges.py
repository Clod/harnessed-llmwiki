"""The lowest and the highest value of a data table, computed by the code.

Asked for the rates of the banks, the model read the 40 rows of
`examples/finanzas-argentinas/datasets/plazo_fijo.md` and said that the highest one at 30 days
was 34.0 % (Banco Provincia). The table has 34.5 % (Banco Credicoop). No model, no network.
"""

from dataclasses import replace
from datetime import date
from pathlib import Path
from types import SimpleNamespace

from domain.chat.dataset_tools import format_rows_as_table, query_dataset, range_lines
from domain.chat.preretrieval import rows_block
from domain.datasets.source import LocalMarkdownSource
from domain.verify.figures import UNSUPPORTED, check_figures

WIKI = Path(__file__).resolve().parents[2] / "examples" / "finanzas-argentinas"
SOURCE = LocalMarkdownSource(WIKI / "datasets")
RATES = SOURCE.query("plazo_fijo")
AT_30_DAYS = "- TNA, plazo=30d: min 30.0 % (Brubank); max 34.5 % (Banco Credicoop)"


def test_each_term_gets_its_lowest_and_highest_rate():
    lines = range_lines(RATES)
    assert len(lines) == 5 and AT_30_DAYS in lines


def test_keys_with_the_same_value_are_all_named_and_one_key_gets_no_line():
    at_30 = [r for r in RATES if r.dims == {"plazo": "30d"}][:3]
    tied = [replace(r, valor=33.0) for r in at_30]
    names = ", ".join(r.clave for r in at_30)
    assert range_lines(tied) == [f"- TNA, plazo=30d: min 33.0 % ({names}); max 33.0 % ({names})"]
    assert range_lines(at_30[:1]) == []


def test_rows_of_two_dates_are_not_compared_with_each_other():
    at_30 = [r for r in RATES if r.dims == {"plazo": "30d"}][:2]
    older = [replace(r, as_of=date(2026, 1, 2), valor=90.0) for r in at_30]
    lines = range_lines(at_30 + older)
    assert len(lines) == 2 and "2026-01-02: min 90.0" in lines[1] and "90.0" not in lines[0]


def test_the_tool_returns_the_ranges_after_the_table_only_for_the_whole_category():
    ctx = SimpleNamespace(deps=str(WIKI / ".llmwiki" / "index.db"))
    assert AT_30_DAYS in query_dataset(ctx, "plazo_fijo").split("|")[-1]
    assert "max" not in query_dataset(ctx, "plazo_fijo", clave="Brubank")


def test_the_rows_of_the_named_keys_carry_no_range():
    block, _, _ = rows_block("plazo_fijo", ["Brubank", "Banco Nación"], RATES, SOURCE)
    assert "max" not in block


def test_the_ranges_authorise_no_figure_that_the_table_does_not_hold():
    def unsupported(ranges: bool) -> list[str]:
        table = format_rows_as_table("plazo_fijo", RATES, ranges=ranges)
        report = check_figures("Paga 34,5 % a 30 días y 41 % a 45 días.",
                               [("datasets/plazo_fijo.md", table)], skip=(), tolerance=0)
        return [f.figure.text for f in report.findings if f.status == UNSUPPORTED]

    assert unsupported(True) == unsupported(False) == ["41", "45"]
