"""The chapters of the user manual as Help renders them (`web/manual.py`)."""

from __future__ import annotations

import html
import re
import urllib.parse

import pytest

from web import i18n, manual

LANGS = list(i18n.LANGUAGES)
ATTRIBUTE = re.compile(r'<(?:a|img)\b[^>]*?\s(?:href|src)="([^"]*)"')


def every_chapter():
    return [(lang, chapter.number) for lang in LANGS for chapter in manual.chapters(lang)]


def targets(lang, number):
    rendered, _sections = manual.render_chapter(lang, number)
    return [urllib.parse.unquote(html.unescape(t)) for t in ATTRIBUTE.findall(rendered)]


def ids(lang, number):
    return re.findall(r'<h[1-6] id="([^"]*)"', manual.render_chapter(lang, number)[0])


def test_every_interface_language_has_its_eleven_chapters():
    assert set(manual.FOLDERS) == set(i18n.LANGUAGES)
    for lang in LANGS:
        chapters = manual.chapters(lang)
        assert [c.number for c in chapters] == list(range(1, 12))
        assert all(c.title and not c.title[0].isdigit() for c in chapters)
    assert manual.chapters("en")[0].title == "Getting started"
    assert manual.chapters("es")[0].title == "Primeros pasos"


@pytest.mark.parametrize(("lang", "number"), every_chapter())
def test_every_chapter_renders_with_unique_anchors(lang, number):
    rendered, sections = manual.render_chapter(lang, number)
    assert "<h1 id=" in rendered and sections
    found = ids(lang, number)
    assert len(found) == len(set(found))
    assert {anchor for anchor, _title in sections} <= set(found)
    assert "![" not in re.sub(r"<pre>.*?</pre>", "", rendered, flags=re.S)


@pytest.mark.parametrize(("lang", "number"), every_chapter())
def test_every_internal_link_anchor_and_image_exists(lang, number):
    for target in targets(lang, number):
        path, _hash, anchor = target.partition("#")
        if path.startswith("/help/images/"):
            _empty, _help, _images, image_lang, name = path.split("/")
            assert image_lang == lang and manual.image_path(lang, name), target
        elif path.startswith("/help/") or not path:
            to = int(path.removeprefix("/help/")) if path else number
            assert to in range(1, 12), target
            assert not anchor or anchor in ids(lang, to), target
        else:
            assert path.startswith(("http://", "https://")), f"a relative link is left: {target}"


@pytest.mark.parametrize(("lang", "number"), every_chapter())
def test_a_link_to_another_file_goes_to_github_and_the_file_exists(lang, number):
    rendered = manual.render_chapter(lang, number)[0]
    for tag in re.findall(r"<a\b[^>]*>", rendered):
        href = urllib.parse.unquote(html.unescape(re.search(r'href="([^"]*)"', tag).group(1)))
        if href.startswith(("http:", "https:")):
            assert 'target="_blank"' in tag and 'rel="noopener"' in tag, tag
        else:
            assert "target=" not in tag, tag
        if href.startswith(manual.GITHUB):
            path = href.removeprefix(manual.GITHUB).partition("#")[0]
            assert (manual.ROOT / path).is_file(), href


def test_the_anchor_follows_github():
    assert manual.anchor("When it says «This Python cannot run it»") == "when-it-says-this-python-cannot-run-it"
    assert manual.anchor("La <code>búsqueda</code> vectorial") == "la-búsqueda-vectorial"
    assert manual.anchor("Questions &amp; answers") == "questions--answers"


def test_the_links_of_a_chapter_are_rewritten_and_the_code_is_left_alone(tmp_path, monkeypatch):
    folder = tmp_path / "docs" / "user_manual"
    (folder / "images").mkdir(parents=True)
    (folder / "images" / "a.png").write_bytes(b"png")
    (folder / "01_one.md").write_text(
        "# 1. One\n\n## Part\n\n[a](02_two.md#x) [b](#part) [c](README.md) [d](../manual_usuario/README.md) "
        "[e](../../INSTALLER.md) [f](https://example.org)\n\n![i](images/a.png)\n\n"
        '```\n<a href="02_two.md"> src="images/a.png"\n```\n\n`href="02_two.md"`\n', encoding="utf-8")
    (folder / "02_two.md").write_text("# 2. Two\n\n## X\n", encoding="utf-8")
    monkeypatch.setattr(manual, "ROOT", tmp_path)
    rendered, sections = manual.render_chapter("en", 1)
    assert sections == [("part", "Part")]
    assert re.findall(r'<a\b[^>]*?href="([^"]*)"', rendered) == [
        "/help/2#x", "#part", "/help/1", "/help/1", manual.GITHUB + "INSTALLER.md", "https://example.org"]
    assert 'src="/help/images/en/a.png"' in rendered and 'loading="lazy"' not in rendered
    assert 'src="images/a.png"' in rendered and 'href="02_two.md"' in rendered   # the code keeps its text


def test_a_missing_chapter_or_folder(tmp_path, monkeypatch):
    assert manual.render_chapter("en", 12) is None
    monkeypatch.setattr(manual, "ROOT", tmp_path)
    assert manual.chapters("en") == [] and manual.render_chapter("en", 1) is None
    assert manual.image_path("en", "a.png") is None


@pytest.mark.parametrize("name", ["..", "../README.md", "../01_getting_started.md", "x/../01_1-picker.png",
                                  "/etc/passwd", "nothing.png", ""])
def test_an_image_name_that_is_not_in_the_folder_is_refused(name):
    assert manual.image_path("en", name) is None


def test_an_image_of_the_folder_is_found_only_in_its_language():
    assert manual.image_path("en", "01_1-picker.png").is_file()
    assert manual.image_path("es", "01_1-picker.png") is None
    assert manual.image_path("fr", "01_1-picker.png") is None
