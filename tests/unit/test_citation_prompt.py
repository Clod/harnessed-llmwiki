"""The switch `[pre_retrieval] citation_marks`, the numbering of the context in the prompt
(`preretrieval.compose_prompt`, node Q_PROMPT and the retry Q_RETRY_SOURCES) and the
instruction of `prompts/citation_marks.*.md`. The retrieval is patched; no model is called."""

import asyncio
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

from domain import prompts, tracing
from domain.chat import preretrieval, relevance
from domain.chat.config import load_config
from domain.chat.preretrieval import PreRetrievalTurn, data_plan, tier1_plan, tier2_plan
from domain.chat.refusal import fixed_sentence
from domain.chat.workflow import catalog, input_checks
from domain.datasets.models import DatasetRow
from domain.verify.models import ContextPassage

PAGE = "[/wiki/concepts/cenicienta.md]\n# Cenicienta\n\nVa al baile con la ayuda del hada madrina."
NUMBERED_PAGE = "[/wiki/concepts/cenicienta.md]\n[P1]\n# Cenicienta\n\nVa al baile con la ayuda del hada madrina."
FRAGMENT = "[sources/La Cenicienta.pdf]\nA medianoche los lacayos volvían a ser lagartos."
QUESTION = "¿En qué se convertían los lacayos de Cenicienta a la medianoche?"
REFUSAL = fixed_sentence("es") + " Ninguna página menciona a los lacayos."


class _Datasets:
    """One category, `dolar`, with one key."""

    def categories(self):
        return ["dolar"]

    def query(self, categoria):
        return [DatasetRow("dolar", "MEP", "venta", 1200.0, "ARS", date(2026, 1, 2), "ambito.com")]

    def attributes(self, categoria):
        return {"clave": "tipo"}


class _NoDatasets:
    def categories(self):
        return []


def _config(marks=None):
    """A configuration as the tests of the chat build it: without the attribute when
    `marks` is None."""
    extra = {} if marks is None else {"citation_marks": marks}
    return SimpleNamespace(blacklist=[], data_aliases={"dolar": ["billete verde"]}, **extra)


@pytest.fixture
def found(monkeypatch):
    """Patch the retrieval of `preretrieval`; return the results it gives."""
    results = dict(vocab=set(), wiki=[], docs=[], concepts=["Cenicienta"], source=_NoDatasets())
    monkeypatch.setattr(preretrieval, "build_vocabulary", lambda src: set(results["vocab"]))
    monkeypatch.setattr(preretrieval, "retrieve_wiki", lambda db, q, **k: list(results["wiki"]))
    monkeypatch.setattr(preretrieval, "retrieve_source_chunks", lambda db, q, **k: list(results["docs"]))
    monkeypatch.setattr(preretrieval, "concept_page_names", lambda db: list(results["concepts"]))
    monkeypatch.setattr(preretrieval, "retrieve_collection_pages", lambda ws: [])
    monkeypatch.setattr(preretrieval, "LocalMarkdownSource", lambda p: results["source"])
    monkeypatch.setattr(preretrieval, "roster_suggestions", lambda *a, **k: [])
    monkeypatch.setattr(preretrieval, "search_suggestions", lambda *a, **k: [])
    return results


def _input(found, question=QUESTION, *, marks=None, language="es", prior=None):
    """Run the input workflow; return the turn and the recorded path."""
    turn = PreRetrievalTurn(question, _config(marks), "db", Path("/tmp/wp"), [], language,
                            stem_language=language, source=found["source"], prior=prior)

    async def go():
        with tracing.collect() as path:
            await input_checks.graph.run(state=turn, inputs=turn)
        return path

    return turn, asyncio.run(go())


def _whole_turn(*outputs, marks, **options):
    """Run a whole turn; return the prompts the model received and the passages."""
    sent, passages = [], []

    async def run_agent(prompt, history):
        sent.append(prompt)
        return SimpleNamespace(output=outputs[len(sent) - 1], all_messages=lambda: [])

    asyncio.run(preretrieval.pre_retrieval_answer(
        QUESTION, config=_config(marks), db_path="db", workspace=Path("/tmp/wp"), history=[], language="es",
        run_agent=run_agent, on_context=lambda kept: passages.__setitem__(slice(None), kept), **options))
    return sent, passages


def _template(context, question, language="es"):
    """The inject template filled from its file, without `build_prompt`."""
    text = (prompts.PROMPTS_DIR / f"inject_template.{language}.md").read_text(encoding="utf-8")
    return text.replace("{context}", context).replace("{question}", question)


