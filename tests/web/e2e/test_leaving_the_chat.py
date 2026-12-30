"""Leaving the reading screen while a chat turn runs: the turn ends in the server, and the
thread shows it when the user comes back. The model and the verifier are simulated; each one
waits for a gate that the test opens, so that no test depends on a time."""

from __future__ import annotations

import asyncio
import threading

import pytest
from playwright.sync_api import expect

from domain.verify import FakeVerifier
from domain.verify.verifier import lexical_overlap
from tests.web.e2e.server import serve
from tests.web.e2e.test_flows import CONCEPT, ask, goto

ANSWER = "Un plazo fijo UVA se ajusta por inflación. Los dragones pagan intereses mensuales en oro."
QUESTION = "¿Qué es un plazo fijo UVA?"


class Gate:
    """`reached` is set when the simulated work starts; the work ends when the test calls `open`."""

    def __init__(self) -> None:
        self.reached, self._open = threading.Event(), threading.Event()
        self.open = self._open.set

    def wait(self) -> None:
        self.reached.set()
        self._open.wait(20)

    async def wait_async(self) -> None:
        self.reached.set()
        while not self._open.is_set():
            await asyncio.sleep(0.02)


@pytest.fixture
def verifying():
    gate = Gate()
    yield gate
    gate.open()


@pytest.fixture
def live(tmp_path, verifying):
    def score(passage, sentence):
        verifying.wait()
        return lexical_overlap(passage, sentence)

    with serve(tmp_path, verifier=FakeVerifier(score)) as server:
        server.agents.agent_pre_retrieval.output = ANSWER
        yield server
        verifying.open()


def _ask_verified(page, live, gate):
    goto(page, live, f"pages/{CONCEPT}")
    page.locator("#verify-box").check()
    ask(page, QUESTION)
    expect(page.locator("#messages .a")).to_contain_text("Verificando las oraciones")
    assert gate.reached.wait(10)


def _stored(live):
    ((_key, messages),) = live.app.state.web.conversations.items()
    return messages


def _expect_marked(page):
    mark = page.locator("#messages .a mark.no-support")
    expect(mark).to_have_count(1)
    expect(mark).to_contain_text("dragones")
    expect(page.locator("#messages .a")).not_to_contain_text("Verificando las oraciones")


def test_the_marks_are_there_when_the_verification_ended_while_the_user_was_away(page, live, verifying):
    _ask_verified(page, live, verifying)
    goto(page, live, "history")
    page.wait_for_timeout(500)          # the server notices the closed connection
    verifying.open()
    page.wait_for_timeout(500)
    goto(page, live, f"pages/{CONCEPT}")
    _expect_marked(page)


def test_a_user_who_comes_back_during_the_verification_sees_it_end(page, live, verifying):
    _ask_verified(page, live, verifying)
    goto(page, live, "history")
    page.wait_for_timeout(500)
    goto(page, live, f"pages/{CONCEPT}")
    expect(page.locator("#messages .a")).to_have_count(1)
    expect(page.locator("#messages .a")).to_contain_text("Verificando las oraciones")
    verifying.open()
    _expect_marked(page)


def test_the_answer_is_there_when_the_user_left_before_it_arrived(page, live, verifying):
    verifying.open()
    gate, agent = Gate(), live.agents.agent_pre_retrieval
    run = agent.run

    async def slow(*args, **kwargs):
        await gate.wait_async()
        return await run(*args, **kwargs)

    agent.run = slow
    goto(page, live, f"pages/{CONCEPT}")
    ask(page, QUESTION)
    assert gate.reached.wait(10)
    goto(page, live, "history")
    page.wait_for_timeout(500)
    goto(page, live, f"pages/{CONCEPT}")
    expect(page.locator("#messages .q")).to_have_text(QUESTION)
    expect(page.locator("#messages .a .typing")).to_be_visible()
    gate.open()
    expect(page.locator("#messages .a")).to_contain_text("se ajusta por inflación")
    assert [m.role for m in _stored(live)] == ["user", "assistant"]


def test_a_second_question_during_the_verification_is_not_lost(page, live, verifying):
    _ask_verified(page, live, verifying)
    page.locator("#verify-box").uncheck()
    ask(page, "¿Y qué es una UVA?")
    expect(page.locator("#messages .a").nth(1)).to_contain_text("se ajusta por inflación")
    verifying.open()
    expect(page.locator("#messages .a").first.locator("mark.no-support")).to_have_count(1)
    messages = _stored(live)
    assert [m.role for m in messages] == ["user", "assistant", "user", "assistant"]
    assert messages[2].content == "¿Y qué es una UVA?"
    assert messages[1].verification is not None and messages[3].verification is None


def test_clear_during_the_verification_leaves_an_empty_conversation(page, live, verifying):
    _ask_verified(page, live, verifying)
    page.locator("#clear-btn").click()
    expect(page.locator("#messages .q")).to_have_count(0)
    verifying.open()
    page.wait_for_timeout(300)
    page.reload()
    expect(page.locator("#messages .q")).to_have_count(0)
    assert live.app.state.web.running == {} and not any(live.app.state.web.conversations.values())
