"""Citation marks on the screen (`[pre_retrieval] citation_marks`): the numbers after each
sentence, the two colours of the sentence verifier and the line under the answer. The
agents and the verifier are simulated; no model runs."""

from __future__ import annotations

import html
import re
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from domain.chat import citations
from domain.chat.citations import Citation, CitationReport
from domain.chat.config import load_config
from domain.tools.wiki_fs import create_page
from domain.verify import FakeVerifier
from domain.verify.models import CitedSentence, Fragment
from tests.web.conftest import SPANISH, WIKI_ID, fake_agents
from tests.web.test_chat import drafts, stream  # noqa: F401 — drafts is a fixture
from web.app import create_app
from web.render import FIGURE_CLASS, NO_SUPPORT_CLASS, UNCONFIRMED_CLASS, citation_chips, render_marked

QUESTION = "What happened to Cinderella and her glass slipper?"
SUPPORTED = "Cinderella lost a glass slipper at the royal ball."
UNCONFIRMED = "The prince married a mermaid in Atlantis."
ORPHAN = "A dragon ate 7.777 sheep yesterday."
ROW = "| Wolf | Drowned forever |"
ANSWER = f"{SUPPORTED} [P1] {UNCONFIRMED} [P1]\n\n- {ORPHAN}\n\n| name | fate |\n|---|---|\n{ROW}"

VALID_TIP = "Cita válida: el fragmento existe y tiene las cifras. No prueba que diga lo mismo"
UNKNOWN_TIP = "Cita dudosa: el modelo citó un fragmento que no existe"


# ── The numbers, without a server ────────────────────────────────────────────

def report_of(text: str, *sentences, fragments=()) -> CitationReport:
    """A report over `text`: `sentences` are `(sentence, state, numbers, extra fields)`."""
    found = []
    for sentence, state, numbers, *extra in sentences:
        start = text.index(sentence)
        found.append(Citation(start, start + len(sentence), state, numbers, **(extra[0] if extra else {})))
    fragments = fragments or tuple(Fragment(n, "/wiki/concepts/a.md", f"Fragment {n}.", f"Fragment {n}.")
                                   for n in range(1, 10))
    return CitationReport(tuple(found), (), fragments)


def render(text: str, report: CitationReport, pages=("concepts/a",), marks=()) -> str:
    return render_marked("w", text, list(marks), set(pages), chips=citation_chips("w", report, set(pages)))


def sups(rendered: str) -> list[tuple[str, str]]:
    """The `(class, visible text)` of each number."""
    return [(css, re.sub(r"<[^>]+>", "", inner))
            for css, inner in re.findall(r'<sup class="([^"]+)">(.*?)</sup>', rendered, re.S)]


def test_a_number_follows_its_sentence_in_a_paragraph_and_in_a_list_item():
    text = "Primera oración válida. Otra más larga acá.\n\n- Un ítem de la lista."
    out = render(text, report_of(text, ("Primera oración válida.", citations.VALID, (4,)),
                                 ("Un ítem de la lista.", citations.VALID, (2,))))
    assert re.search(r"Primera oración válida\.<sup[^>]*><a [^>]*>1</a></sup> Otra más larga acá\.</p>", out)
    assert re.search(r"<li>Un ítem de la lista\.<sup[^>]*><a [^>]*>2</a></sup></li>", out)


def test_the_number_of_a_table_row_goes_at_the_end_of_its_last_cell():
    text = "| banco | tasa |\n|---|---|\n| Galicia | 32,5 % |\n| Nación | 30 % |"
    row = "| Galicia | 32,5 % |"
    out = render(text, report_of(text, (row, citations.VALID, (1,))))
    assert re.search(r"<td>32,5 %<sup[^>]*><a [^>]*>1</a></sup></td>\s*</tr>", out)
    assert out.count("<tr>") == 3 and out.count("<td>") == 4


