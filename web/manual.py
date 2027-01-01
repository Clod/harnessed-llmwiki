"""The chapters of the user manual, rendered for the Help screen.

The chapters are the files of `docs/user_manual/` and `docs/manual_usuario/`, read at each
request: no text is copied. A link between chapters stays in Help, and a link to another file
of the repository goes to GitHub. No FastAPI import.
"""

from __future__ import annotations

import html
import posixpath
import re
import urllib.parse
from dataclasses import dataclass
from pathlib import Path

import markdown

from web.render import sanitize_html

ROOT = Path(__file__).resolve().parents[1]
GITHUB = "https://github.com/Clod/harnessed-llmwiki/blob/master/"
# The folder of each manual under docs/, and its folder of images.
FOLDERS = {"en": ("user_manual", "images"), "es": ("manual_usuario", "imagenes")}
# The chapter that Help opens for the `section` of a screen; None: the list of wikis.
CHAPTER_OF = {None: 1, "read": 2, "ingest": 3, "data": 4, "vocabulary": 5, "tools": 6,
              "maintain": 7, "relations": 8, "history": 9, "settings": 10, "audit": 11}

_FILE = re.compile(r"(\d\d)_.*\.md")
_TITLE = re.compile(r"^# (?:\d+\.\s*)?(.+)$", re.M)
_HEADING = re.compile(r"<h([1-6])>(.*?)</h\1>", re.S)
_TAG = re.compile(r"<[^>]+>")
# Only the tags that hold an address. The text of a code block cannot match: its `<` is escaped.
_LINK_TAG = re.compile(r'<(a|img)\b[^>]*>')
_ADDRESS = re.compile(r'\s(href|src)="([^"]*)"')


@dataclass(frozen=True)
class Chapter:
    number: int
    title: str
    path: Path


def chapter_of(section: str | None) -> int:
    return CHAPTER_OF.get(section, CHAPTER_OF[None])


def chapters(lang: str) -> list[Chapter]:
    """The chapters of `lang` in order; none when the installation has no manual."""
    if lang not in FOLDERS:
        return []
    found = []
    for path in sorted((ROOT / "docs" / FOLDERS[lang][0]).glob("[0-9][0-9]_*.md")):
        title = _TITLE.search(path.read_text(encoding="utf-8"))
        found.append(Chapter(int(path.name[:2]), title.group(1).strip() if title else path.stem, path))
    return found


def anchor(heading: str) -> str:
    """The anchor GitHub gives to a heading, from its HTML, so a link works in both places."""
    text = html.unescape(_TAG.sub("", heading)).lower()
    return re.sub(r"[^\w\- ]", "", text).replace(" ", "-")


def image_path(lang: str, file: str) -> Path | None:
    """The image `file` of the manual of `lang`: only a name listed in its image folder."""
    if lang not in FOLDERS:
        return None
    folder = ROOT / "docs" / FOLDERS[lang][0] / FOLDERS[lang][1]
    if not folder.is_dir():
        return None
    return next((path for path in folder.iterdir() if path.name == file and path.is_file()), None)


def _address(lang: str, target: str) -> tuple[str, bool]:
    """The address in Help of the `target` of a chapter, and whether it opens in a new tab."""
    parts = urllib.parse.urlsplit(target)
    if parts.scheme in ("http", "https"):
        return target, True
    if parts.scheme or not parts.path:   # mailto: and an anchor of the same chapter
        return target, False
    folder, images = FOLDERS[lang]
    own = f"docs/{folder}"
    path = posixpath.normpath(posixpath.join(own, urllib.parse.unquote(parts.path)))
    fragment = f"#{parts.fragment}" if parts.fragment else ""
    directory, name = posixpath.split(path)
    if directory == f"{own}/{images}":
        return f"/help/images/{lang}/{urllib.parse.quote(name)}", False
    number = _FILE.fullmatch(name)
    if directory == own and number:
        return f"/help/{int(number.group(1))}{fragment}", False
    if path in {f"docs/{f}/README.md" for f, _images in FOLDERS.values()}:
        return "/help/1", False
    return GITHUB + urllib.parse.quote(path) + fragment, True


def _rewrite_tag(lang: str, tag: re.Match) -> str:
    new_tab = False

    def address(found: re.Match) -> str:
        nonlocal new_tab
        target, new_tab = _address(lang, html.unescape(found.group(2)))
        return f' {found.group(1)}="{html.escape(target)}"'

    # No `loading="lazy"`: an image has no size until it loads, so the jump to an anchor would land
    # short. A chapter has three images at most, served by the same computer.
    rewritten = _ADDRESS.sub(address, tag.group(0))
    return rewritten.replace("<a", '<a target="_blank" rel="noopener"', 1) if new_tab else rewritten


def render_chapter(lang: str, number: int) -> tuple[str, list[tuple[str, str]]] | None:
    """The HTML of a chapter and its sections, the `##` headings, as (anchor, title);
    None when there is no such chapter."""
    chapter = next((c for c in chapters(lang) if c.number == number), None)
    if chapter is None:
        return None
    rendered = sanitize_html(markdown.markdown(chapter.path.read_text(encoding="utf-8"),
                                               extensions=["tables", "fenced_code"]))
    sections: list[tuple[str, str]] = []

    def heading(found: re.Match) -> str:
        level, inner = found.group(1), found.group(2)
        slug = anchor(inner)
        if level == "2":
            sections.append((slug, html.unescape(_TAG.sub("", inner))))
        return f'<h{level} id="{slug}">{inner}</h{level}>'

    # The sanitizer removes `id`, so the anchors and the addresses are written after it.
    rendered = _HEADING.sub(heading, rendered)
    return _LINK_TAG.sub(lambda tag: _rewrite_tag(lang, tag), rendered), sections
