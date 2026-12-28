"""The citation marks in the answer of a pre-retrieval turn: the marks are taken out
(Q_READ_MARKS), the reference line names the cited pages (Q_CITE_PAGES), each sentence gets a
state (Q_CHECK_MARKS), and the first answer that Q_KEEP_FIRST restores is read with the
fragments of its own call. The retrieval is patched; the model is a fake that returns its
answers in order."""

import asyncio
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic_ai.messages import ModelRequest, ToolReturnPart
from pydantic_ai.usage import RunUsage

from domain import tracing
from domain.chat import postprocess, preretrieval, relevance
from domain.chat.preretrieval import PreRetrievalTurn, RetrievalPlan
from domain.chat.refusal import fixed_sentence
from domain.chat.workflow import catalog, output_checks
from domain.chat.workflow.catalog import AnswerChecks
from domain.eval.graders import extract_citations
from domain.verify.checkable import is_citation_line
from services import chat

# The two calls get different fragments with the same numbers: [P1] and [P2].
PAGES = (
    "[/wiki/concepts/cenicienta.md]\nCenicienta va al baile con la ayuda del hada madrina.",
    "[/wiki/concepts/baile.md]\nEl baile del palacio duró 3 noches seguidas.",
)
SOURCES = (
    "[sources/La Cenicienta.pdf]\nA medianoche los lacayos volvían a ser lagartos.",
    "[sources/Otro cuento.pdf]\nLa carroza volvía a ser una calabaza.",
)
QUESTION = "¿En qué se convertían los lacayos de Cenicienta a la medianoche?"
FIXED = fixed_sentence("es")
DANCE = "El baile del palacio duró 3 noches seguidas."
LIZARDS = "A medianoche los lacayos volvían a ser lagartos."
# The sentence is in the answer and does not open it: the code searches the source documents
# and keeps this answer as the first one.
PARTIAL = f"{DANCE} [P2]\n\n{FIXED} Ninguna página habla de los lacayos."


class _NoDatasets:
    def categories(self):
        return []


class _Agent:
    def __init__(self, *outputs):
        self.outputs, self.prompts, self.histories = list(outputs), [], []

    async def run(self, prompt, deps=None, message_history=None):
        self.prompts.append(prompt)
        self.histories.append(message_history)
        output = self.outputs[len(self.prompts) - 1]
        return SimpleNamespace(output=output, all_messages=lambda: [], usage=lambda: RunUsage())


@pytest.fixture(autouse=True)
def _retrieval(monkeypatch):
    monkeypatch.setattr(preretrieval, "build_vocabulary", lambda src: set())
    monkeypatch.setattr(preretrieval, "retrieve_wiki", lambda db, q, **k: list(PAGES))
    monkeypatch.setattr(preretrieval, "retrieve_source_chunks", lambda db, q, **k: list(SOURCES))
    monkeypatch.setattr(preretrieval, "LocalMarkdownSource", lambda p: _NoDatasets())
    monkeypatch.setattr(preretrieval, "concept_page_names", lambda db: ["Cenicienta"])
    monkeypatch.setattr(preretrieval, "retrieve_collection_pages", lambda ws: [])
    monkeypatch.setattr(preretrieval, "roster_suggestions", lambda *a, **k: [])
    monkeypatch.setattr(preretrieval, "search_suggestions", lambda *a, **k: [])


def _ask(*outputs, marks=True, messages=None, **kwargs):
    """One turn of the chat service; returns the `ChatResult` and the agent."""
    agent = _Agent(*outputs)
    config = SimpleNamespace(language="es", blacklist=[], data_aliases={}, citation_marks=marks)
    agents = chat.ChatAgents(config=config, agent=agent, agent_pre_retrieval=agent)
    wiki = SimpleNamespace(db_path="db", path=Path("/tmp/wp"), language="es")
    messages = messages or [SimpleNamespace(role="user", content=QUESTION)]
    result = asyncio.run(chat.chat_turn_with_context(
        wiki, agents, messages, mode=chat.PRE_RETRIEVAL, **kwargs))
    return result, agent


def _nodes(result):
    return {e["node"]: e["attributes"] for e in result.path}


def _pages(result):
    return [f.page for f in result.citations.fragments]


def _states(result):
    return [c.state for c in result.citations.citations]


def test_the_two_calls_number_different_fragments_with_the_same_numbers():
    _, agent = _ask(PARTIAL, f"{LIZARDS} [P1]")
    assert "[P1]\nCenicienta va al baile" in agent.prompts[0] and "[P2]\nEl baile" in agent.prompts[0]
    assert "[P1]\nA medianoche" in agent.prompts[1] and "[P2]\nLa carroza" in agent.prompts[1]