def test_the_tooltip_escapes_the_text_of_the_document():
    raw = 'He said "no" & left <script>alert(1)</script> it\'s \ue000 \ue001 \uf0b7 bullet'
    fragments = (Fragment(1, "/wiki/concepts/a.md", raw, raw),)
    text = "Una oración citada acá."
    out = render(text, report_of(text, (text, citations.VALID, (1,)), fragments=fragments))
    # The private-use characters of a PDF reach the tooltip as they are.
    assert f'title="{html.escape(f"{VALID_TIP}: {raw}", quote=True)}"' in out
    assert "&quot;no&quot; &amp; left &lt;script&gt;" in out and "<script>" not in out
    assert "<mark" not in out


def test_the_tooltip_holds_200_characters_of_the_fragment_at_most():
    long = "a" * 199 + "bZZZ"
    fragments = (Fragment(1, "/wiki/concepts/a.md", long, long),)
    text = "Una oración citada acá."
    out = render(text, report_of(text, (text, citations.VALID, (1,)), fragments=fragments))
    assert f': {"a" * 199}b…"' in out and "Z" not in out


def test_the_tooltip_shows_the_sentence_of_the_fragment_most_like_the_cited_one():
    raw = ("## Características clave\n- Cerca del **30 %** de los hombres no consume suficiente calcio.\n"
           "- Cerca del **60 %** de las mujeres no consume suficiente calcio ([dga.md](dga.md)).")
    fragments = (Fragment(1, "/wiki/concepts/a.md", raw, raw),)
    text = "El 60 % de las mujeres consume poco calcio."
    report = report_of(text, (text, citations.VALID, (1,)), fragments=fragments)
    report = replace(report, cited=(CitedSentence(0, len(text), text, (1,)),))
    out = render(text, report)
    assert f'title="{VALID_TIP}: Cerca del 60 % de las mujeres no consume suficiente calcio (dga.md)."' in out


def test_the_numbers_are_those_of_appearance_and_each_fragment_has_its_link():
    fragments = (Fragment(3, "/wiki/concepts/a.md", "tres", "tres"),
                 Fragment(5, "Caperucita Roja.pdf", "cinco", "cinco"),
                 Fragment(7, "datasets/bonos.md", "siete", "siete"),
                 Fragment(8, "/wiki/concepts/gone.md", "ocho", "ocho"))
    text = "Primera oración citada. Segunda oración citada."
    out = render(text, report_of(text, ("Primera oración citada.", citations.VALID, (7, 3)),
                                 ("Segunda oración citada.", citations.VALID, (5, 7, 8)), fragments=fragments))
    assert [label for _, label in sups(out)] == ["1", "2", "3", "1", "4"]
    assert '<a href="/w/w/pages/concepts/a" title=' in out
    assert '<a href="/w/w/view/Caperucita%20Roja.pdf" target="_blank" rel="noopener" title=' in out
    assert re.search(r'<sup class="cite"><span title="[^"]*siete">1</span></sup>', out)     # a dataset: no link
    assert re.search(r'<sup class="cite"><span title="[^"]*ocho">4</span></sup>', out)      # a page that is gone


