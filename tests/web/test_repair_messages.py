"""The console line of «Run Wiki Lint & Repair» for a page that no page links to."""

from domain.tools.wiki_fs import create_page
from services import ingest
from services.wiki import open_wiki
from tests.helpers.fake_llm import FakeLLMClient
from web.i18n import translate_message, use_language

_BODY = "# Page\n\n" + "word " * 50


def test_the_console_line_is_in_the_interface_language(tmp_path):
    wiki = open_wiki(tmp_path / "w")
    create_page(wiki.db_path, wiki.path, "/wiki/concepts/", "uva", "UVA", _BODY, [])
    lines: list[str] = []

    # "[]": the model checks of the lint find nothing.
    ingest.lint_and_repair(wiki, FakeLLMClient(response_content="[]"), "fake", progress=lines.append)
    line = next(line for line in lines if "[orphan]" in line)

    with use_language("es"):
        assert translate_message(line) == (
            "  ⏭️ [orphan] skipped: Se conserva /wiki/concepts/uva.md: ninguna otra página la "
            "enlaza. Enlazala desde otra página, o borrala en la pestaña Leer."
        )
