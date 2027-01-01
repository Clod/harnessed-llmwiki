"""The user manuals match the interface they describe.

Specs: .trellis/tasks/12-03-user-manual/prd.md (A2, A3) for the English manual
(`docs/user_manual/`), .trellis/tasks/12-03-manual-usuario-es/prd.md (A2, A3) for the
Spanish one (`docs/manual_usuario/`). Every image a chapter shows exists, and every label
a numbered step tells the user to click, written in bold, is a message the interface
shows in the language of the manual: a msgid of `web/locale/messages.pot` for English, a
msgstr of `web/locale/es/LC_MESSAGES/messages.po` for Spanish (the msgid when the msgstr
is empty, since the interface then shows the English text).

The other direction: every button and setting of the templates is named in both manuals,
so a new control with no text in the manual fails.
The test reads the templates only: it does not see a text built in Python or JavaScript,
and it proves that the manual names a control, not that the description is correct.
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


TEMPLATES = ROOT / "web" / "templates"
# The controls: what a user clicks or sets. A link counts when it looks like a button.
_ATTRS = r'(?:[^>"]|"[^"]*")*'
_CONTROL = re.compile(rf"<(button|label|summary|a)\b({_ATTRS})>(.*?)</\1>", re.S)
_BUTTON_CLASS = re.compile(r'class="[^"]*\bbtn')
# A tag with its attributes: the tooltip of an element inside a label is not the text of the label.
_HTML_TAG = re.compile(rf"<(/?)([a-zA-Z][\w-]*){_ATTRS}>")
_TEXT = r""""(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'"""
_CALL = re.compile(rf"(?<![\w.])(_|gettext|ngettext|pgettext|npgettext)\(\s*({_TEXT})(?:\s*,\s*({_TEXT}))?"
                   rf"(?:\s*,\s*({_TEXT}))?")
_TRANS = re.compile(r"\{%-?\s*trans\b.*?%\}(.*?)\{%-?\s*endtrans\s*-?%\}", re.S)
_PLURALIZE = re.compile(r"\{%-?\s*pluralize\b.*?%\}")
_VARIABLE = re.compile(r"\{\{\s*(\w+)\s*\}\}")

# The controls that the manuals do not name, each with the reason.
NOT_IN_MANUAL = {
    "Close": "closes a dialog",
    "Dismiss": "closes a warning",
    "Hide": "closes a panel",
    "Line %(n)s": "a link to one line, written with its number",
    "Default value": "opens the value a setting has when the user sets none",
    "Go": "opens the path typed in the folder browser",
    "Reading…": "the text of a button while it works",
    "Downloading the images…": "the text of a button while it works",
    "%(active)s of %(total)s active": "a counter",
    "{n} of {total} selected": "a counter",
    "%(count)s file": "a counter",
}


def _control_messages(template: str) -> set[tuple[str | None, str, str | None]]:
    """`(context, msgid, plural)` of each translated text inside a control of `template`."""
    found = set()
    for control in _CONTROL.finditer(template):
        tag, attributes, inner = control.groups()
        if tag == "a" and not _BUTTON_CLASS.search(attributes):
            continue
        inner = _HTML_TAG.sub(r"<\1\2>", inner)
        for call in _CALL.finditer(inner):
            name, *texts = call.groups()
            texts = [t[1:-1].replace('\\"', '"').replace("\\'", "'") for t in texts if t]
            context = texts.pop(0) if name.startswith(("pg", "npg")) else None
            found.add((context, texts[0], texts[1] if name.startswith(("ng", "npg")) else None))
        for block in _TRANS.finditer(inner):
            forms = [" ".join(_VARIABLE.sub(r"%(\1)s", form).split()) for form in _PLURALIZE.split(block.group(1))]
            found.add((None, forms[0], forms[1] if len(forms) > 1 else None))
    return found


@cache
def _controls() -> frozenset[tuple[str | None, str, str | None]]:
    return frozenset().union(*(_control_messages(t.read_text(encoding="utf-8")) for t in TEMPLATES.glob("*.html")))


@cache
def _spanish() -> dict[tuple[str | None, str], list[str]]:
    """`(context, msgid)` → the Spanish forms of the message."""
    text = (LOCALE / "es" / "LC_MESSAGES" / "messages.po").read_text(encoding="utf-8")
    found = {}
    for entry in text.split("\n\n"):
        fields = {key: _join(block) for key, block in
                  re.findall(r'^(msgctxt|msgid|msgid_plural|msgstr(?:\[\d\])?) ((?:".*"\n?)+)', entry, re.M)}
        if "msgid" in fields:
            found[fields.get("msgctxt"), fields["msgid"]] = [v for k, v in fields.items()
                                                             if k.startswith("msgstr") and v]
    return found


@cache
def _manual_text(lang: str) -> str:
    return " ".join(" ".join(c.read_text(encoding="utf-8").split()) for la, c in CHAPTERS if la == lang)


def _is_named(lang: str, message: tuple[str | None, str, str | None]) -> bool:
    """Whether the manual of `lang` holds the text, as whole words: one of the two forms of a plural."""
    context, msgid, plural = message
    english = [msgid] + ([plural] if plural else [])
    forms = english if lang == "en" else _spanish().get((context, msgid)) or english
    for form in forms:
        text = " ".join(_placeholders_as_n(_HTML_TAG.sub("", form)).split())
        if re.search(rf"(?<!\w){re.escape(text)}(?!\w)", _manual_text(lang)):
            return True
    return False


@pytest.mark.parametrize("lang", MANUALS)
def test_the_manual_names_every_control_of_the_interface(lang):
    assert len(_controls()) > 100, "the controls of the templates were not read"
    missing = sorted(m[1] for m in _controls() if m[1] not in NOT_IN_MANUAL and not _is_named(lang, m))
    assert not missing, (f"controls that the {lang} manual does not name: {missing}. Describe each one in the "
                         "chapter of its screen, or add it to NOT_IN_MANUAL with its reason.")


def test_every_exception_is_still_a_control_that_a_manual_does_not_name():
    controls = {message[1]: message for message in _controls()}
    stale = sorted(msgid for msgid in NOT_IN_MANUAL
                   if msgid not in controls or all(_is_named(lang, controls[msgid]) for lang in MANUALS))
    assert not stale, f"remove from NOT_IN_MANUAL: {stale}"


def test_a_new_control_is_read_from_a_template():
    found = _control_messages(
        """<button title="{{ _('Tooltip') }}">{{ _("Do it") }}</button><a class="btn btn-sm" href="/">{{ _('Go on') }}</a>
        <a href="/">{{ _("A plain link") }}</a><label>{{ pgettext("tab", "Data") }} <input title="{{ _('Tip') }}"></label>
        <summary>{% trans count=n %}{{ count }} page{% pluralize %}{{ count }} pages{% endtrans %}</summary>""")
    assert found == {(None, "Do it", None), (None, "Go on", None), ("tab", "Data", None),
                     (None, "%(count)s page", "%(count)s pages")}
    assert not _is_named("en", (None, "Frobnicate the wiki", None))