def _instruction(language="es"):
    return (prompts.PROMPTS_DIR / f"citation_marks.{language}.md").read_text(encoding="utf-8")


def _turn_with_plan(plan, *, marks=True):
    turn = PreRetrievalTurn("¿?", _config(marks), "db", Path("/tmp/wp"), [], "es",
                            stem_language="es", source=_NoDatasets())
    turn.plan, turn.asked = plan, "¿?"
    return turn


def test_the_switch_is_on_by_default_and_is_read_from_pre_retrieval(tmp_path):
    assert load_config(tmp_path).citation_marks is True                       # no file
    config = tmp_path / "wiki_config.toml"
    config.write_text("[pre_retrieval]\nmin_coverage = 0.3\n", encoding="utf-8")
    assert load_config(tmp_path).citation_marks is True                       # a file without the key
    config.write_text("[pre_retrieval]\ncitation_marks = false\n", encoding="utf-8")
    assert load_config(tmp_path).citation_marks is False
    config.write_text("[pre_retrieval]\ncitation_marks = true\n", encoding="utf-8")
    assert load_config(tmp_path).citation_marks is True


def test_a_configuration_without_the_switch_numbers_the_context(found):
    found["wiki"] = [PAGE]
    turn, _ = _input(found)
    assert turn.prompt == f"{_template(NUMBERED_PAGE, QUESTION)}\n\n{_instruction()}"
    assert [f.number for f in turn.fragments] == [1]


@pytest.mark.parametrize("language", ["es", "en"])
def test_the_instruction_has_a_file_in_both_languages(language):
    assert "[P3][P5]" in _instruction(language) and "[P0]" in _instruction(language)
    assert prompts.load_prompt("citation_marks", language) == _instruction(language)


@pytest.mark.parametrize("language", ["es", "en"])
def test_switched_off_the_prompt_is_the_template_with_the_context_as_it_was(found, language):
    found["wiki"] = [PAGE, FRAGMENT]
    turn, _ = _input(found, marks=False, language=language)
    assert turn.prompt.encode() == _template(f"{PAGE}\n\n{FRAGMENT}", QUESTION, language).encode()
    assert turn.fragments == ()


def test_switched_off_the_prompt_of_the_retry_is_the_template_too(found):
    found["wiki"], found["docs"] = [PAGE], [FRAGMENT]
    sent, _ = _whole_turn(REFUSAL, "Volvían a ser lagartos.", marks=False)
    assert sent == [_template(PAGE, QUESTION), _template(FRAGMENT, QUESTION)]


def test_switched_on_the_context_of_the_prompt_is_numbered_and_the_instruction_follows(found):
    found["wiki"] = [PAGE, FRAGMENT]
    turn, _ = _input(found, marks=True)
    numbered = f"{NUMBERED_PAGE}\n\n[sources/La Cenicienta.pdf]\n[P2]\nA medianoche los lacayos volvían a ser lagartos."
    assert turn.prompt == f"{_template(numbered, QUESTION)}\n\n{_instruction()}"
    assert [(f.number, f.page) for f in turn.fragments] == [
        (1, "/wiki/concepts/cenicienta.md"), (2, "La Cenicienta.pdf")]


def test_switched_on_the_plan_and_the_passages_have_no_marks(found):
    found["wiki"] = [PAGE]
    sent, passages = _whole_turn("Va al baile. [P1]", marks=True)
    turn, _ = _input(found, marks=True)
    assert "[P1]\n" in sent[0]
    assert turn.plan.context == PAGE and turn.plan.blocks == (PAGE,)
    assert [p.text for p in turn.passages()] == [p.text for p in passages] == [PAGE.split("\n", 1)[1]]


def test_a_context_that_already_has_a_mark_goes_without_marks(found):
    page = f"{PAGE} Ver la nota [P3]."
    found["wiki"] = [page]
    turn, _ = _input(found, marks=True)
    assert turn.fragments == ()
    assert turn.prompt == _template(page, QUESTION)


@pytest.mark.parametrize("marks", [False, True])
def test_a_data_question_without_context_gets_no_instruction(found, marks):
    found["vocab"] = {"dolar"}
    turn, _ = _input(found, "¿a cuánto está el billete verde?", marks=marks)
    assert turn.plan.context is None and turn.fragments == ()
    assert turn.prompt == ("Sinónimos de esta wiki que usa la pregunta: «billete verde» es "
                           "otro nombre de «dolar».\n\n¿a cuánto está el billete verde?")