@pytest.mark.parametrize("state, numbers, extra, shown, tip", [
    (citations.VALID, (1,), {}, [("cite", "1")], VALID_TIP),
    (citations.DOUBTFUL, (1,), {"missing": ("90", "30 %")}, [("cite doubtful", "1?")],
     "Cita dudosa: el fragmento citado no tiene 90, 30 %"),
    (citations.DOUBTFUL, (), {"invalid": (99,)}, [("cite doubtful", "?")], UNKNOWN_TIP),
    (citations.UNCITED, (), {}, [("cite", "sin cita")], "Sin cita: el modelo no dijo de dónde sale esta oración"),
    (citations.NOTICE, (), {}, [("cite", "aviso")],
     "Aviso del modelo: dice que los textos no traen este dato. El código no puede comprobarlo"),
    (citations.SUPPORTED, (1,), {}, [("cite", "1")], "Respaldada: el verificador juzga que el fragmento dice lo mismo"),
    (citations.SUPPORTED, (1,), {"corrected": True}, [("cite", "1")],
     "Respaldada por este fragmento; el modelo había citado otro"),
    (citations.UNCONFIRMED, (1,), {}, [("cite doubtful", "1?")],
     "El verificador no confirma que el fragmento diga esto"),
    (citations.UNSUPPORTED, (1,), {"missing": ("90",)}, [("cite doubtful", "1?")],
     "Al fragmento citado le falta 90, y ningún otro texto respalda la oración"),
    (citations.UNSUPPORTED, (), {}, [("cite", "sin cita")],
     "Sin cita, y ningún texto que recibió el modelo lo respalda"),
    (citations.UNSUPPORTED, (), {"invalid": (99,)}, [("cite doubtful", "?")],
     "El modelo citó un fragmento que no existe, y ningún texto que recibió respalda la oración"),
    (citations.INHERITED, (), {}, [], ""),
    (citations.TOOL, (), {}, [], ""),
    (citations.UNCONFIRMED, (), {}, [], ""),
])
def test_each_state_shows_its_number_and_its_tooltip(state, numbers, extra, shown, tip):
    text = "Una oración de la respuesta."
    out = render(text, report_of(text, (text, state, numbers, extra)))
    assert sups(out) == shown
    if shown:
        assert f'title="{html.escape(tip)}' in out


def test_an_orange_table_row_is_marked_cell_by_cell_with_a_red_figure_inside():
    text = "| banco | tasa |\n|---|---|\n| Galicia | 32,5 % |"
    row = "| Galicia | 32,5 % |"
    start, figure = text.index(row), text.index("32,5 %")
    marks = [(start, start + len(row), NO_SUPPORT_CLASS, None),
             (figure, figure + len("32,5 %"), FIGURE_CLASS, "sin dato")]
    out = render(text, report_of(text, (row, citations.UNSUPPORTED, ())), marks=marks)
    assert out.count(f'<mark class="{NO_SUPPORT_CLASS}"') == 2
    assert re.search(rf'<td><mark class="{NO_SUPPORT_CLASS}"[^>]*><mark class="{FIGURE_CLASS}"[^>]*>32,5 %</mark></mark>'
                     r'<sup class="cite">', out)
    assert out.count("<mark") == out.count("</mark>") == 3 and "<table>" in out


def test_without_numbers_the_html_is_that_of_render_marked():
    text = "Una oración \uf000 cualquiera.\ue008x"
    assert render_marked("w", text, [], set(), chips=[]) == render_marked("w", text, [], set())


# ── The chat ─────────────────────────────────────────────────────────────────

def client_for(settings, answer, *, verifier=None, marks=True) -> TestClient:
    agents = fake_agents(answer)
    agents.config.citation_marks = marks
    app = create_app(settings, agents_factory=lambda wiki: agents, verifier=verifier or FakeVerifier())
    return TestClient(app, cookies=SPANISH)


def ask(client, verify=True):
    response = client.post(f"/w/{WIKI_ID}/chat", data={
        "message": QUESTION, "mode": "pre-retrieval", "conversation_id": "c1", "open_page": "",
        **({"verify": "1"} if verify else {})})
    turn = re.search(r'sse-connect="/w/tales/chat/(\w+)/stream"', response.text).group(1)
    return stream(client, turn)


def answer_body(data: str) -> str:
    """The content of the answer bubble of an event."""
    body = re.match(r'<div id="answer-\w+" hx-swap-oob="innerHTML">(.*?)</div>(?:<div id="meta-|\Z)', data, re.S)
    assert body
    return body.group(1)


def thread(client) -> str:
    return client.get(f"/w/{WIKI_ID}/chat/c1/thread").text


def last_answer(client):
    return client.app.state.web.conversations[(WIKI_ID, "c1")][-1]


def note(body: str) -> list[str]:
    return re.findall(r'<p class="verify-note[^"]*" role="status">(.*?)</p>', body)


