"""scripts/evaluate_search.py: its questions file, how it matches a fragment, and the fusion it
compares with the alternation. The measurement itself needs the embedding model; it is not run
here."""

import importlib.util
import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def script():
    spec = importlib.util.spec_from_file_location("evaluate_search_under_test",
                                                  REPO_ROOT / "scripts" / "evaluate_search.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _row(path: str, filename: str, chunk_index: int = 0, content: str = "") -> dict:
    return {"path": path, "filename": filename, "chunk_index": chunk_index, "content": content}


def test_every_question_names_an_example_wiki_a_scope_and_what_answers_it(script):
    questions = script.load_questions()
    assert len([q for q in questions if q["scope"] == "sources"]) == 22
    assert len([q for q in questions if q["scope"] == "wiki"]) == 22
    for question in questions:
        assert (REPO_ROOT / "examples" / question["wiki"]).is_dir()
        if question["scope"] == "wiki":
            assert question["pages"] and all("/" in page for page in question["pages"])
        else:
            assert question["scope"] == "sources"
            re.compile(question["source"])
            re.compile(question["text"])


def test_a_fragment_answers_by_its_page_or_by_its_document_and_text(script):
    page = {"scope": "wiki", "pages": ["concepts/aforo"]}
    assert script.answers(page, _row("/wiki/concepts/", "aforo.md"))
    assert not script.answers(page, _row("/wiki/concepts/", "aforo-2.md"))
    source = {"scope": "sources", "source": "Blanca", "text": "ataúd de vidrio"}
    assert script.answers(source, _row("/", "Blancanieves.pdf", content="un ATAÚD DE VIDRIO"))
    assert not script.answers(source, _row("/", "Cenicienta.pdf", content="un ataúd de vidrio"))
    assert script.position(source, [_row("/", "Blancanieves.pdf", 1, "nada"),
                                    _row("/", "Blancanieves.pdf", 2, "ataúd de vidrio")]) == 2


def test_the_fusion_sums_one_over_sixty_plus_the_position_in_each_list(script):
    a, b, c, d = (_row("/", name) for name in "abcd")
    # c: 1/63 + 1/62 beats a: 1/61 alone; a and b tie, and a was read first.
    assert script.reciprocal_rank_fusion([a, d, c], [b, c]) == [c, a, b, d]
