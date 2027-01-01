"""«Run Wiki Lint & Repair» deletes no page: a page that no page links to is kept
and reported."""

from domain.lint.report import LintIssue, LintReport
from domain.repair.runner import repair_wiki
from domain.tools.db import get_connection
from domain.tools.wiki_fs import create_page
from services import chat, ingest
from services.wiki import open_wiki
from tests.helpers.fake_llm import FakeLLMClient

_BODY = "# Page\n\n" + "word " * 50


def _indexed(wiki, page: str) -> bool:
    with get_connection(wiki.db_path) as conn:
        return conn.execute(
            "SELECT id FROM documents WHERE path || filename = ?", (page,)
        ).fetchone() is not None


def _repair_wiki_of(wiki) -> list[str]:
    lines: list[str] = []
    # "[]": the model checks of the lint find nothing.
    ingest.lint_and_repair(wiki, FakeLLMClient(response_content="[]"), "fake", progress=lines.append)
    return lines


def test_a_page_saved_from_the_chat_survives_lint_and_repair(tmp_path):
    wiki = open_wiki(tmp_path / "w")
    chat.save_reviewed_page(wiki, "Calorias de la palta", _BODY)
    page = "/wiki/concepts/calorias-de-la-palta.md"

    lines = _repair_wiki_of(wiki)

    assert (wiki.path / page.lstrip("/")).exists()
    assert _indexed(wiki, page)
    assert any(line.startswith("  ⏭️ [orphan] skipped:") and page in line for line in lines)
    assert "🏁 1 issue(s): 0 fixed, 1 skipped, 0 failed" in lines


def test_a_page_without_links_that_the_ingestion_wrote_is_kept(tmp_path):
    wiki = open_wiki(tmp_path / "w")
    # The ingestion writes its concept pages with `create_page`, with the source.
    create_page(wiki.db_path, wiki.path, "/wiki/concepts/", "uva", "UVA", _BODY, [],
                sources=["a.pdf"])

    lines = _repair_wiki_of(wiki)

    assert (wiki.path / "wiki" / "concepts" / "uva.md").exists()
    assert _indexed(wiki, "/wiki/concepts/uva.md")
    assert any("[orphan]" in line and "/wiki/concepts/uva.md" in line for line in lines)


def test_a_data_gap_on_a_page_without_links_is_repaired(tmp_path):
    wiki = open_wiki(tmp_path / "w")
    create_page(wiki.db_path, wiki.path, "/wiki/concepts/", "uva", "UVA", _BODY, [])
    page = "/wiki/concepts/uva.md"
    # The order of the lint: the orphan finding comes before the data gap.
    report = LintReport(issues=[
        LintIssue(check="orphan", severity="warning", page=page, description="", suggestion=""),
        LintIssue(check="data_gap", severity="info", page=page, description="",
                  suggestion="Add a source", topic="inflation"),
    ])

    repairs = repair_wiki(report, wiki.db_path, wiki.path)

    assert [(r.check, r.action) for r in repairs.results] == [
        ("orphan", "skipped"), ("data_gap", "gap_noted")]
    assert "<!-- DATA_GAP: inflation -->" in (wiki.path / page.lstrip("/")).read_text(encoding="utf-8")