def test_with_the_marks_off_the_html_is_the_same_as_before_them(settings):
    client = client_for(settings, f"{SUPPORTED} [P1]", marks=False)
    events = ask(client, verify=False)
    body = answer_body(events[0][1])
    assert body.split("<details")[0] == (
        f'<p>{SUPPORTED} [P1]</p>\n'
        '<p>Reference: the model received these wiki pages, and which of them the answer used cannot be determined: '
        '<a href="/w/tales/pages/concepts/cinderella">cinderella.md</a>, '
        '<a href="/w/tales/pages/concepts/prince">prince.md</a>, <a href="/w/tales/pages/summaries/tale">tale.md</a>.</p>')
    assert last_answer(client).citations is None
    assert body in thread(client)


def test_with_the_marks_off_the_verification_records_no_correction_and_uses_the_yellow_mark(settings):
    client = client_for(settings, f"{SUPPORTED} {UNCONFIRMED}", marks=False)
    events = ask(client)
    body = answer_body(events[1][1])
    assert 'class="unsupported"' in body and "cite" not in body
    assert note(body) == ["1 de 2 oraciones sin respaldo"]
    node = last_answer(client).path[-1]
    assert "corrected" not in node["attributes"] and node["attributes"]["reference"] == "replaced"


def test_a_wiki_that_does_not_set_the_switch_shows_the_numbers(settings, home):
    prompts = []

    def answer(prompt: str) -> str:
        prompts.append(prompt)
        return f"{SUPPORTED} [P1]"

    config = load_config(home / WIKI_ID)                        # the wiki has no wiki_config.toml
    agents = replace(fake_agents(answer), config=config)
    client = TestClient(create_app(settings, agents_factory=lambda wiki: agents), cookies=SPANISH)
    body = answer_body(ask(client, verify=False)[0][1])
    assert "[P1]\n" in prompts[0] and "[P0]" in prompts[0]
    assert "[P1]" not in body and sups(body) == [("cite", "1")]
    assert "Reference according to the model's citations: " in body


def test_the_reloaded_conversation_looks_like_the_streamed_one(settings):
    client = client_for(settings, ANSWER)
    events = ask(client, verify=False)
    body = answer_body(events[0][1])
    assert "[P1]" not in body
    assert sups(body) == [("cite", "1"), ("cite", "1"), ("cite", "sin cita"), ("cite", "sin cita")]
    assert note(body)[0] == "2 de 4 oraciones con cita válida; 2 sin cita"
    assert body in thread(client)


def test_the_two_colours_of_the_verification_and_its_reload(settings):
    client = client_for(settings, ANSWER)
    events = ask(client)
    body = answer_body(events[1][1])
    assert re.search(rf'<mark class="{UNCONFIRMED_CLASS}" title="El verificador no confirmó esta oración[^"]*">'
                     rf'{UNCONFIRMED}</mark><sup class="cite doubtful">', body)
    assert re.search(rf'<li><mark class="{NO_SUPPORT_CLASS}" title="Sin soporte[^"]*">A dragon ate '
                     rf'<mark class="{FIGURE_CLASS}"[^>]*>7\.777</mark> sheep yesterday\.</mark><sup', body)
    assert re.search(rf'<td><mark class="{NO_SUPPORT_CLASS}"[^>]*>Wolf</mark></td>', body)
    assert 'class="unsupported"' not in body and f"<mark class=\"{UNCONFIRMED_CLASS}\"" not in body.split(SUPPORTED)[0]
    assert sups(body) == [("cite", "1"), ("cite doubtful", "1?"), ("cite", "sin cita"), ("cite", "sin cita")]
    assert note(body)[0] == "1 de 4 oraciones sin confirmar; 2 sin soporte"
    assert "Reference according to the checked citations: <a " in body and ">cinderella.md</a>.</p>" in body
    assert "according to the model's citations" not in body
    answer = last_answer(client)
    assert answer.citations.count(citations.SUPPORTED) == 1 and answer.citations.count(citations.UNSUPPORTED) == 2
    assert answer.path[-1]["attributes"]["reference"] == "cited"
    assert answer.path[-1]["attributes"]["corrected"] == 0
    for c, start in zip(answer.citations.citations, (SUPPORTED, UNCONFIRMED, ORPHAN, ROW), strict=True):
        assert answer.content[c.start:c.end] == start
    assert body in thread(client)


