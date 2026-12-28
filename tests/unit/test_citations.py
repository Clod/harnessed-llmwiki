"""Citation marks (`domain/chat/citations.py`): numbering of the context, reading of the
marks, the state of each sentence with and without the sentence verifier."""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

import pytest

from domain.chat.citations import (
    anchor,
    check_citations,
    cite_sentences,
    excerpt,
    number_blocks,
    prompt_sentences,
    read_marks,
    with_verification,
)
from domain.chat.preretrieval import _labelled, _page_text, context_passage
from domain.verify import ContextPassage, FakeVerifier, verify_answer
from domain.verify.models import Fragment

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"
TOLERANCE = 0.005


def _page_of(block: str) -> str:
    return context_passage(block).page


def _fragment(number: int, page: str, text: str) -> Fragment:
    return Fragment(number, page, text, text)


NINE = tuple(_fragment(n, f"p{n}.md", f"Texto del fragmento {n}.") for n in range(1, 10))


def _cited(raw: str, fragments=NINE):
    clean, groups = read_marks(raw, fragments)
    return clean, cite_sentences(clean, groups, len(fragments))


# --- marks read from the text of the model ----------------------------------

@pytest.mark.parametrize("raw, clean, sentences", [
    ("Mínimo de 180 días. [P3] Se ajusta por UVA [P1][P2].",
     "Mínimo de 180 días. Se ajusta por UVA.",
     [((3,), (), ()), ((1, 2), (), ())]),
    ("Primera frase sin marca. Segunda frase con marca. [P2]",
     "Primera frase sin marca. Segunda frase con marca.",
     [((), (), (2,)), ((2,), (), ())]),
    ("- [P4] Un monto mínimo de $ 1.500", "- Un monto mínimo de $ 1.500", [((4,), (), ())]),
    ("1. Ser mayor de edad. [p5, P6]", "1. Ser mayor de edad.", [((5, 6), (), ())]),
    ("| Galicia | 33 % | [P7]", "| Galicia | 33 % |", [((7,), (), ())]),
    ("Vale 35 % [P2-P4] y no más que eso [P99].", "Vale 35 % y no más que eso.",
     [((2, 3, 4), (99,), ())]),
    ("Ver [P3](x.md) como enlace normal acá.", "Ver [P3](x.md) como enlace normal acá.",
     [((), (), ())]),
    ("## Tasa [P2]", "## Tasa", []),
    # The name of a document after the full stop: the mark is of the sentence before it.
    ("Causa intoxicación en menores de 6 años. (ods-iron.md) [P4]",
     "Causa intoxicación en menores de 6 años. (ods-iron.md)", [((4,), (), ())]),
    ("El hada ayuda a la niña. [/wiki/concepts/hada.md][P6] Convierte un zapallo. [P7]",
     "El hada ayuda a la niña. [/wiki/concepts/hada.md] Convierte un zapallo.",
     [((6,), (), ()), ((7,), (), ())]),
    ("- Pierde el zapato en el baile. (La Cenicienta.pdf; `baile.md`) [P2]",
     "- Pierde el zapato en el baile. (La Cenicienta.pdf; `baile.md`)", [((2,), (), ())]),
    ("Un párrafo sin marca propia.\n\n(ods-iron.md) [P4]", "Un párrafo sin marca propia.\n\n(ods-iron.md)",
     [((), (), ()), ((4,), (), ())]),
    ("Es una enfermedad rara. (El hierro de origen vegetal se absorbe mucho peor según ods-iron.md) [P4]",
     "Es una enfermedad rara. (El hierro de origen vegetal se absorbe mucho peor según ods-iron.md)",
     [((), (), (4,)), ((4,), (), ())]),
])
def test_the_marks_are_removed_and_given_to_the_sentences(raw, clean, sentences):
    text, cited = _cited(raw)
    assert text == clean
    assert [(c.numbers, c.invalid, c.inherited) for c in cited] == sentences
    assert all(text[c.start:c.end] == c.text for c in cited)


def test_the_mark_of_a_heading_does_not_pass_to_the_sentence_before_it():
    _text, cited = _cited("Una oración anterior sin marca.\n\n## Tasa [P2]")
    assert [(c.numbers, c.inherited) for c in cited] == [((), ())]


PROMPT = """## Advertencia
Cuando la respuesta trate de un suplemento, terminala con:
«Esta información no reemplaza el consejo de un
profesional de la salud.» El plazo mínimo es de 180 días."""


