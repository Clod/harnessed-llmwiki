"""Tests for domain/wiki_settings.py — load_wiki_language."""

import logging

import pytest

from domain.wiki_settings import (
    ConversationsConfig,
    conversations_config_from,
    load_wiki_language,
    read_conversations_config,
)

# ── Absent / missing config ───────────────────────────────────────────────────


def test_absent_config_file_returns_en(tmp_path) -> None:
    """No wiki_config.toml → default "en", no warning."""
    assert load_wiki_language(tmp_path) == "en"


def test_absent_wiki_section_returns_en(tmp_path) -> None:
    """Config file exists but has no [wiki] section → "en"."""
    (tmp_path / "wiki_config.toml").write_text('[assistant]\nsystem_prompt = "hello"\n', encoding="utf-8")
    assert load_wiki_language(tmp_path) == "en"


def test_absent_language_key_returns_en(tmp_path) -> None:
    """[wiki] section present but no language key → "en"."""
    (tmp_path / "wiki_config.toml").write_text("[wiki]\n", encoding="utf-8")
    assert load_wiki_language(tmp_path) == "en"


# ── Supported values ──────────────────────────────────────────────────────────


def test_language_en_returns_en(tmp_path) -> None:
    (tmp_path / "wiki_config.toml").write_text('[wiki]\nlanguage = "en"\n', encoding="utf-8")
    assert load_wiki_language(tmp_path) == "en"


def test_language_es_returns_es(tmp_path) -> None:
    (tmp_path / "wiki_config.toml").write_text('[wiki]\nlanguage = "es"\n', encoding="utf-8")
    assert load_wiki_language(tmp_path) == "es"


# ── Normalization (region variants) ──────────────────────────────────────────


@pytest.mark.parametrize("raw", ["ES", "es-AR", "es_ES"])
def test_region_variants_normalize_to_es(tmp_path, raw: str) -> None:
    (tmp_path / "wiki_config.toml").write_text(f'[wiki]\nlanguage = "{raw}"\n', encoding="utf-8")
    assert load_wiki_language(tmp_path) == "es"


# ── Unsupported language ──────────────────────────────────────────────────────


def test_unsupported_language_returns_en_with_warning(tmp_path, caplog: pytest.LogCaptureFixture) -> None:
    (tmp_path / "wiki_config.toml").write_text('[wiki]\nlanguage = "fr"\n', encoding="utf-8")
    with caplog.at_level(logging.WARNING):
        result = load_wiki_language(tmp_path)
    assert result == "en"
    assert caplog.records, "Expected a warning for unsupported language 'fr'"


# ── Malformed TOML ────────────────────────────────────────────────────────────


def test_malformed_toml_returns_en_with_warning(tmp_path, caplog: pytest.LogCaptureFixture) -> None:
    (tmp_path / "wiki_config.toml").write_text("{not valid toml", encoding="utf-8")
    with caplog.at_level(logging.WARNING):
        result = load_wiki_language(tmp_path)
    assert result == "en"
    assert caplog.records, "Expected a warning for malformed TOML"


# ── [conversations] ──────────────────────────────────────────────────────────

@pytest.mark.parametrize("section, enabled, days", [
    (None, False, 90), ({}, False, 90), ({"enabled": True}, True, 90), ({"enabled": True, "keep_days": 1}, True, 1),
    ({"enabled": "yes", "keep_days": 0}, False, 90), ({"keep_days": True}, False, 90), ("text", False, 90),
])
def test_the_screens_read_an_invalid_value_of_conversations_as_its_default(section, enabled, days):
    assert conversations_config_from(section) == ConversationsConfig(enabled, days)


def test_the_api_reads_conversations_from_the_file(tmp_path):
    assert read_conversations_config(tmp_path) == ConversationsConfig(False, 90)
    config = tmp_path / "wiki_config.toml"
    config.write_text("[conversations]\nenabled = true\nkeep_days = 30\n", encoding="utf-8")
    assert read_conversations_config(tmp_path) == ConversationsConfig(True, 30)


@pytest.mark.parametrize("text, reason", [
    ('[conversations]\nenabled = "yes"', "enabled"), ("[conversations]\nkeep_days = 0", "keep_days"),
    ("[conversations]\nkeep_days = 36501", "keep_days"), ("conversations = 1", "section"),
    ("[conversations", "could not read"),
])
def test_the_api_refuses_an_invalid_value_of_conversations(tmp_path, text, reason):
    (tmp_path / "wiki_config.toml").write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match=reason):
        read_conversations_config(tmp_path)