def test_the_checked_line_names_only_the_pages_of_the_supported_sentences(settings):
    client = client_for(settings, f"{UNCONFIRMED} [P1]")
    body = answer_body(ask(client)[1][1])
    assert "Reference according to the checked citations: none.</p>" in body


def test_a_corrected_citation_is_counted_and_shown(settings, wiki):
    sentence = "The slipper was blown by a glassmaker from Murano."
    create_page(wiki.db_path, wiki.path, "/wiki/concepts/", "slipper", "Slipper", f"{sentence} " * 3, [])

    def answer(prompt: str) -> str:
        fragments = re.findall(r"^\[P(\d+)\]\n(.*)$", prompt, re.M)
        wrong = next(n for n, text in fragments if "Murano" not in text)
        return f"{sentence} [P{wrong}]"

    client = client_for(settings, answer)
    body = answer_body(ask(client)[1][1])
    assert "Respaldada por este fragmento; el modelo había citado otro" in body
    assert note(body)[0] == "0 de 1 oración sin confirmar; 0 sin soporte; 1 cita corregida"
    assert last_answer(client).path[-1]["attributes"]["corrected"] == 1


def test_the_numbers_stay_on_their_sentences_when_the_reference_line_changes_length(settings):
    # No valid mark: the pages line is split by the verifier, and the label of the model's
    # line, above the prose, moves every sentence.
    client = client_for(settings, f"Reference: cinderella.md\n\n{SUPPORTED} [P99] {ORPHAN} [P99]")
    body = answer_body(ask(client)[1][1])
    assert re.search(rf'{SUPPORTED}<sup class="cite doubtful">', body) is None       # supported: no number
    assert re.search(r'sheep yesterday\.</mark><sup class="cite doubtful"><span title="El modelo citó [^"]*">\?</span></sup>', body)
    answer = last_answer(client)
    assert "Reference according to the model:" in answer.content
    assert [answer.content[c.start:c.end] for c in answer.citations.citations] == [SUPPORTED, ORPHAN]
    assert body in thread(client)


def test_a_failed_verification_keeps_the_numbers_and_the_line(settings):
    class Broken(FakeVerifier):
        def entailment(self, pairs):
            raise RuntimeError("model not loaded")

    client = client_for(settings, ANSWER, verifier=Broken())
    events = ask(client)
    first, body = answer_body(events[0][1]), answer_body(events[1][1])
    assert sups(body) == sups(first) and len(sups(body)) == 4
    assert note(body)[0] == "2 de 4 oraciones con cita válida; 2 sin cita" and "No se pudo verificar" in body
    assert body in thread(client)


@pytest.mark.usefixtures("drafts")
def test_a_page_drafted_from_the_conversation_has_no_mark_and_no_number(settings, drafts):  # noqa: F811
    client = client_for(settings, ANSWER)
    ask(client)
    client.post(f"/w/{WIKI_ID}/chat/draft", data={"conversation_id": "c1", "title": "Slipper story", "open_page": ""})
    content = drafts[-1]["content"]
    assert SUPPORTED in content
    assert "[P1]" not in content and "<sup" not in content and "<mark" not in content and "sin cita" not in content


def test_the_name_of_a_document_and_the_closing_notice_of_the_wiki_show_nothing_wrong(settings):
    notice = "This information does not replace the advice of a doctor."
    answer = f"{SUPPORTED} (cinderella.md) [P1]\n\n{notice}"
    agents = fake_agents(answer)
    agents.config.citation_marks = True
    agents.config.system_prompt = f'When the answer is about a dose, close it with: "{notice}"'
    client = TestClient(create_app(settings, agents_factory=lambda wiki: agents, verifier=FakeVerifier()),
                        cookies=SPANISH)
    events = ask(client)
    first, body = answer_body(events[0][1]), answer_body(events[1][1])
    for shown in (first, body):
        assert sups(shown) == [("cite", "1")] and notice in shown and "<mark" not in shown
        assert re.search(rf"{SUPPORTED}<sup", shown)            # the number is of the sentence, not of the name
    assert body in thread(client)