@pytest.mark.parametrize("raw, fixed", [
    ("Esta información no reemplaza el consejo de un profesional de la salud.", True),
    ("**Esta información no reemplaza el consejo de un profesional de la salud**", True),
    ("Esta información no reemplaza el consejo de un profesional.", True),      # part of it, whole words
    ("Esta información no reemplaza el consejo de un amigo.", False),
    ("El plazo mínimo es de 180 días.", False),                                 # a figure is a datum
    ("Esta información no reemplaza el consejo de un profesional de la salud. [P2]", False),
])
def test_the_sentence_that_the_prompt_of_the_wiki_asks_for(raw, fixed):
    _text, cited = _cited(raw)
    assert bool(prompt_sentences(cited, PROMPT)) is fixed
    assert prompt_sentences(cited, "") == ()


NAMED = (_fragment(1, "Caperucita Roja.pdf", "La niña llevaba una torta."),
         _fragment(2, "/wiki/concepts/bonos.md", "Los bonos pagan cupones."))


@pytest.mark.parametrize("raw, clean, numbers", [
    ("Según el fragmento [P1] y el [P2], llevaba una torta. [P1]",
     "Según el fragmento (Caperucita Roja.pdf) y el (bonos.md), llevaba una torta.",
     [(1, 2)]),
    ("No hay un final para la reina. [P1] y [P2] tampoco lo tratan.",
     "No hay un final para la reina. (Caperucita Roja.pdf, bonos.md) tampoco lo tratan.",
     [(), (1, 2)]),
    ("Cierra con su castigo [P2] y termina en un final cruel [P1].",
     "Cierra con su castigo y termina en un final cruel.",
     [(2, 1)]),
])
def test_a_mark_used_as_a_word_becomes_the_name_of_the_document(raw, clean, numbers):
    text, cited = _cited(raw, NAMED)
    assert text == clean
    assert [c.numbers for c in cited] == numbers


# --- states without the sentence verifier -----------------------------------

def _states(raw: str, *, tools: bool = False, authorised=(), fragments=NINE):
    _clean, cited = _cited(raw, fragments)
    return check_citations(cited, fragments, authorised, tools, TOLERANCE).citations


@pytest.mark.parametrize("raw, states", [
    ("**Actores que intervienen en esto:**", []),
    ("El plazo mínimo es de 90 días, así:", ["uncited"]),
    ("Los documentos no traen tasas vigentes. [P0]", ["notice"]),
    ("Rinde 40 % anual en promedio. [P0]", ["uncited"]),
    ("Rinde 40 % anual. [P0]", ["uncited"]),
])
def test_the_state_of_a_lead_in_and_of_a_notice(raw, states):
    assert [c.state for c in _states(raw)] == states


@pytest.mark.parametrize("raw", [
    "Rinde 40 % anual en promedio. [P0]",
    "Rinde 40 % anual. [P0]",
])
def test_a_tool_in_the_turn_does_not_excuse_a_refused_notice(raw):
    assert [c.state for c in _states(raw, tools=True)] == ["uncited"]


def test_a_notice_may_repeat_a_figure_that_the_user_wrote():
    authorised = [("pregunta", "¿Cuánto rindió en 2024?")]
    assert [c.state for c in _states("No hay datos del año 2024. [P0]", authorised=authorised)] == ["notice"]


def test_p0_next_to_another_mark_counts_for_nothing():
    [citation] = _states("No hay más datos sobre este fondo. [P0][P2]")
    assert (citation.state, citation.numbers) == ("valid", (2,))


FIGURES = (_fragment(1, "uva.md", "El plazo mínimo es de 180 días."),
           _fragment(2, "tradicional.md", "El plazo mínimo es de 30 días."))


def test_a_valid_mark_has_its_figures_in_the_cited_fragment():
    [citation] = _states("El plazo mínimo es de 180 días. [P1]", fragments=FIGURES)
    assert (citation.state, citation.numbers, citation.missing) == ("valid", (1,), ())


def test_a_figure_that_is_in_another_fragment_makes_the_citation_doubtful():
    [citation] = _states("El plazo mínimo es de 30 días. [P1]", fragments=FIGURES)
    assert (citation.state, citation.numbers, citation.missing) == ("doubtful", (1,), ("30",))


def test_a_figure_that_the_user_wrote_is_valid():
    [citation] = _states("El plazo mínimo es de 30 días. [P1]", fragments=FIGURES,
                         authorised=[("pregunta", "¿Sirve a 30 días?")])
    assert citation.state == "valid"


