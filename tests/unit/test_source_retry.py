"""The retry Q_RETRY_SOURCES of the pre-retrieval mode: the model refused with the wiki
pages, the code searches the source documents and calls the model again with the fragments
(`domain/chat/workflow/model_calls.py`, step Q_RETRY_SOURCES). The retrieval is patched; the model
is a fake that returns its answers in order."""

import asyncio
from pathlib import Path
from types import SimpleNamespace

import pytest

from domain import tracing
from domain.chat import preretrieval
from domain.chat.refusal import fixed_sentence
from tests.helpers.workflow_path import steps

CFG = SimpleNamespace(blacklist=[], data_aliases={"dolar": ["billete verde"]})
PAGE = "[/wiki/concepts/cenicienta.md]\nCenicienta va al baile con la ayuda del hada madrina."
FRAGMENT = "[sources/La Cenicienta.pdf]\nA medianoche los lacayos volvían a ser lagartos."
REFUSAL = fixed_sentence("es") + " Ninguna página menciona a los lacayos."
QUESTION = "¿En qué se convertían los lacayos de Cenicienta a la medianoche?"


class _Result:
    def __init__(self, output):
        self.output = output

    def all_messages(self):
        return []


class _NoDatasets:
    def categories(self):
        return []


def _agent(*outputs):
    prompts = []

    async def run_agent(prompt, history):
        prompts.append(prompt)
        return _Result(outputs[len(prompts) - 1])

    run_agent.prompts = prompts
    return run_agent


def _answer(run_agent, monkeypatch, *, docs=(FRAGMENT,), vocab=frozenset(), concepts=("Cenicienta",),
            sentence_verifier=False, question=QUESTION, prior=None):
    monkeypatch.setattr(preretrieval, "build_vocabulary", lambda src: set(vocab))
    monkeypatch.setattr(preretrieval, "retrieve_wiki", lambda db, q, **k: [PAGE])
    monkeypatch.setattr(preretrieval, "retrieve_source_chunks", lambda db, q, **k: list(docs))
    monkeypatch.setattr(preretrieval, "LocalMarkdownSource", lambda p: _NoDatasets())
    monkeypatch.setattr(preretrieval, "concept_page_names", lambda db: list(concepts))
    monkeypatch.setattr(preretrieval, "retrieve_collection_pages", lambda ws: [])
    monkeypatch.setattr(preretrieval, "roster_suggestions", lambda *a, **k: [])
    monkeypatch.setattr(preretrieval, "search_suggestions", lambda *a, **k: [])
    passages = []

    async def go():
        with tracing.collect() as path:
            answer = await preretrieval.pre_retrieval_answer(
                question, config=CFG, db_path="db", workspace=Path("/tmp/wp"), history=[], language="es",
                run_agent=run_agent, on_context=passages.extend, sentence_verifier=sentence_verifier,
                on_first_kept=lambda result, kept: passages.__setitem__(slice(None), kept), prior=prior)
        return answer, steps(path), path

    answer, nodes, path = asyncio.run(go())
    return answer, nodes, path, passages


def test_a_refusal_with_the_wiki_pages_is_retried_with_the_source_fragments(monkeypatch):
    agent = _agent(REFUSAL, "A medianoche volvían a ser lagartos.")
    answer, nodes, _, passages = _answer(agent, monkeypatch, sentence_verifier=True)
    assert answer.startswith("A medianoche volvían a ser lagartos.")
    assert "documento fuente" in answer                           # Q_SOURCE_WARNING of a Tier-2 answer
    assert "lagartos" not in agent.prompts[0] and "lagartos" in agent.prompts[1]
    start = nodes.index("Q_AGENT_PAGES")
    assert nodes[start:start + 3] == ["Q_AGENT_PAGES", "Q_RETRY_SOURCES", "Q_AGENT_FRAGMENTS"]
    assert "R_MODEL" not in nodes and "Q_SOURCE_WARNING" in nodes
    assert [p.page for p in passages] == ["/wiki/concepts/cenicienta.md", "La Cenicienta.pdf"]


def test_the_retry_records_the_refused_answer_and_the_fragments(monkeypatch):
    _, _, path, _ = _answer(_agent(REFUSAL, "Lagartos."), monkeypatch, sentence_verifier=True)
    retry = next(entry for entry in path if entry["node"] == "Q_RETRY_SOURCES")
    assert retry["attributes"]["refused_output"] == REFUSAL
    assert retry["attributes"]["fragments"] == ["sources/La Cenicienta.pdf"]


def test_with_no_fragment_the_refusal_stays(monkeypatch):
    agent = _agent(REFUSAL)
    answer, nodes, _, _ = _answer(agent, monkeypatch, docs=())
    assert len(agent.prompts) == 1 and nodes[-1] == "R_MODEL"
    assert nodes.index("Q_RETRY_SOURCES") < nodes.index("R_MODEL")


