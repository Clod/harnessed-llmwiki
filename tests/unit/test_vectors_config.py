"""`[vectors]` and the number of fragments in `wiki_config.toml`, and the end of a write."""

from __future__ import annotations

import pytest

from domain.chat import settings_writer as sw
from domain.chat.config import load_config
from domain.tools.wiki_fs import create_page
from domain.vectors import install
from domain.wiki_settings import VectorsConfig, load_vectors_config
from services import vectors
from services.wiki import open_wiki, save_page
from tests.helpers.embedding import FakeEmbedder


def write(path, text: str) -> None:
    (path / "wiki_config.toml").write_text(text, encoding="utf-8")


def test_the_defaults_are_no_vectors_by_keywords_and_six_and_four_fragments(tmp_path):
    for text in (None, "[assistant]\n", "[vectors]\nenabled = 1\nsearch = \"bm25\"\n"
                 "[pre_retrieval]\nwiki_fragments = 0\nsource_fragments = \"5\"\n"):
        if text:
            write(tmp_path, text)
        config = load_config(tmp_path)
        assert config.vectors == VectorsConfig(False, "lexical") == load_vectors_config(tmp_path)
        assert (config.wiki_fragments, config.source_fragments) == (6, 4)


def test_the_values_of_the_file_are_read(tmp_path):
    write(tmp_path, '[vectors]\nenabled = true\nsearch = "vector"\n'
                    "[pre_retrieval]\nwiki_fragments = 20\nsource_fragments = 1\n")
    config = load_config(tmp_path)
    assert config.vectors == VectorsConfig(True, "vector") == load_vectors_config(tmp_path)
    assert (config.wiki_fragments, config.source_fragments) == (20, 1)


def test_a_malformed_file_computes_no_vectors(tmp_path):
    write(tmp_path, "[vectors\n")
    assert load_vectors_config(tmp_path) == VectorsConfig()


@pytest.mark.parametrize("key, value, code", [
    ("pre_retrieval.wiki_fragments", "21", "not_fragments"),
    ("pre_retrieval.source_fragments", "x", "not_fragments"),
    ("vectors.search", "bm25", "unknown")])
def test_the_writer_refuses_an_invalid_value(key, value, code):
    assert sw.parse_form({key: value})[1] == {key: code}


@pytest.fixture
def wiki(tmp_path):
    wiki = open_wiki(tmp_path / "w")
    create_page(wiki.db_path, wiki.path, "/wiki/concepts/", "x", "X", "La reina y los zapatos. " * 20, [])
    return wiki


def test_the_embedding_model_is_not_asked_for_when_the_switch_is_off(wiki):
    assert vectors.update(wiki, lambda: pytest.fail("probed")) == 0


def test_update_computes_only_what_is_missing(wiki):
    write(wiki.path, "[vectors]\nenabled = true\n")
    embedder = FakeEmbedder()
    first = vectors.update(wiki, lambda: embedder)
    assert first == vectors.counts(wiki, embedder)[1] > 0
    assert vectors.update(wiki, lambda: embedder) == 0
    save_page(wiki, "concepts/x", "Otro texto sobre los enanos y las minas. " * 10, None)
    assert 0 < vectors.update(wiki, lambda: embedder) <= first


def test_a_missing_installation_is_a_line(wiki):
    write(wiki.path, "[vectors]\nenabled = true\n")
    lines = []
    assert vectors.update(wiki, lambda: None, lines.append) == 0
    assert len(lines) == 1 and "not installed" in str(lines[0])


def test_the_status_names_what_is_missing(monkeypatch):
    monkeypatch.setattr(install.store, "python_loads_extensions", lambda: False)
    assert install.status() == "unsupported"
    monkeypatch.setattr(install.store, "python_loads_extensions", lambda: True)
    monkeypatch.setattr(install.embedder, "is_installed", lambda: False)
    assert install.status() == "missing"


def test_the_installation_uses_its_own_file_and_model():
    steps = install.install_steps("/env/python", platform="linux")
    assert [step for step, _command in steps] == ["torch", "packages", "model"]
    assert str(install.REQUIREMENTS) in steps[1][1] and "domain.vectors.embedder" in steps[2][1][2]


def test_the_vectors_are_one_node_of_the_trace(wiki, monkeypatch):
    from domain import tracing

    nodes = []
    original = tracing.node

    def node(name, *args, **kwargs):
        nodes.append(name)
        return original(name, *args, **kwargs)

    monkeypatch.setattr(tracing, "node", node)
    embedder = FakeEmbedder()
    vectors.compute(wiki, embedder)
    vectors.compute(wiki, embedder)          # nothing is missing: no second node
    assert nodes == ["W_EMBED"]