def test_the_fragments_of_the_retry_are_the_ones_of_the_second_prompt(found, monkeypatch):
    turns = []
    compose = preretrieval.compose_prompt
    monkeypatch.setattr(preretrieval, "compose_prompt", lambda turn: (compose(turn), turns.append(turn)))
    found["wiki"], found["docs"] = [PAGE], [FRAGMENT]
    sent, _ = _whole_turn(REFUSAL, "Volvían a ser lagartos. [P1]", marks=True)
    assert len(turns) == 2
    assert [f.page for f in turns[1].fragments] == ["La Cenicienta.pdf"]
    numbered = "[sources/La Cenicienta.pdf]\n[P1]\nA medianoche los lacayos volvían a ser lagartos."
    assert sent[1] == f"{_template(numbered, QUESTION)}\n\n{_instruction()}"
    assert sent[0] == f"{_template(NUMBERED_PAGE, QUESTION)}\n\n{_instruction()}"


def test_a_block_sent_again_from_the_previous_answer_is_numbered_too(found):
    found["wiki"] = [PAGE]
    previous = SimpleNamespace(role="assistant", content="Respuesta.",
                               context=(ContextPassage("La Cenicienta.pdf", "La carroza vuelve a ser zapallo."),))
    turn, _ = _input(found, marks=True, prior=[previous])
    assert "[La Cenicienta.pdf]\n[P2]\nLa carroza vuelve a ser zapallo." in turn.prompt
    assert [f.page for f in turn.fragments] == ["/wiki/concepts/cenicienta.md", "La Cenicienta.pdf"]


def test_the_evidence_instruction_goes_after_the_one_of_the_marks(found):
    found["wiki"] = [PAGE]
    sent, _ = _whole_turn("Va al baile.", marks=True, relevance=relevance.EVIDENCE)
    assert sent[0].endswith(f"{_instruction()}\n\n{relevance.evidence_prompt('es')}")


@pytest.mark.parametrize("marks", [False, True])
def test_q_prompt_records_the_number_of_fragments(found, marks):
    found["wiki"] = [PAGE, FRAGMENT]
    turn, path = _input(found, marks=marks)
    entry = next(e for e in path if e["node"] == "Q_PROMPT")
    assert entry["attributes"]["fragments"] == len(turn.fragments) == (2 if marks else 0)


# The numbering cuts `plan.blocks` and replaces `plan.context` by their join.

def _joined(plan):
    return "\n\n".join(plan.blocks) == (plan.context or "")


def test_the_context_of_each_plan_is_its_blocks_joined():
    for plan in (tier1_plan([PAGE, FRAGMENT]), tier2_plan([FRAGMENT, PAGE]), data_plan()):
        assert _joined(plan)


@pytest.mark.parametrize("plan", [tier1_plan([PAGE]), tier2_plan([FRAGMENT]), data_plan()],
                         ids=["pages", "fragments", "data"])
def test_the_context_stays_the_blocks_joined_with_the_dataset_rows(plan):
    turn = _turn_with_plan(plan)
    catalog._inject_block(turn, "[datasets/dolar.md]\n| tipo | venta |\n|---|---|\n| MEP | 1200 |")
    catalog._inject_block(turn, "Datos disponibles en `plazo_fijo` (entidad):\n- Banco Galicia")
    assert _joined(turn.chosen_plan)
    preretrieval.compose_prompt(turn)
    assert len(turn.fragments) == len(plan.blocks) + 2


@pytest.mark.parametrize("question, wiki, docs, concepts", [
    ("¿A cuánto está el dólar MEP?", [PAGE], [], ["dolar"]),     # a page and the rows
    ("¿A cuánto está el dólar MEP?", [], [], []),                # the data plan, only the rows
    (QUESTION, [], [FRAGMENT], ["Cenicienta"]),                  # fragments, no rows
], ids=["pages_and_rows", "rows", "fragments"])
def test_the_input_workflow_leaves_the_context_as_the_blocks_joined(found, question, wiki, docs, concepts):
    found.update(wiki=wiki, docs=docs, concepts=concepts, vocab={"dolar", "MEP"}, source=_Datasets())
    turn, _ = _input(found, question, marks=True)
    assert turn.plan.blocks and _joined(turn.plan)
    assert len(turn.fragments) == len(turn.plan.blocks)
