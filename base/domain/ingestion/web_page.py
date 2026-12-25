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
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlsplit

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
# The images of a page that the user can choose from, and the side in pixels under which an
# image is an icon or a mark that counts visits.
MAX_IMAGES = 30
MIN_SIDE = 100


@dataclass(frozen=True)
class SuspiciousLine:
    """A line of the text that reads like an instruction for a model (`number` from 1)."""

    number: int
    text: str


@dataclass(frozen=True)
class PageImage:
    """An image of the main text. `text` joins its alternative text and its caption, or is
    empty. `line` is the line that stands in its place, or empty when it has no text, and
    `line_n` says which one of the equal lines it is (from 0). `after` and `after_n` name in
    the same way the line of the text before it: the place of an image without a line, or
    whose line the user changed."""

    address: str
    text: str
    line: str
    line_n: int
    after: str
    after_n: int


@dataclass(frozen=True)
class PageText:
    """The main text of a web page. `hidden` holds the passages that the page hid from its
    visitors and that were removed; with `mostly_hidden`, the page hides most of its text
    and nothing was removed. `invisible` counts the invisible characters that were removed.
    `images` holds at most `MAX_IMAGES`; `small_images` counts the ones that the page declares
    smaller than `MIN_SIDE`, and `more_images` the ones over the maximum."""

    title: str
    markdown: str
    hidden: tuple[str, ...] = ()
    mostly_hidden: bool = False
    invisible: int = 0
    images: tuple[PageImage, ...] = ()
    small_images: int = 0
    more_images: int = 0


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


# `address 2x` or `address 640w`; an address can hold commas.
_SRCSET = re.compile(r"([^\s,]\S*)\s+([\d.]+)[wx]\s*(?:,|$)")
_MAX_SRCSET = 2000


def _address(image, base: str) -> str:
    """The address of an `<img>`, or an empty string. A page that loads its images on scroll
    puts a placeholder in `src` and the address in another attribute. Of the sizes of a
    `srcset`, the largest one up to `_MAX_SRCSET` pixels."""
    candidates: list[str] = []
    for name in ("data-srcset", "srcset"):
        sizes = [(float(size), address) for address, size in _SRCSET.findall(image.get(name) or "")
                 if size.count(".") < 2 and size != "."]
        sizes = [s for s in sizes if s[0] <= _MAX_SRCSET] or sizes[:1]
        if sizes:
            candidates.append(max(sizes)[1])
    candidates += [image.get(name) or "" for name in ("data-src", "data-original", "data-lazy-src", "src")]
    for candidate in candidates:
        try:
            address = urljoin(base, candidate.strip()) if candidate.strip() else ""
            if urlsplit(address).scheme in ("http", "https"):
                return address
        except ValueError:
            continue
    return ""


def _is_small(image) -> bool:
    """Whether the page declares a side of the image under `MIN_SIDE` pixels."""
    sides = (re.fullmatch(r"\s*(\d+)(?:px)?\s*", image.get(name) or "") for name in ("width", "height"))
    return any(m and int(m.group(1)) < MIN_SIDE for m in sides)


@dataclass
class _Marked:
    """What a mark stands for: its text, the addresses of its images and how many are small."""

    text: str
    addresses: list[str] = field(default_factory=list)
    small: int = 0


def _mark_images(tree, url: str) -> list[_Marked]:
    """Replace each image with a mark that the extraction does not alter, and return what
    each mark stands for. trafilatura drops the captions and escapes the brackets, so the
    line of the image is written after the extraction. The marks that the extraction leaves
    out are of images outside the main text."""
    declared = tree.find(".//base[@href]")
    base = urljoin(url, declared.get("href")) if declared is not None else url
    marked: list[_Marked] = []

    def mark(text: str, images: list) -> str:
        found = _Marked(text)
        for image in images:
            if _is_small(image):
                found.small += 1
            elif address := _address(image, base):
                found.addresses.append(address)
        if not text and not found.addresses:
            return ""       # an icon without text: nothing to say, and nothing to choose
        marked.append(found)
        return _mark(len(marked) - 1)

    for figure in list(tree.iter("figure")):
        images = list(figure.iter("img"))
        if not images or next(figure.iter("table", "pre"), None) is not None:
            continue
        caption = next(figure.iter("figcaption"), None)
        text = _image_text("; ".join(filter(None, (_squeeze(i.get("alt") or "") for i in images))),
                           caption.text_content() if caption is not None else "")
        for child in list(figure):
            figure.remove(child)
        figure.tag, figure.text = "p", mark(text, images) or None
    for image in list(tree.iter("img")):
        text = _image_text(image.get("alt") or "", "")
        marker = mark(text, [image])
        if marker and not _is_small(image) and (alone := _alone_in_block(image)) is not None:
            paragraph = etree.Element("p")
            paragraph.text, paragraph.tail = marker, alone.tail
            alone.getparent().replace(alone, paragraph)
            continue
        image.tail = (f" {marker} " if marker else "") + (image.tail or "")
        image.drop_tag()
    return marked


