"""The warning about the files of the subfolders of sources/, which the wiki does not
read: shown once the user chooses the wiki, until the user dismisses it."""

from __future__ import annotations

from services import ingest
from tests.web.conftest import WIKI_ID
from tests.web.test_ingest import lines_of

WARNING = "nested-warning"


def _choose(client):
    """Choose the wiki as the list of wikis does, and return the first screen."""
    return client.get(f"/w/{WIKI_ID}/?opened=1", follow_redirects=True).text


def _drop(wiki, *names):
    for name in names:
        (wiki.sources_dir / name).parent.mkdir(parents=True, exist_ok=True)
        (wiki.sources_dir / name).write_text(f"# {name}\n", encoding="utf-8")


def test_choosing_the_wiki_warns_about_the_files_of_the_subfolders(client, wiki):
    _drop(wiki, "a/notes.md", "b/notes.md")
    html = _choose(client)
    assert WARNING in html
    assert "2 archivos en subcarpetas de sources/ no se leen: a/notes.md, b/notes.md." in html
    assert f'hx-post="/w/{WIKI_ID}/nested/dismiss"' in html
    assert "unprocessed-warning" not in html
    assert WARNING in client.get(f"/w/{WIKI_ID}/maintain").text


def test_dismiss_hides_the_warning_until_the_wiki_is_chosen_again(client, wiki):
    _drop(wiki, "a/notes.md")
    _choose(client)
    response = client.post(f"/w/{WIKI_ID}/nested/dismiss")
    assert response.status_code == 200 and response.text == ""
    assert WARNING not in client.get(f"/w/{WIKI_ID}/maintain").text
    assert WARNING in _choose(client)


def test_a_scan_looks_the_subfolders_up_again(client, wiki, monkeypatch):
    _drop(wiki, "a/notes.md")
    _choose(client)
    (wiki.sources_dir / "a" / "notes.md").rename(wiki.sources_dir / "notes.md")
    _drop(wiki, "b/other.md")
    monkeypatch.setattr(ingest, "scan_sources", lambda *a, progress, **k: [])
    lines_of(client, client.post(f"/w/{WIKI_ID}/scan"))
    html = client.get(f"/w/{WIKI_ID}/maintain").text
    assert "1 archivo en una subcarpeta de sources/ no se lee: b/other.md." in html
