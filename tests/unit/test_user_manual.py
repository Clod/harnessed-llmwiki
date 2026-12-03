"""The user manual (`docs/user_manual/`) matches the interface it describes.

Spec: .trellis/tasks/12-03-user-manual/prd.md (A2, A3). Every image a chapter shows
exists, and every label a numbered step tells the user to click, written in bold,
is a message of the English catalog (`web/locale/messages.pot`).
"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
MANUAL = ROOT / "docs" / "user_manual"
CHAPTERS = sorted(MANUAL.glob("[0-9][0-9]_*.md"))
IMAGE = re.compile(r"!\[[^\]]*\]\(([^)]+)\)", re.S)
STEP = re.compile(r"^\d+\. ")
BOLD = re.compile(r"\*\*([^*]+)\*\*")
# Labels that are not messages of the catalog: GitHub writes the first one, and the
# second one is a literal of `web/templates/settings.html`.
NOT_IN_CATALOG = {"Code → Download ZIP", "?"}


def _messages() -> set[str]:
    """The English messages of the catalog, with each placeholder written as N."""
    text = (ROOT / "web" / "locale" / "messages.pot").read_text(encoding="utf-8")
    messages = set()
    for block in re.findall(r'^msgid(?:_plural)? ((?:".*"\n?)+)', text, re.M):
        message = "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', block)).replace('\\"', '"')
        messages.add(re.sub(r"%\(\w+\)s|\{\w+\}", "N", message))
    return messages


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


def test_the_manual_has_its_eleven_chapters():
    assert len(CHAPTERS) == 11 and (MANUAL / "README.md").is_file()
    readme = (MANUAL / "README.md").read_text(encoding="utf-8")
    assert all(f"({c.name})" in readme for c in CHAPTERS)


@pytest.mark.parametrize("chapter", CHAPTERS, ids=lambda c: c.stem)
def test_every_image_a_chapter_shows_exists_and_has_alt_text(chapter):
    text = chapter.read_text(encoding="utf-8")
    images = IMAGE.findall(text)
    assert images, f"{chapter.name} shows no screenshot"
    for target in images:
        assert (chapter.parent / target).is_file(), f"{chapter.name}: {target} does not exist"
    assert "![]" not in text


@pytest.mark.parametrize("chapter", CHAPTERS, ids=lambda c: c.stem)
def test_every_label_of_a_step_is_a_message_of_the_catalog(chapter):
    messages = _messages()
    missing = [label for label in _step_labels(chapter)
               if label not in NOT_IN_CATALOG and label not in messages]
    assert not missing, f"{chapter.name}: labels not in web/locale/messages.pot: {missing}"