def test_a_mark_that_names_no_fragment_is_doubtful():
    [citation] = _states("El plazo mínimo es de 180 días. [P9]", fragments=FIGURES)
    assert (citation.state, citation.numbers, citation.invalid) == ("doubtful", (), (9,))


def test_a_sentence_without_a_mark_is_uncited_or_comes_from_a_tool():
    raw = "El plazo mínimo es de 180 días."
    assert [c.state for c in _states(raw, fragments=FIGURES)] == ["uncited"]
    assert [c.state for c in _states(raw, fragments=FIGURES, tools=True)] == ["tool"]


def test_an_inherited_mark_counts_only_when_the_fragment_has_the_figures():
    raw = "Se pide un plazo de 180 días. Se ajusta por inflación cada mes. [P1]"
    assert [c.state for c in _states(raw, fragments=FIGURES)] == ["inherited", "valid"]
    raw = "Se pide un plazo de 90 días. Se ajusta por inflación cada mes. [P1]"
    assert [c.state for c in _states(raw, fragments=FIGURES)] == ["uncited", "valid"]


@pytest.mark.parametrize("raw", [
    "- Un ítem sin marca alguna\n- Otro ítem con su marca [P1]",
    "| Banco Nación paga mensual |\n| Banco Galicia paga anual | [P1]",
])
def test_a_mark_is_not_inherited_between_list_items_or_table_rows(raw):
    _clean, cited = _cited(raw)
    assert [c.inherited for c in cited] == [(), ()]


# --- numbering --------------------------------------------------------------

def _unnumbered(text: str) -> str:
    return re.sub(r"^\[P\d+\]\n", "", text, flags=re.M)


def _index_blocks(wiki: Path) -> list[str]:
    """Every fragment of the shipped index, as `_format_hits` injects it."""
    uri = f"file:{wiki / '.llmwiki' / 'index.db'}?mode=ro&immutable=1"
    conn = sqlite3.connect(uri, uri=True)
    try:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT dc.content, d.path, d.filename FROM document_chunks dc "
            "JOIN documents d ON dc.document_id = d.id ORDER BY d.relative_path, dc.chunk_index"
        ).fetchall()
    finally:
        conn.close()
    return [block for _row, block in _labelled([dict(row) for row in rows])]


def _page_blocks(wiki: Path) -> list[str]:
    return [f"[/{path.relative_to(wiki).as_posix()}]\n{_page_text(path.read_text(encoding='utf-8'))}"
            for path in sorted((wiki / "wiki").rglob("*.md"))]


def _dataset_blocks(wiki: Path) -> list[str]:
    return [f"[datasets/{path.name}]\n{path.read_text(encoding='utf-8')}"
            for path in sorted((wiki / "datasets").glob("*.md"))]


WIKIS = sorted(p for p in EXAMPLES.iterdir() if p.is_dir())


@pytest.mark.parametrize("wiki", WIKIS, ids=lambda p: p.name)
def test_the_numbering_loses_no_character(wiki):
    pages, chunks = _page_blocks(wiki), _index_blocks(wiki)
    assert pages and chunks
    blocks = [*pages, *chunks, *_dataset_blocks(wiki)]
    for block in blocks:
        text, fragments = number_blocks([block], _page_of)
        assert _unnumbered(text) == block
        assert [f.number for f in fragments] == list(range(1, len(fragments) + 1))
    text, fragments = number_blocks(blocks, _page_of)
    assert _unnumbered(text) == "\n\n".join(blocks)
    numbers = list(range(1, len(fragments) + 1))
    assert [f.number for f in fragments] == numbers
    assert [int(n) for n in re.findall(r"^\[P(\d+)\]$", text, flags=re.M)] == numbers


def test_a_heading_stays_with_the_paragraph_that_follows_it():
    block = "[x.md]\n## Plazo\n\nTiene un mínimo de 180 días."
    text, [fragment] = number_blocks([block], _page_of, limit=10)
    assert text == "[x.md]\n[P1]\n## Plazo\n\nTiene un mínimo de 180 días."
    assert fragment.page == "x.md"
    assert fragment.text == fragment.premise == "## Plazo\n\nTiene un mínimo de 180 días."


def test_an_image_description_is_a_fragment_of_its_own():
    image = "<!-- image-description: f.png -->\n> Un gráfico de tasas.\n<!-- /image-description -->"
    _text, fragments = number_blocks([f"[x.pdf]\nAntes del gráfico.\n\n{image}\n\nDespués del gráfico."], _page_of)
    assert [f.text for f in fragments] == ["Antes del gráfico.", image, "Después del gráfico."]


