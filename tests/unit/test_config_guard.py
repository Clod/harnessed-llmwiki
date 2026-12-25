"""Tests for config.require_llm_config — the fail-fast LLM-config guard."""

import pytest

from config import LOCAL_KEY, Settings, key_for, require_llm_config


def test_passes_when_fully_configured() -> None:
    # Should not raise.
    require_llm_config("http://localhost:11434/v1", "key", "model", purpose="chat")


def test_raises_when_all_missing() -> None:
    with pytest.raises(RuntimeError) as exc:
        require_llm_config("", "", "", purpose="chat")
    msg = str(exc.value)
    assert "LLM_BASE_URL" in msg
    assert "LLM_API_KEY" in msg
    assert "LLM_MODEL" in msg


def test_raises_on_single_missing_field() -> None:
    with pytest.raises(RuntimeError) as exc:
        require_llm_config("http://x", "key", "", purpose="ingestion")
    # The "Missing:" line lists only the actually-missing var (the "What:"
    # guidance below it always names all three, so check the Missing line only).
    missing_line = next(ln for ln in str(exc.value).splitlines() if "Missing:" in ln)
    assert "LLM_MODEL" in missing_line
    assert "LLM_BASE_URL" not in missing_line
    assert "LLM_API_KEY" not in missing_line


def test_whitespace_only_counts_as_missing() -> None:
    with pytest.raises(RuntimeError):
        require_llm_config("   ", "key", "model", purpose="chat")


def test_message_states_where_and_what() -> None:
    with pytest.raises(RuntimeError) as exc:
        require_llm_config("", "key", "model", purpose="chat")
    msg = str(exc.value)
    assert ".env" in msg          # where
    assert "set LLM_" in msg      # what
    assert ".env.example" in msg  # how to start from scratch
    assert "chat" in msg          # the purpose is named


# ── A model of this computer needs no key ─────────────────────────────────────


@pytest.mark.parametrize("url", ["http://localhost:11434/v1", "http://127.0.0.1:1234/v1",
                                 "http://[::1]:8080/v1", "HTTP://LOCALHOST/v1"])
@pytest.mark.parametrize("blank", ["", "  "])
def test_a_blank_key_of_a_local_model_is_filled_in(url, blank) -> None:
    assert key_for(url, blank) == LOCAL_KEY
    require_llm_config(url, key_for(url, blank), "model", purpose="chat")


@pytest.mark.parametrize("url", ["https://openrouter.ai/api/v1", "http://192.168.0.10:11434/v1",
                                 "https://localhost.example.com/v1", "https://example.com/localhost", "", "http://[bad"])
def test_a_blank_key_of_another_service_stays_blank(url) -> None:
    assert key_for(url, "") == ""


def test_a_key_the_user_wrote_is_kept() -> None:
    assert key_for("http://localhost:11434/v1", "typed") == "typed"


def test_the_filled_key_does_not_reach_a_hosted_vision_model() -> None:
    local = {"LLM_BASE_URL": "http://localhost:11434/v1", "LLM_API_KEY": "", "LLM_MODEL": "m",
             "WIKI_LLM_BASE_URL": "", "WIKI_LLM_API_KEY": "", "VISION_API_KEY": ""}
    assert Settings(_env_file=None, **local, VISION_BASE_URL="").vision()[1] == LOCAL_KEY
    assert Settings(_env_file=None, **local, VISION_BASE_URL="https://eye.invalid/v1").vision()[1] == ""