def test_a_second_refusal_ends_in_r_model(monkeypatch):
    agent = _agent(REFUSAL, REFUSAL)
    _, nodes, _, _ = _answer(agent, monkeypatch, sentence_verifier=True)
    assert len(agent.prompts) == 2 and nodes[-1] == "R_MODEL"


PARTIAL = "Cenicienta fue al baile con la ayuda del hada madrina."
SENTENCES = [fixed_sentence("es"), fixed_sentence("en")]


@pytest.mark.parametrize("sentence", SENTENCES)
def test_the_sentence_in_the_last_paragraph_searches_the_source_documents(monkeypatch, sentence):
    agent = _agent(f"{PARTIAL}\n\n{sentence}", "A medianoche volvían a ser lagartos.")
    answer, nodes, _, _ = _answer(agent, monkeypatch, sentence_verifier=True)
    start = nodes.index("Q_AGENT_PAGES")
    assert nodes[start:start + 3] == ["Q_AGENT_PAGES", "Q_RETRY_SOURCES", "Q_AGENT_FRAGMENTS"]
    assert answer.startswith("A medianoche volvían a ser lagartos.") and PARTIAL not in answer


@pytest.mark.parametrize("sentence", SENTENCES)
def test_with_no_fragment_a_sentence_after_other_text_shows_the_first_answer(monkeypatch, sentence):
    agent = _agent(f"{PARTIAL}\n\n{sentence}")
    answer, nodes, _, _ = _answer(agent, monkeypatch, docs=())
    assert len(agent.prompts) == 1 and "Q_RETRY_SOURCES" in nodes
    assert "R_MODEL" not in nodes and nodes[-1] == "Q_SHOWN"
    assert answer.startswith(f"{PARTIAL}\n\n{sentence}")


@pytest.mark.parametrize("sentence", SENTENCES)
def test_a_sentence_in_the_middle_of_the_second_answer_is_not_a_refusal(monkeypatch, sentence):
    second = f"A medianoche volvían a ser lagartos. {sentence} Los lacayos eran lagartos."
    agent = _agent(f"{PARTIAL} {sentence} {PARTIAL}", second)
    answer, nodes, _, _ = _answer(agent, monkeypatch, sentence_verifier=True)
    assert len(agent.prompts) == 2 and "R_MODEL" not in nodes
    assert answer.startswith(second)


def test_a_refusal_between_quotes_is_retried_and_ends_in_r_model(monkeypatch):
    agent = _agent(f"«{fixed_sentence('es')}»")
    _, nodes, _, _ = _answer(agent, monkeypatch, docs=())
    assert "Q_RETRY_SOURCES" in nodes and nodes[-1] == "R_MODEL"


def test_an_answer_with_the_wiki_pages_is_not_retried(monkeypatch):
    agent = _agent("Cenicienta fue al baile.")
    _, nodes, _, _ = _answer(agent, monkeypatch)
    assert len(agent.prompts) == 1 and "Q_RETRY_SOURCES" not in nodes


def test_a_refusal_of_a_data_question_is_not_retried(monkeypatch):
    """Only an answer with the wiki pages retries: a data question (Q_AGENT_TOOLS) does not."""
    monkeypatch.setattr(preretrieval, "retrieve_wiki", lambda db, q, **k: [])
    agent = _agent(REFUSAL)

    async def go():
        monkeypatch.setattr(preretrieval, "build_vocabulary", lambda src: {"dolar"})
        monkeypatch.setattr(preretrieval, "retrieve_source_chunks", lambda db, q, **k: [FRAGMENT])
        monkeypatch.setattr(preretrieval, "LocalMarkdownSource", lambda p: _NoDatasets())
        monkeypatch.setattr(preretrieval, "concept_page_names", lambda db: [])
        monkeypatch.setattr(preretrieval, "retrieve_collection_pages", lambda ws: [])
        monkeypatch.setattr(preretrieval, "roster_suggestions", lambda *a, **k: [])
        monkeypatch.setattr(preretrieval, "search_suggestions", lambda *a, **k: [])
        with tracing.collect() as path:
            await preretrieval.pre_retrieval_answer(
                "¿a cuánto está el billete verde?", config=CFG, db_path="db", workspace=Path("/tmp/wp"),
                history=[], language="es", run_agent=agent)
        return steps(path)

    nodes = asyncio.run(go())
    assert "Q_AGENT_TOOLS" in nodes and "Q_RETRY_SOURCES" not in nodes and len(agent.prompts) == 1


# ── The second round ends in a refusal (Q_KEEP_FIRST) ────────────────────────

FIRST = {"partial": f"{PARTIAL}\n\n{fixed_sentence('es')}", "opens": REFUSAL}
SECOND = {
    "good": "A medianoche los lacayos volvían a ser lagartos.",
    "fixed": fixed_sentence("es"),
    "ungrounded": "Los mercados abren los lunes por la mañana con normalidad absoluta.",
}
PAGE_NAME, DOCUMENT_NAME = "/wiki/concepts/cenicienta.md", "La Cenicienta.pdf"


