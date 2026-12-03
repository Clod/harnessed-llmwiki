"""The user manuals match the interface they describe.

Specs: .trellis/tasks/12-03-user-manual/prd.md (A2, A3) for the English manual
(`docs/user_manual/`), .trellis/tasks/12-03-manual-usuario-es/prd.md (A2, A3) for the
Spanish one (`docs/manual_usuario/`). Every image a chapter shows exists, and every label
a numbered step tells the user to click, written in bold, is a message the interface
shows in the language of the manual: a msgid of `web/locale/messages.pot` for English, a
msgstr of `web/locale/es/LC_MESSAGES/messages.po` for Spanish (the msgid when the msgstr
is empty, since the interface then shows the English text).
"""

import re
from functools import cache
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
LOCALE = ROOT / "web" / "locale"
IMAGE = re.compile(r"!\[[^\]]*\]\(([^)]+)\)", re.S)
STEP = re.compile(r"^\d+\. ")
BOLD = re.compile(r"\*\*([^*]+)\*\*")
STRING = re.compile(r'"((?:[^"\\]|\\.)*)"')
# Labels that are not messages of the catalog: GitHub writes the first one, and the
# second one is a literal of `web/templates/settings.html`.
NOT_IN_CATALOG = {"Code → Download ZIP", "?"}
MANUALS = {"en": ROOT / "docs" / "user_manual", "es": ROOT / "docs" / "manual_usuario"}
CHAPTERS = [(lang, c) for lang, folder in MANUALS.items()
            for c in sorted(folder.glob("[0-9][0-9]_*.md"))]


def _join(block: str) -> str:
    return "".join(STRING.findall(block)).replace('\\"', '"')


def _placeholders_as_n(message: str) -> str:
    return re.sub(r"%\(\w+\)s|\{\w+\}", "N", message)


@cache
def _messages(lang: str) -> frozenset[str]:
    """The messages the interface shows in `lang`, with each placeholder written as N."""
    if lang == "en":
        text = (LOCALE / "messages.pot").read_text(encoding="utf-8")
        found = {_join(b) for b in re.findall(r'^msgid(?:_plural)? ((?:".*"\n?)+)', text, re.M)}
    else:
        text = (LOCALE / lang / "LC_MESSAGES" / "messages.po").read_text(encoding="utf-8")
        found = set()
        for entry in text.split("\n\n"):
            ids = [_join(b) for b in re.findall(r'^msgid(?:_plural)? ((?:".*"\n?)+)', entry, re.M)]
            strs = [_join(b) for b in re.findall(r'^msgstr(?:\[\d\])? ((?:".*"\n?)+)', entry, re.M)]
            found.update(s for s in strs if s)
            if ids and not any(strs):
                found.update(ids)
    return frozenset(_placeholders_as_n(m) for m in found)


def _step_labels(chapter: Path) -> list[str]:
    """The bold texts of the numbered steps, each step joined into one line first, so a
    label wrapped over two lines is still checked."""
    steps: list[str] = []
    for line in chapter.read_text(encoding="utf-8").splitlines():
        if STEP.match(line):
            steps.append(line)
        elif steps and line.startswith("   ") and steps[-1] is not None:
            steps[-1] += " " + line.strip()
        elif steps and steps[-1] is not None:
            steps.append(None)
    return [" ".join(label.split()) for step in steps if step for label in BOLD.findall(step)]


@pytest.mark.parametrize("lang", MANUALS)
def test_the_manual_has_its_eleven_chapters(lang):
    folder = MANUALS[lang]
    chapters = [c for la, c in CHAPTERS if la == lang]
    assert len(chapters) == 11 and (folder / "README.md").is_file()
    readme = (folder / "README.md").read_text(encoding="utf-8")
    assert all(f"({c.name})" in readme for c in chapters)


def test_the_two_manuals_link_to_each_other():
    assert "../manual_usuario/README.md" in (MANUALS["en"] / "README.md").read_text(encoding="utf-8")
    assert "../user_manual/README.md" in (MANUALS["es"] / "README.md").read_text(encoding="utf-8")


@pytest.mark.parametrize(("lang", "chapter"), CHAPTERS, ids=lambda v: getattr(v, "stem", v))
def test_every_image_a_chapter_shows_exists_and_has_alt_text(lang, chapter):
    text = chapter.read_text(encoding="utf-8")
    images = IMAGE.findall(text)
    assert images, f"{chapter.name} shows no screenshot"
    for target in images:
        assert (chapter.parent / target).is_file(), f"{chapter.name}: {target} does not exist"
    assert "![]" not in text


@pytest.mark.parametrize(("lang", "chapter"), CHAPTERS, ids=lambda v: getattr(v, "stem", v))
def test_every_label_of_a_step_is_a_message_of_the_catalog(lang, chapter):
    messages = _messages(lang)
    missing = [label for label in _step_labels(chapter)
               if label not in NOT_IN_CATALOG and _placeholders_as_n(label) not in messages]
    assert not missing, f"{chapter.name}: labels not in the {lang} catalog: {missing}"
