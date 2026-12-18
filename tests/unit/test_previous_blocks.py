"""The passages of the previous answer go to the next question (`previous_blocks`)."""

from types import SimpleNamespace

from domain.chat.preretrieval import RetrievalPlan, context_passage, previous_blocks, with_previous
from domain.verify.models import ContextPassage

PAGE = "[/wiki/concepts/hada-madrina.md]\nConvierte un zapallo en carruaje."
FRAGMENT = ContextPassage("La Cenicienta.pdf", "La carroza volverá a ser zapallo.")


def _answer(*context):
    return SimpleNamespace(role="assistant", content="Respuesta.", context=context)


def test_the_fragment_of_the_previous_answer_goes_again_and_the_page_found_again_does_not():
    prior = [SimpleNamespace(role="user", content="¿Lacayos?", context=()),
             _answer(context_passage(PAGE), FRAGMENT)]
    assert previous_blocks(prior, [PAGE]) == ["[La Cenicienta.pdf]\nLa carroza volverá a ser zapallo."]


def test_a_passage_sent_again_once_is_not_sent_a_third_time():
    resent = ContextPassage("La Cenicienta.pdf", "La carroza volverá a ser zapallo.", resent=True)
    assert previous_blocks([_answer(resent)], []) == []


def test_only_the_last_answer_counts():
    older = _answer(FRAGMENT)
    last = _answer(ContextPassage("datasets/plazo_fijo.md", "| clave | valor |", "query_dataset"))
    assert previous_blocks([older, last], []) == ["[datasets/plazo_fijo.md]\n| clave | valor |"]
    assert previous_blocks([], []) == [] and previous_blocks(None, []) == []


def test_with_previous_appends_the_blocks_and_leaves_a_refusal_alone():
    plan = RetrievalPlan("invoke", "curado", PAGE, False, (PAGE,))
    extra = ["[La Cenicienta.pdf]\nLa carroza volverá a ser zapallo."]
    joined = with_previous(plan, extra)
    assert joined.blocks == (PAGE, *extra) and joined.context == f"{PAGE}\n\n{extra[0]}"
    assert joined.tier == "curado"
    refuse = RetrievalPlan("refuse", None, None, False)
    assert with_previous(refuse, extra) is refuse and with_previous(plan, []) is plan
