"""The Help screen: its routes and the link of the header."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.web.conftest import WIKI_ID
from tests.web.test_chat import ask, stream
from web import manual

WEB = Path(__file__).resolve().parents[2] / "web"
HELP_LINK = re.compile(r'<a class="btn btn-sm help-link"[^>]*?href="/help/(\d+)"')


def test_help_redirects_to_the_first_chapter(client):
    response = client.get("/help")
    assert response.status_code in (303, 307) and response.headers["location"] == "/help/1"


def test_help_shows_a_chapter_with_the_list_of_chapters_and_its_sections(en_client):
    response = en_client.get("/help/7")
    assert response.status_code == 200
    assert all(f'href="/help/{n}"' in response.text for n in range(1, 12))
    assert re.search(r'href="/help/7" aria-current="page"', response.text)
    assert 'href="#the-vector-search"' in response.text and 'id="the-vector-search"' in response.text


def test_the_language_switch_keeps_the_chapter(client, en_client):
    spanish, english = client.get("/help/5"), en_client.get("/help/5")
    assert '<h1 id="5-vocabulario-y-alias">' in spanish.text
    assert "5-vocabulario-y-alias" not in english.text and '<h1 id="5-vocabulary-and-aliases">' in english.text
    for response in (spanish, english):
        assert 'name="next" value="/help/5"' in response.text
    switched = en_client.post("/lang", data={"lang": "es", "next": "/help/5"})
    assert switched.headers["location"] == "/help/5"


def test_help_has_no_tabs_no_list_crumb_and_no_link_to_itself(client):
    text = client.get("/help/1").text
    assert 'class="tabs"' not in text and "/ wikis" not in text and "/ Ayuda" in text
    assert not HELP_LINK.search(text)


@pytest.mark.parametrize("path", ["/help/0", "/help/12", "/help/-1", "/help/abc",
                                  "/help/images/fr/01_1-picker.png", "/help/images/en/nothing.png",
                                  "/help/images/es/01_1-picker.png", "/help/images/en/%2e%2e",
                                  "/help/images/en/..%2F01_getting_started.md"])
def test_what_does_not_exist_is_a_404(client, path):
    assert client.get(path).status_code == 404


@pytest.mark.parametrize("lang", ["en", "es"])
def test_every_image_answers(client, lang):
    names = set()
    for chapter in manual.chapters(lang):
        rendered, _sections = manual.render_chapter(lang, chapter.number)
        names.update(re.findall(r'src="(/help/images/[^"]+)"', rendered))
    assert len(names) == 16
    for name in names:
        response = client.get(name)
        assert response.status_code == 200 and response.headers["content-type"] == "image/png", name


@pytest.mark.parametrize("path", ["/help", "/help/3"])
def test_an_installation_with_no_manual_says_so(client, monkeypatch, tmp_path, path):
    monkeypatch.setattr(manual, "ROOT", tmp_path)
    response = client.get(path)
    assert response.status_code == 200
    assert "El manual no está en esta instalación." in response.text
    assert manual.GITHUB + "docs/manual_usuario/README.md" in response.text


SCREENS = [("/", None), (f"/w/{WIKI_ID}/pages/concepts/prince", "read"),
           (f"/w/{WIKI_ID}/ingest", "ingest"), (f"/w/{WIKI_ID}/maintain", "maintain"),
           (f"/w/{WIKI_ID}/relations", "relations"), (f"/w/{WIKI_ID}/vocabulary", "vocabulary"),
           (f"/w/{WIKI_ID}/data", "data"), (f"/w/{WIKI_ID}/tools", "tools"),
           (f"/w/{WIKI_ID}/history", "history"), (f"/w/{WIKI_ID}/settings", "settings"),
           (f"/w/{WIKI_ID}/edit/concepts/prince", "read"), (f"/w/{WIKI_ID}/audit/c1", "audit")]


@pytest.mark.parametrize(("path", "section"), SCREENS)
def test_each_screen_links_to_its_chapter_in_a_new_tab(client, path, section):
    if section == "audit":
        stream(client, ask(client, "Who lost a slipper?"))
    response = client.get(path)
    assert response.status_code == 200
    links = HELP_LINK.findall(response.text)
    assert links == [str(manual.CHAPTER_OF[section])]
    tag = HELP_LINK.search(response.text).group(0)
    assert 'target="_blank"' in tag and 'rel="noopener"' in tag


def test_every_section_of_the_screens_has_a_chapter():
    found = set()
    for path in WEB.rglob("*.py"):
        found.update(a or b for a, b in re.findall(r'"section":\s*"(\w+)"|\bsection(?::\s*str)?\s*=\s*"(\w+)"',
                                                   path.read_text(encoding="utf-8")))
    assert "audit" in found and "read" in found
    assert found - {"help"} <= set(manual.CHAPTER_OF), "a screen has no chapter in CHAPTER_OF"