# ── Q_KEEP_FIRST ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("second, cause", [
    (f"{FIXED} Los fragmentos no lo dicen. [P1]", "model"),
    ("Los CEDEARs permiten invertir en Apple desde Argentina. [P1]", "unsupported"),
], ids=["model-refusal", "not-grounded"])
def test_the_kept_first_answer_is_read_with_the_fragments_of_the_first_call(second, cause):
    result, _ = _ask(PARTIAL, second)
    nodes = _nodes(result)
    assert nodes["Q_KEEP_FIRST"]["cause"] == cause
    assert "[P" not in result.answer and result.answer.startswith(DANCE)
    assert result.answer.endswith("Referencia según las citas del modelo: baile.md.")
    assert _pages(result) == ["/wiki/concepts/cenicienta.md", "/wiki/concepts/baile.md"]
    assert [p.page for p in result.context] == _pages(result)
    assert result.citations.cited[0].text == DANCE and result.citations.cited[0].numbers == (2,)
    first = result.citations.citations[0]
    assert (first.state, first.numbers, first.missing) == ("valid", (2,), ())
    assert result.citations.pages() == ["/wiki/concepts/baile.md"]
    assert nodes["Q_CITE_PAGES"]["cited_pages"] == ["baile.md"]
    assert result.raw_answer is None


def test_a_second_answer_that_is_not_a_refusal_uses_the_fragments_of_the_second_call():
    result, _ = _ask(PARTIAL, f"{LIZARDS} [P1]")
    assert "Q_KEEP_FIRST" not in _nodes(result)
    assert "[P" not in result.answer and result.answer.startswith(LIZARDS)
    assert "Referencia según las citas del modelo: La Cenicienta.pdf." in result.answer
    assert _pages(result) == ["La Cenicienta.pdf", "Otro cuento.pdf"]
    # The passages of the turn are the ones of both calls; the fragments, of the second.
    assert [p.page for p in result.context] == ["/wiki/concepts/cenicienta.md", "/wiki/concepts/baile.md",
                                                *_pages(result)]
    assert _states(result) == ["valid"] and result.citations.pages() == ["La Cenicienta.pdf"]
    assert result.raw_answer is None


def test_a_mark_before_the_full_stop_of_the_sentence_is_still_a_first_refusal():
    first = f"{FIXED.rstrip('.')} [P1]."
    result, _ = _ask(first, f"{FIXED} Tampoco los documentos.")
    nodes = _nodes(result)
    assert "Q_KEEP_FIRST" not in nodes and "R_MODEL" in nodes
    assert "[P" not in result.answer


# ── The cases of one call ─────────────────────────────────────────────────────

def test_the_answer_has_no_marks_and_the_reference_names_only_the_cited_pages():
    result, _ = _ask(f"{DANCE} [P2]")
    assert result.answer == f"{DANCE}\n\nReferencia según las citas del modelo: baile.md."
    assert result.raw_answer is None and _states(result) == ["valid"]
    assert _nodes(result)["Q_READ_MARKS"]["marked"] == 1
    assert _nodes(result)["Q_CHECK_MARKS"]["valid"] == 1


def test_a_reference_line_of_the_model_is_labelled_as_the_model_s():
    result, _ = _ask(f"{DANCE} [P2]\n\nReferencia: cenicienta.md")
    assert "Referencia según el modelo: cenicienta.md" in result.answer
    assert result.answer.endswith("Referencia según las citas del modelo: baile.md.")


def test_a_refusal_of_the_model_with_a_mark_ends_in_r_model(monkeypatch):
    monkeypatch.setattr(preretrieval, "retrieve_source_chunks", lambda db, q, **k: [])
    result, _ = _ask(f"{FIXED} [P1]")
    assert "R_MODEL" in _nodes(result) and "Q_CHECK_MARKS" not in _nodes(result)
    assert FIXED in result.answer and "[P" not in result.answer
    assert result.citations is None and result.raw_answer is None


def test_an_answer_without_marks_gets_the_reference_of_today_and_is_uncited():
    marked, _ = _ask(DANCE)
    today, _ = _ask(DANCE, marks=False)
    assert marked.answer == today.answer and "no se puede determinar" in marked.answer
    assert _states(marked) == ["uncited"] and marked.raw_answer is None


def test_an_evidence_quote_with_a_mark_is_found_and_is_not_a_sentence():
    output = f"Evidencia: «El baile del palacio duró 3 noches seguidas» [P2]\n\n{DANCE} [P2]"
    result, _ = _ask(output, relevance_check=relevance.EVIDENCE)
    nodes = _nodes(result)
    assert nodes["Q_EVIDENCE_QUOTE"]["found"] is True and "Q_RELEVANCE_WARNING" not in nodes
    assert [c.text for c in result.citations.cited] == [DANCE]
    assert "[P" not in result.answer


def test_the_history_of_the_next_turn_has_no_marks():
    first, _ = _ask(f"{DANCE} [P2]")
    messages = [SimpleNamespace(role="user", content=QUESTION),
                SimpleNamespace(role="assistant", content=first.answer),
                SimpleNamespace(role="user", content="¿Y Cenicienta?")]
    _, agent = _ask(DANCE, messages=messages)
    history = str(agent.histories[0])
    assert DANCE in history and "[P" not in history


