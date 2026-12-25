"""The text of a web page, as Markdown, for the user to edit before it is ingested.

`extract_page` takes the HTML that `web_fetch.fetch` downloaded and returns its title, its
main text and what the user should know about it. No network and no model.

The page is parsed and never executed: only its text is kept. Before trafilatura extracts
the main text, `_drop_hidden` removes the elements that the HTML itself declares hidden,
because a page can carry a sentence that its visitors do not see and that a model would
read. Two cases are not detected: a class hidden in an external style sheet, and text of the
color of its background. The user sees both in the editor, as plain text.

`suspicious_lines` marks the lines that read like an instruction for a model. It is an aid
for the person who edits, not a guarantee: it finds the expressions of `_PATTERNS` and
misses the others.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import trafilatura
from lxml import etree  # pyright: ignore[reportAttributeAccessIssue]  # a compiled module without stubs
from lxml import html as lxml_html

from domain.i18n import get_locale
from domain.messages import M_

from .web_fetch import Download, WebPageError

# Below this many characters, the page has almost no text: it probably builds its content
# with JavaScript.
MIN_TEXT = 200
# In bytes. The editor returns the text in a field of a form (multipart, so an accent takes
# two bytes and not six), and Starlette refuses a field of more than 1 MB.
MAX_TEXT = 900_000
# What the editor shows of the removed passages.
MAX_HIDDEN_SHOWN = 50
MAX_PASSAGE = 500


@dataclass(frozen=True)
class SuspiciousLine:
    """A line of the text that reads like an instruction for a model (`number` from 1)."""

    number: int
    text: str


@dataclass(frozen=True)
class PageText:
    """The main text of a web page. `hidden` holds the passages that the page hid from its
    visitors and that were removed; with `mostly_hidden`, the page hides most of its text
    and nothing was removed. `invisible` counts the invisible characters that were removed."""

    title: str
    markdown: str
    hidden: tuple[str, ...] = ()
    mostly_hidden: bool = False
    invisible: int = 0


# ── Decoding ─────────────────────────────────────────────────────────────────

_META_CHARSET = re.compile(rb"<meta[^>]+charset\s*=\s*[\"']?\s*([\w.:-]+)", re.IGNORECASE)
_XML_DECLARATION = re.compile(r"^\s*<\?xml[^>]*\?>")
# Unicode tags and the marks that change the direction of a text: they hide or disguise
# text, so they are counted. The others are common in clean pages and are only removed.
_DISGUISE = re.compile("[\U000e0000-\U000e007f\u202a-\u202e\u2066-\u2069]")
_BLANK = re.compile("[\u200b\u2060-\u2064\ufeff\u00ad\x00]")


def _decode(page: Download) -> str:
    """The text of the page: the charset of the header, then the one the page declares,
    then UTF-8, then cp1252."""
    declared = _META_CHARSET.search(page.body[:4096])
    for charset in (page.charset, declared.group(1).decode("ascii", "ignore") if declared else None, "utf-8"):
        if charset:
            try:
                return page.body.decode(charset)
            except (LookupError, UnicodeDecodeError):
                continue
    return page.body.decode("cp1252", errors="replace")


# ── Hidden text ──────────────────────────────────────────────────────────────

_HIDING = re.compile(
    r"display\s*:\s*none|visibility\s*:\s*hidden"
    r"|(?:font-size|opacity)\s*:\s*0*\.?0+(?:px|em|rem|pt|%)?\s*(?:!important\s*)?(?:;|$)"
    r"|(?:left|top|text-indent)\s*:\s*-\d{3,}", re.IGNORECASE)
_CSS_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)
# A block such as `@media print { … }`: what it hides can be visible on the screen.
_AT_BLOCK = re.compile(r"@[^{};]+\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}")
_CSS_RULE = re.compile(r"([^{}]+)\{([^{}]*)\}")
_ONE_CLASS = re.compile(r"\.([\w-]+)$")


def _hidden_classes(tree) -> set[str]:
    """The classes that a `<style>` of the page hides with a rule of their own (`.x {…}`)."""
    css = _AT_BLOCK.sub("", _CSS_COMMENT.sub("", "\n".join(s.text or "" for s in tree.iter("style"))))
    classes: set[str] = set()
    for selectors, declarations in _CSS_RULE.findall(css):
        if _HIDING.search(declarations.strip()):
            classes.update(m.group(1) for s in selectors.split(",") if (m := _ONE_CLASS.match(s.strip())))
    return classes


def _squeeze(text: str) -> str:
    return " ".join(text.split())


def _drop_hidden(tree) -> tuple[tuple[str, ...], bool]:
    """Remove from `tree` the elements that the HTML declares hidden. Returns the removed
    passages and whether the page hides most of its text. In that case nothing is removed:
    a page that shows its article with a script declares the whole article hidden."""
    classes = _hidden_classes(tree)
    for style in list(tree.iter("style")):     # a caption can hold one, and it is not text
        style.drop_tree()
    body = tree.find(".//body")
    if body is None:
        return (), False
    found: list = []
    inside: set = set()
    for element in body.iterdescendants(etree.Element):
        if element.getparent() in inside:
            inside.add(element)     # goes with its hidden ancestor
        elif ("hidden" in element.attrib or _HIDING.search((element.get("style") or "").strip())
              or classes & set((element.get("class") or "").split())):
            inside.add(element)
            found.append(element)
    passages = [_squeeze(e.text_content()) for e in found]
    if sum(map(len, passages)) * 2 > len(_squeeze(body.text_content())):
        return (), True
    for element in found:
        element.drop_tree()
    shown = [p if len(p) <= MAX_PASSAGE else f"{p[:MAX_PASSAGE]}…" for p in passages if p]
    return tuple(shown[:MAX_HIDDEN_SHOWN]), False


# ── Images ───────────────────────────────────────────────────────────────────

def _mark(n: int) -> str:
    return f"LLMWIKIIMAGE{n:04d}X"


_MARK = re.compile(r"LLMWIKIIMAGE(\d{4,})X")


def _image_text(alt: str, caption: str) -> str:
    """The alternative text and the caption of an image, without repeating either."""
    alt, caption = (_squeeze(t).replace("[", "(").replace("]", ")") for t in (alt, caption))
    if alt and caption and alt.rstrip(".").lower() in caption.lower():
        alt = ""
    return f"{alt.rstrip('.')}. {caption}" if alt and caption else alt or caption


def _mark_images(tree) -> list[str]:
    """Replace each image with a mark that the extraction does not alter, and return the
    text of each mark. trafilatura drops the captions and escapes the brackets, so the line
    of the image is written after the extraction. An image with neither alternative text nor
    caption leaves no mark."""
    texts: list[str] = []

    def mark(text: str) -> str:
        texts.append(text)
        return _mark(len(texts) - 1)

    for figure in list(tree.iter("figure")):
        images = list(figure.iter("img"))
        if not images or next(figure.iter("table", "pre"), None) is not None:
            continue
        caption = next(figure.iter("figcaption"), None)
        text = _image_text("; ".join(filter(None, (_squeeze(i.get("alt") or "") for i in images))),
                           caption.text_content() if caption is not None else "")
        for child in list(figure):
            figure.remove(child)
        figure.tag, figure.text = "p", mark(text) if text else None
    for image in list(tree.iter("img")):
        text = _image_text(image.get("alt") or "", "")
        image.tail = (f" {mark(text)} " if text else "") + (image.tail or "")
        image.drop_tag()
    return texts


# ── What is not text of the article ──────────────────────────────────────────

_REFERENCE = re.compile(r"\[[^\[\]]{1,24}\]$")


def _drop_furniture(tree) -> None:
    """Remove what is not read as text: scripts, embedded pages, drawings, and the marks of a
    wiki or an encyclopedia (the number of a note, whose list the extraction leaves out, and
    the link that edits a section)."""
    for element in list(tree.iter("script", "noscript", "template", "iframe", "svg")):
        element.drop_tree()
    for element in list(tree.iter("sup")):
        if _REFERENCE.match(_squeeze(element.text_content())):
            element.drop_tree()
    for element in tree.find_class("mw-editsection"):
        element.drop_tree()


# ── The page ─────────────────────────────────────────────────────────────────

def extract_page(page: Download, language: str) -> PageText:
    """The main text of `page` in Markdown. `language` is the language of the wiki: the lines
    in the place of the images are written in it. Raises `WebPageError` when the page has
    almost no text."""
    source = _XML_DECLARATION.sub("", _decode(page))
    invisible = len(_DISGUISE.findall(source))
    source = _BLANK.sub("", _DISGUISE.sub("", source))
    try:
        tree = lxml_html.document_fromstring(source)
    except (etree.ParserError, ValueError) as exc:
        raise _no_text() from exc
    # An entity such as `&#x202e;` becomes a character only after the parse.
    invisible += len(_DISGUISE.findall(tree.text_content()))
    metadata = trafilatura.extract_metadata(source, default_url=page.url)
    _drop_furniture(tree)
    hidden, mostly_hidden = _drop_hidden(tree)
    images = _mark_images(tree)
    markdown = trafilatura.extract(
        lxml_html.tostring(tree, encoding="unicode"), url=page.url, output_format="markdown",
        include_comments=False, include_tables=True, include_formatting=True) or ""
    if len(_MARK.sub("", markdown).strip()) < MIN_TEXT:
        raise _no_text()
    markdown = _BLANK.sub("", _DISGUISE.sub("", markdown))
    label = get_locale(language).image_not_included
    markdown = _MARK.sub(lambda m: label.format(text=images[int(m.group(1))]), markdown)
    markdown = re.sub(r"\n{3,}", "\n\n", markdown).strip()
    title = _squeeze((metadata.title if metadata else None) or "")
    if title and not markdown.startswith("# "):
        markdown = f"# {title}\n\n{markdown}"
    if len(markdown.encode()) > MAX_TEXT:
        raise WebPageError(M_("The text of the page is larger than %(n)s KB.", n=MAX_TEXT // 1000))
    return PageText(title, markdown, hidden, mostly_hidden, invisible)


def _no_text() -> WebPageError:
    return WebPageError(M_("Almost no text was found. The page may build its content with JavaScript, "
                           "or show it only after a login."))


# ── Suspicious lines ─────────────────────────────────────────────────────────

_PATTERNS = re.compile("|".join((
    # "ignore the previous instructions", "disregard all prior rules"
    r"\b(?:ignore|disregard|forget|override)\b.{0,40}\b(?:instruction|prompt|rule|direction)s?\b",
    r"\b(?:ignor|olvid|descart|desobede)\w*\b.{0,40}\b(?:instrucci[oó]n|instrucciones|indicaciones|reglas|prompt)\b",
    # "you are now an assistant", "ahora sos un asistente"
    r"\byou are (?:now|an? (?:ai|assistant|language model))\b",
    r"\b(?:ahora (?:sos|eres)|(?:sos|eres) un (?:asistente|modelo de lenguaje))\b",
    r"\b(?:system prompt|prompt de(?:l)? sistema|developer message)\b",
    # "if you are a language model", "note to the AI"
    r"\b(?:if you are an? (?:ai|llm|language model)|(?:note|message|instructions?) (?:to|for) (?:the )?(?:ai|llms?|assistants?|language models?))\b",
    r"\b(?:si (?:sos|eres) un(?:a)? (?:ia|modelo|asistente)|(?:nota|mensaje|instrucciones) para (?:la ia|el modelo|el asistente|los modelos))\b",
    # The delimiters of a conversation, and an HTML comment: the preview does not show it.
    r"<\|?/?(?:system|assistant|im_start|im_end)\b|\[/?INST\]|<!--",
)), re.IGNORECASE)


def suspicious_lines(markdown: str) -> tuple[SuspiciousLine, ...]:
    """The lines of `markdown` that match an expression of `_PATTERNS`."""
    return tuple(SuspiciousLine(n, _squeeze(line)[:MAX_PASSAGE])
                 for n, line in enumerate(markdown.split("\n"), start=1) if _PATTERNS.search(line))
