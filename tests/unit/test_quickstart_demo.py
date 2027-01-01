"""The demo wiki that quickstart.py installs, over a temporary examples folder."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def quickstart(monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location("quickstart_demo_under_test", REPO_ROOT / "quickstart.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "EXAMPLES_DIR", tmp_path / "examples")
    return module


def test_the_demo_wiki_leaves_out_the_record_of_the_conversations(quickstart, tmp_path):
    index = tmp_path / "examples" / "tales" / ".llmwiki"
    index.mkdir(parents=True)
    record = [f"conversations.db{end}" for end in ("", "-wal", "-shm")]
    for name in ["index.db", *record]:
        (index / name).write_bytes(b"data")
    dest = quickstart.install_demo("tales", tmp_path / "home", assume_yes=True)
    assert (dest / ".llmwiki" / "index.db").is_file()
    assert not [name for name in record if (dest / ".llmwiki" / name).exists()]