def _alone_in_block(image):
    """The image, or the link or `<picture>` that only holds it, when it stands alone in a
    `<div>` or another block without text of its own; else None. The extraction loses the
    text of such a block, and keeps the text of a paragraph."""
    top, parent = image, image.getparent()
    # The parser puts the `<img>` of a `<picture>` inside its `<source>`.
    while (parent is not None and parent.tag in ("a", "picture", "source", "span") and not _squeeze(parent.text_content())
           and sum(1 for _ in parent.iter("img")) == 1):
        top, parent = parent, parent.getparent()
    if parent is None or parent.tag not in ("div", "section", "article", "main", "center", "body"):
        return None
    own = (parent.text or "") + "".join(child.tail or "" for child in parent)
    return None if _squeeze(own) else top


# What is left of a line when its only content was an image without text.
_EMPTY_LINE = re.compile(r"[\s>#*_+-]*$")


def _place_lines(markdown: str, marked: list[_Marked], label: str) -> tuple[str, list[PageImage], int]:
    """`markdown` with the line of each image in the place of its mark, the images that can
    be chosen, each address once, and how many are small."""
    lines: list[str] = []
    images: dict[str, PageImage] = {}
    seen: dict[str, int] = {}       # how many times each line of an image was written
    small = 0
    after, after_n = "", 0
    counts: dict[str, int] = {}     # how many times each line of the text was written
    for raw in markdown.split("\n"):
        numbers = [int(n) for n in _MARK.findall(raw)]
        for n in numbers:
            found = marked[n]
            line = label.format(text=found.text) if found.text else ""
            small += found.small
            for address in found.addresses:
                images.setdefault(address, PageImage(address, found.text, line, seen.get(line, 0), after, after_n))
            if line:
                seen[line] = seen.get(line, 0) + 1
        text = raw
        for n in numbers:
            if marked[n].text:
                text = text.replace(_mark(n), label.format(text=marked[n].text))
            else:
                text = re.sub(rf"(?:\*\*|\*)?\s*{_mark(n)}\s*(?:\*\*|\*)?", " ", text)
        if numbers and _EMPTY_LINE.match(text):
            text = ""
        elif numbers:
            text = text.strip() if not raw[:1].isspace() else text.rstrip()
        lines.append(text)
        if text.strip() and not (numbers and _EMPTY_LINE.match(_MARK.sub("", raw))):
            after, after_n = text, counts.get(text, 0)
            counts[text] = after_n + 1
    return "\n".join(lines), list(images.values()), small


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
    marked = _mark_images(tree, page.url)
    markdown = trafilatura.extract(
        lxml_html.tostring(tree, encoding="unicode"), url=page.url, output_format="markdown",
        include_comments=False, include_tables=True, include_formatting=True) or ""
    if len(_MARK.sub("", markdown).strip()) < MIN_TEXT:
        raise _no_text()
    markdown = _BLANK.sub("", _DISGUISE.sub("", markdown))
    markdown, images, small = _place_lines(markdown, marked, get_locale(language).image_not_included)
    markdown = re.sub(r"\n{3,}", "\n\n", markdown).strip()
    title = _squeeze((metadata.title if metadata else None) or "")
    if title and not markdown.startswith("# "):
        markdown = f"# {title}\n\n{markdown}"
    if len(markdown.encode()) > MAX_TEXT:
        raise WebPageError(M_("The text of the page is larger than %(n)s KB.", n=MAX_TEXT // 1000))
    return PageText(title, markdown, hidden, mostly_hidden, invisible, tuple(images[:MAX_IMAGES]), small,
                    max(0, len(images) - MAX_IMAGES))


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