def test_the_premise_has_the_heading_when_the_fragment_does_not_start_with_one():
    block = "[x.md]\n## Plazo\n\nUn primer párrafo.\n\nUn segundo párrafo."
    _text, fragments = number_blocks([block], _page_of, limit=30)
    assert [(f.text, f.premise) for f in fragments] == [
        ("## Plazo\n\nUn primer párrafo.", "## Plazo\n\nUn primer párrafo."),
        ("Un segundo párrafo.", "## Plazo\nUn segundo párrafo."),
    ]


# --- after the sentence verifier --------------------------------------------

def _rejected(report, clean, fragments):
    """`report` after a verifier that rejects every pair."""
    context = [ContextPassage(f.page, f.premise) for f in fragments]
    result = verify_answer(clean, context, FakeVerifier(lambda passage, sentence: 0.0),
                           cited=report.cited, fragments=fragments)
    return with_verification(report, result.sentences, TOLERANCE)


@pytest.mark.parametrize("raw, tools, before, after", [
    ("El plazo mínimo es de 180 días. [P1]", False, "valid", "unconfirmed"),
    ("Se ajusta por inflación cada mes. Se renueva al vencer el plazo. [P1]", False, "inherited",
     "unconfirmed"),
    ("El plazo mínimo es de 180 días.", True, "tool", "unconfirmed"),
    ("El plazo mínimo es de 30 días. [P1]", False, "doubtful", "unsupported"),
    ("El plazo mínimo es de 180 días.", False, "uncited", "unsupported"),
    ("Los documentos no traen tasas vigentes. [P0]", False, "notice", "notice"),
    ("Rinde 40 % anual en promedio. [P0]", True, "uncited", "unsupported"),
])
def test_the_state_after_a_verifier_that_rejects_everything(raw, tools, before, after):
    clean, cited = _cited(raw, FIGURES)
    report = check_citations(cited, FIGURES, (), tools, TOLERANCE)
    assert report.citations[0].state == before
    assert _rejected(report, clean, FIGURES).citations[0].state == after


def test_a_sentence_that_the_verifier_did_not_check_keeps_its_state():
    _clean, cited = _cited("El plazo mínimo es de 180 días. [P1]", FIGURES)
    report = check_citations(cited, FIGURES, (), False, TOLERANCE)
    assert with_verification(report, [], TOLERANCE) == report


@pytest.mark.parametrize("raw, state, missing", [
    ("El plazo mínimo es de 180 días. [P1]", "supported", ()),
    ("El plazo mínimo es de 90 días. [P1]", "doubtful", ("90",)),
])
def test_supported_asks_for_the_verifier_and_the_figures(raw, state, missing):
    clean, cited = _cited(raw, FIGURES)
    report = check_citations(cited, FIGURES, (), False, TOLERANCE)
    context = [ContextPassage(f.page, f.premise) for f in FIGURES]
    result = verify_answer(clean, context, FakeVerifier(lambda passage, sentence: 1.0),
                           cited=report.cited, fragments=FIGURES)
    [citation] = with_verification(report, result.sentences, TOLERANCE).citations
    assert (citation.state, citation.numbers, citation.missing) == (state, (1,), missing)
    assert report.pages() == ["uva.md"]


# --- anchor -----------------------------------------------------------------

def test_anchor_finds_each_sentence_after_a_text_added_before_it():
    _clean, cited = _cited("Una primera oración corta. [P1] Otra oración que se quita. [P2]")
    answer = "Aviso agregado por el código.\n\nUna primera oración corta."
    [moved] = anchor(cited, answer)
    assert answer[moved.start:moved.end] == moved.text == "Una primera oración corta."
    assert moved.numbers == (1,)


# --- the text of the tooltip --------------------------------------------------

@pytest.mark.parametrize("fragment, sentence, shown", [
    ("## Título\n\nPrimera **frase** del texto. El plazo mínimo es de 180 días.", "Dura 180 días.",
     "El plazo mínimo es de 180 días."),
    ("| plazo | tasa |\n|---|---|\n| 30 días | 33 % |\n| 60 días | 35 % |", "A 60 días paga 35 %.", "60 días ; 35 %"),
    ("Primera frase del texto. Otra frase distinta.", "Nada en común.", "Primera frase del texto."),
    ("## Solo un título", "Algo.", "Solo un título"),
])
def test_the_excerpt_of_a_fragment(fragment, sentence, shown):
    assert excerpt(fragment, sentence, 200) == shown