def test_with_the_switch_off_the_answer_is_the_one_of_today():
    output = f"{DANCE} [P3]"
    result, _ = _ask(output, marks=False)
    assert result.answer == postprocess.mark_injected(output, ["cenicienta.md", "baile.md"], "es")
    assert result.citations is None and result.raw_answer is None
    assert _nodes(result)["Q_READ_MARKS"]["enabled"] is False
    assert _nodes(result)["Q_CHECK_MARKS"]["enabled"] is False


def test_the_coverage_of_the_source_fragments_is_measured_on_the_clean_text(monkeypatch):
    monkeypatch.setattr(preretrieval, "retrieve_wiki", lambda db, q, **k: [])
    measured = []
    real = catalog.coverage

    def spy(answer, context, language):
        measured.append((answer, context))
        return real(answer, context, language)

    monkeypatch.setattr(catalog, "coverage", spy)
    result, _ = _ask(f"{LIZARDS} [P1]")
    assert [answer for answer, _ in measured] == [LIZARDS] and "[P1]" not in measured[0][1]
    assert "documento fuente" in result.answer and _states(result) == ["valid"]


# ── A data question ───────────────────────────────────────────────────────────

ROWS = "[datasets/dolar.md]\n| clave | valor |\n|---|---|\n| MEP | 1200 |"


def _tool_return():
    part = ToolReturnPart(tool_name="get_dataset", tool_call_id="t1",
                          content="[datasets/dolar.md]\n| MEP | 1200 |")
    return [ModelRequest(parts=[part])]


def _data_answer(raw, messages, *, blocks=()):
    plan = RetrievalPlan("invoke", None, "\n\n".join(blocks) or None, False, tuple(blocks))
    config = SimpleNamespace(blacklist=[], data_aliases={}, citation_marks=True)
    turn = PreRetrievalTurn("¿a cuánto está el MEP?", config, "db", Path("/tmp/wp"), [], "es",
                            stem_language="es", source=None, plan=plan)
    preretrieval.compose_prompt(turn)
    checks = AnswerChecks(raw, messages, "es", turn=turn)

    async def go():
        with tracing.collect():
            return await output_checks.graph.run(state=checks, inputs=checks)

    return asyncio.run(go()), checks


def test_a_data_question_without_context_has_no_citation_report():
    _, checks = _data_answer("El dólar MEP está a 1200 pesos.", _tool_return())
    assert checks.citations is None


@pytest.mark.parametrize("messages, state", [
    ([], "uncited"),
    (_tool_return(), "tool"),
], ids=["rows-only", "rows-and-a-tool"])
def test_a_sentence_without_mark_on_injected_rows(messages, state):
    """Injected rows are numbered fragments, not tool returns: only a tool that returned
    evidence in the turn makes a sentence without a mark `tool`."""
    _, checks = _data_answer("El dólar MEP está a 1200 pesos.", messages, blocks=(ROWS,))
    assert [c.state for c in checks.citations.citations] == [state]


def test_a_cited_dataset_is_left_to_the_citation_of_the_data():
    answer, checks = _data_answer("El dólar MEP está a 1200 pesos. [P1]", [], blocks=(ROWS,))
    assert answer == "El dólar MEP está a 1200 pesos."
    assert [c.state for c in checks.citations.citations] == ["valid"]


# ── The reference line ────────────────────────────────────────────────────────

@pytest.mark.parametrize("language, before, after", [
    ("es", "Referencia según las citas del modelo", "Referencia según las citas comprobadas: ninguna."),
    ("en", "Reference according to the model's citations", "Reference according to the checked citations: none."),
])
def test_the_cited_line_and_its_replacement(language, before, after):
    answer = postprocess.mark_cited("Texto.", ["/wiki/a.md", "datasets/d.md", "/wiki/a.md"], [], language)
    assert answer == f"Texto.\n\n{before}: a.md."
    assert postprocess.mark_cited("Texto.", ["datasets/d.md"], [], language) == "Texto."
    resolved, edits = postprocess.resolve_cited(f"{answer}\nFin.", [], language)
    assert resolved == f"Texto.\n\n{after}\nFin."
    assert edits == [(len("Texto.\n\n"), len(after) - len(f"{before}: a.md."))]
    assert postprocess.resolve_cited("Texto.", ["/wiki/a.md"], language) == ("Texto.", [])
    for line in (f"{before}: a.md.", after):
        assert is_citation_line(line) and not postprocess._MODEL_REFERENCE.search(line)
    assert extract_citations(f"Texto.\n\n{before}: a.md, b.md.") == ["a.md", "b.md"]


def test_the_grader_does_not_read_the_note_of_the_sentence_verifier_as_a_list_of_pages():
    for language in ("es", "en"):
        note = postprocess._VERIFIED_NOTE[language][0].format(used="a.md", unused="b.md", threshold="0,5")
        assert extract_citations(note) == []


def test_the_evidence_line_is_recognised():
    assert relevance.is_evidence_line("Evidencia: «algo del texto» ")
    assert not relevance.is_evidence_line("La evidencia: es clara.")
