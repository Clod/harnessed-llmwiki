"""A wiki with no git repository (a copied example): the history keeps the state from
before the first change. No model is used."""

from __future__ import annotations

import shutil

import pytest

from services import wiki as wiki_service
from tests.web.conftest import WIKI_ID


@pytest.fixture
def folder(home):
    """The `tales` wiki as a copy without its history."""
    root = home / WIKI_ID
    shutil.rmtree(root / ".git")
    shutil.rmtree(root / ".llmwiki" / "snapshots")
    return root


def test_the_first_deletion_can_be_undone_from_the_history(folder, client, wiki):
    assert client.post(f"/w/{WIKI_ID}/delete/concepts/prince", data={"title": "Prince"}).status_code == 303
    points = wiki_service.history(wiki)
    assert [c.message.split(":")[0] for c in points] == ["delete", "start of history"]
    assert points[-1].has_snapshot

    wiki_service.revert(wiki, points[-1].sha)
    assert "concepts/prince" in wiki_service.list_pages(wiki)


@pytest.mark.parametrize("remove_repo", [True, False], ids=["no repository", "a repository made before"])
def test_without_git_the_history_tab_opens_and_says_why_it_is_empty(home, client, monkeypatch, tmp_path, remove_repo):
    if remove_repo:
        shutil.rmtree(home / WIKI_ID / ".git")
    monkeypatch.setenv("PATH", str(tmp_path))
    deleted = client.post(f"/w/{WIKI_ID}/delete/concepts/prince", data={"title": "Prince"})
    assert deleted.status_code == 303
    for path in ("history", "history/list"):
        response = client.get(f"/w/{WIKI_ID}/{path}")
        assert response.status_code == 200
        assert "Git no está instalado" in response.text
    assert client.get(f"/w/{WIKI_ID}/history/page/concepts/cinderella").status_code == 200