def _expected(first, second, verifier, found):
    """The start of the text shown, the last node, the calls and the passages kept."""
    if not found:
        shown = (PARTIAL, "Q_SHOWN") if first == "partial" else (REFUSAL, "R_MODEL")
        return (*shown, 1, [PAGE_NAME])
    refusal = {"fixed": (fixed_sentence("es"), "R_MODEL")}
    if not verifier:                       # with the sentence verifier, no Q_IS_GROUNDED
        refusal["ungrounded"] = ("Encontré el documento «La Cenicienta.pdf»", "R_UNSUPPORTED")
    if second not in refusal:
        return SECOND[second], "Q_SHOWN", 2, [PAGE_NAME, DOCUMENT_NAME]
    if first == "partial":
        return PARTIAL, "Q_SHOWN", 2, [PAGE_NAME]
    return (*refusal[second], 2, [PAGE_NAME, DOCUMENT_NAME])


@pytest.mark.parametrize("found", [True, False], ids=["fragments", "no-fragment"])
@pytest.mark.parametrize("verifier", [True, False], ids=["verifier", "no-verifier"])
@pytest.mark.parametrize("second", SECOND)
@pytest.mark.parametrize("first", FIRST)
def test_what_is_shown_after_the_second_round(monkeypatch, first, second, verifier, found):
    start, last, calls, pages = _expected(first, second, verifier, found)
    agent = _agent(FIRST[first], SECOND[second])
    answer, nodes, path, passages = _answer(agent, monkeypatch, docs=(FRAGMENT,) if found else (),
                                            sentence_verifier=verifier)
    assert answer.startswith(start)
    assert nodes[-1] == last and len(agent.prompts) == calls
    assert [p.page for p in passages] == pages
    kept = found and first == "partial" and pages == [PAGE_NAME]
    assert ("Q_KEEP_FIRST" in nodes) is kept
    if kept:
        assert answer.startswith(FIRST["partial"])
        assert "documento fuente" not in answer and "Cenicienta.pdf" not in answer
        assert "Q_SOURCE_WARNING" not in nodes
        entry = next(e for e in path if e["node"] == "Q_KEEP_FIRST")
        assert entry["attributes"]["discarded_output"] == SECOND[second]
        assert entry["attributes"]["cause"] == ("model" if second == "fixed" else "unsupported")


def test_the_kept_answer_is_checked_against_its_own_evidence(monkeypatch):
    """A figure of the first answer that only the source fragment holds is unsupported: the
    model that wrote the first answer never read the fragment."""
    agent = _agent(f"El baile duró 47 días.\n\n{fixed_sentence('es')}", fixed_sentence("es"))
    answer, nodes, path, _ = _answer(agent, monkeypatch, docs=("[sources/La Cenicienta.pdf]\nDuró 47 días.",))
    figures = next(e for e in path if e["node"] == "C_FIGURES")
    assert "Q_KEEP_FIRST" in nodes and figures["attributes"]["figures_unsupported"] == 1


# ── A conversation ───────────────────────────────────────────────────────────

def test_a_conversation_of_four_questions(monkeypatch):
    sentence = fixed_sentence("es")
    outputs = [
        f"{PARTIAL}\n\n{sentence}", sentence,                     # 1: the first answer is kept
        "El hada madrina la ayudó.",                               # 2
        f"El hada usó una calabaza.\n\n{sentence}", sentence,      # 3: the first answer is kept
        "Termina con una boda.",                                   # 4
        "Vivieron felices.",                                       # 5
    ]
    histories = []

    async def run_agent(prompt, history):
        histories.append([str(message.parts[0].content) for message in history])
        return _Result(outputs[len(histories) - 1])

    questions = ["¿En qué se convertían los lacayos de Cenicienta?", "¿Quién ayudó a Cenicienta?",
                 "¿Con qué viajó Cenicienta?", "¿Cómo termina Cenicienta?", "¿Y después qué fue de Cenicienta?"]
    chat, calls, shown = [], [], []
    for question in questions:
        before = len(histories)
        answer, *_ = _answer(run_agent, monkeypatch, question=question, prior=list(chat), sentence_verifier=True)
        calls.append(len(histories) - before)
        shown.append(answer)
        chat += [SimpleNamespace(role="user", content=question, context=()),
                 SimpleNamespace(role="assistant", content=answer, context=())]

    assert calls == [2, 1, 2, 1, 1]
    assert sentence in shown[0] and sentence in shown[2]            # the screen keeps it
    second_turn = histories[2]
    assert second_turn[0] == questions[0]
    assert second_turn[1].startswith(f"{PARTIAL}\n\nReferencia:") and sentence not in second_turn[1]
    assert not any(sentence in message for history in histories for message in history)
    # Both calls of a turn get the same history, and only what was shown is in it.
    assert histories[3] == histories[4]
    assert histories[3][3].startswith("El hada madrina la ayudó.")
    # The last three questions.
    assert histories[-1][0::2] == questions[1:4]
