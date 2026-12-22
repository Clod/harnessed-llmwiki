"""The battery script, run with simulated agents and the fake verifier."""

import importlib.util
import json
from pathlib import Path

import pytest

from domain.tools.wiki_fs import create_page
from domain.verify import FakeVerifier
from services import chat
from services.wiki import open_wiki, save_page
from tests.unit.test_chat_context import BODY, tool_messages
from tests.unit.test_chat_context import agents as make_agents

REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def battery():
    spec = importlib.util.spec_from_file_location("verify_battery_under_test", REPO_ROOT / "scripts" / "verify_battery.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def wiki(tmp_path):
    wiki = open_wiki(tmp_path / "tales")
    create_page(wiki.db_path, wiki.path, "/wiki/concepts/", "cinderella", "Cinderella", BODY, [])
    save_page(wiki, "concepts/cinderella", BODY, None)
    return wiki


ANSWER = "Cinderella lost a glass slipper at the royal ball. The prince married a mermaid in Atlantis."


def test_the_question_file_ignores_comments_and_blank_lines(battery, tmp_path):
    path = tmp_path / "q.txt"
    path.write_text("# draft\n\nWho is Cinderella?\n  # indented comment\nWho is the prince?\n", encoding="utf-8")
    assert battery.read_questions(path) == ["Who is Cinderella?", "Who is the prince?"]


def test_the_shipped_question_file_has_about_ten_questions(battery):
    questions = battery.read_questions(REPO_ROOT / "scripts" / "verify_battery" / "finanzas-argentinas.txt")
    assert 9 <= len(questions) <= 14 and all(q.endswith("?") for q in questions)
    assert "DRAFT" in (REPO_ROOT / "scripts" / "verify_battery" / "finanzas-argentinas.txt").read_text(encoding="utf-8")


@pytest.mark.parametrize("mode", [chat.PRE_RETRIEVAL, chat.AGENT, chat.STREAMING])
async def test_every_mode_is_asked_runs_times_and_verified(battery, wiki, mode):
    agents = make_agents(ANSWER, tool_messages(), usage=(900, 40))
    results = await battery.run_battery(
        wiki, agents, FakeVerifier(), ["Who is Cinderella?"], mode=mode, runs=2, model="sim")
    assert [r["run"] for r in results] == [1, 2]
    first = results[0]
    assert first["mode"] == mode and first["verifier"] == "fake" and first["model"] == "sim"
    assert first["checked"] == 2 and first["unsupported"] == 1 and first["supported_share"] == 0.5
    bad = [s for s in first["sentences"] if not s["supported"]]
    assert [s["text"] for s in bad] == ["The prince married a mermaid in Atlantis."]
    assert "/wiki/concepts/cinderella.md" in first["context_pages"] or mode != chat.PRE_RETRIEVAL
    assert [(r["input_tokens"], r["output_tokens"]) for r in results] == [(900, 40)] * 2


async def test_a_failing_question_is_recorded_and_the_battery_goes_on(battery, wiki):
    class Broken(FakeVerifier):
        def entailment(self, pairs):
            raise RuntimeError("boom")

    results = await battery.run_battery(wiki, make_agents(ANSWER, tool_messages(), usage=(900, 40)), Broken(),
                                        ["Who is Cinderella?", "Who is the prince?"], mode=chat.AGENT, runs=1)
    assert [r["error"] for r in results] == ["RuntimeError: boom"] * 2
    # The model answered before the verification failed: its tokens were spent.
    assert [(r["input_tokens"], r["output_tokens"]) for r in results] == [(900, 40)] * 2
    summary = battery.render_summary(results)
    assert "all runs failed" in summary and "- Error: RuntimeError: boom" in summary
    assert summary.count("Mean tokens per run: 900.0 input, 40.0 output (runs counted: 1).") == 2
    assert "Tokens: 1,800 input, 80 output (runs counted: 2)." in summary


@pytest.mark.parametrize("mode", [chat.PRE_RETRIEVAL, chat.AGENT, chat.STREAMING])
async def test_a_failing_chat_call_has_no_tokens(battery, wiki, monkeypatch, mode):
    agents = make_agents(ANSWER, tool_messages(), usage=(900, 40))

    def fail(*args, **kwargs):
        raise RuntimeError("no connection")

    for agent in (agents.agent, agents.agent_pre_retrieval):
        monkeypatch.setattr(agent, "run", fail)
        monkeypatch.setattr(agent, "run_stream_events", fail)
    results = await battery.run_battery(wiki, agents, FakeVerifier(), ["Who is Cinderella?"], mode=mode, runs=1)
    assert results[0]["error"] == "RuntimeError: no connection"
    assert "input_tokens" not in results[0] and "output_tokens" not in results[0]
    summary = battery.render_summary(results)
    assert "tokens" not in summary.lower() and "## Total" not in summary


async def test_a_battery_of_refusals_reports_its_tokens(battery, wiki):
    """The code refuses before it calls the model: 0 tokens, shown and counted."""
    results = await battery.run_battery(
        wiki, make_agents("should not run", usage=(7, 7)), FakeVerifier(),
        ["Will it rain tomorrow in Rosario?"], mode=chat.PRE_RETRIEVAL, runs=2)
    assert [(r["input_tokens"], r["output_tokens"]) for r in results] == [(0, 0)] * 2
    summary = battery.render_summary(results)
    assert "no sentence to verify" in summary
    assert "Mean tokens per run: 0.0 input, 0.0 output (runs counted: 2)." in summary
    assert "## Total" in summary and "Mean supported share" not in summary


async def test_the_files_hold_one_line_per_run_and_a_summary_per_question(battery, wiki, tmp_path):
    results = await battery.run_battery(
        wiki, make_agents(ANSWER, tool_messages()), FakeVerifier(),
        ["Who is Cinderella?", "Will it rain tomorrow in Rosario?"], mode=chat.PRE_RETRIEVAL, runs=2)
    path = tmp_path / "out.jsonl"
    battery.write_jsonl(results, path)
    lines = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert len(lines) == 4 and lines[0]["question"] == "Who is Cinderella?"

    summary = battery.render_summary(results)
    assert "## Who is Cinderella?" in summary and "Supported: 50% of 4 sentences." in summary
    assert "- The prince married a mermaid in Atlantis. (2/2)" in summary
    assert "## Will it rain tomorrow in Rosario?" in summary and "no sentence to verify" in summary
    assert "Mean supported share over 1 questions: 50%." in summary


def test_an_empty_result_list_has_a_summary(battery):
    assert "No results." in battery.render_summary([])


def result(question, tokens=None, *, checked=0, error=None):
    """One result as `run_battery` writes it; without `tokens`, as it was before the battery had them."""
    record = {"question": question, "mode": chat.AGENT, "run": 1, "model": "sim", "verifier": "fake", "threshold": 0.5}
    if tokens:
        record |= {"input_tokens": tokens[0], "output_tokens": tokens[1]}
    if error:
        return {**record, "error": error}
    sentences = [{"text": f"Sentence {i}.", "supported": True} for i in range(checked)]
    return {**record, "checked": checked, "supported": checked, "sentences": sentences}


def test_the_means_and_the_totals_count_every_run_with_tokens(battery):
    summary = battery.render_summary([
        result("Answered?", (1000, 50), checked=2),
        result("Answered?", (2001, 101), checked=2),
        result("Answered?", error="RuntimeError: no connection"),   # the chat failed: not counted
        result("Refused by the model?", (300, 10)),
        result("Not verified?", (500, 30), error="RuntimeError: boom"),
    ])
    answered, refused, not_verified = summary.split("\n## ")[1:4]
    assert "Mean tokens per run: 1,500.5 input, 75.5 output (runs counted: 2)." in answered
    assert "no sentence to verify" in refused
    assert "Mean tokens per run: 300.0 input, 10.0 output (runs counted: 1)." in refused
    assert "Mean tokens per run: 500.0 input, 30.0 output (runs counted: 1)." in not_verified
    total = summary.split("## Total")[1]
    assert "Mean supported share over 1 questions: 100%." in total
    assert ("Tokens: 3,801 input, 191 output (runs counted: 4). "
            "Mean per run: 950.2 input, 47.8 output.") in total


def test_results_without_the_token_fields_still_have_a_summary(battery):
    old = [result("Answered?", checked=2), result("Refused?")]
    summary = battery.render_summary(old)
    assert "Mean supported share over 1 questions: 100%." in summary and "tokens" not in summary.lower()

    mixed = battery.render_summary([*old, result("Answered?", (1000, 50), checked=2)])
    assert "Tokens: 1,000 input, 50 output (runs counted: 1)." in mixed
