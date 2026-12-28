"""Citation marks: the model says which numbered fragment each sentence comes from.

The code writes a line `[Pn]` before each fragment of the injected context
(`number_blocks`) and asks the model to end each sentence with the number of its fragment
(`prompts/citation_marks.*.md`). `read_marks` takes the marks out of the answer,
`cite_sentences` gives them to the sentences, and `check_citations` compares the figures of
each sentence with the fragments it cites. A mark is a hint, not a proof: a fragment can
hold the figure and say something else. Only the sentence verifier says that a sentence is
supported (`with_verification`).

Pure module: no I/O, no model call."""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

from domain.ingestion.chunker import is_block
from domain.verify.checkable import is_checkable, is_lead_in, is_sources_only, plain_text
from domain.verify.figures import check_figures
from domain.verify.models import CitedSentence, Fragment, SentenceResult
from domain.verify.sentences import split_sentences
from domain.verify.verifier import lexical_overlap

MAX_FRAGMENT_CHARS = 600


# --- numbering --------------------------------------------------------------

_HEADING = re.compile(r"^\s{0,3}#{1,6}\s+\S")
_LABEL = re.compile(r"\A\[[^\]\n]*\][^\S\n]*\n?")
_GAP = re.compile(r"\n[^\S\n]*\n\s*")


def _pieces(body: str, limit: int) -> list[str]:
    """`body` cut at blank lines into runs of paragraphs of at most `limit` characters.
    A paragraph, a table and a list without blank lines are never cut. A heading stays
    with the paragraph that follows it. `"".join(_pieces(b, n)) == b`."""
    paragraphs, last = [], 0
    for gap in _GAP.finditer(body):
        paragraphs.append(body[last:gap.end()])
        last = gap.end()
    if last < len(body):
        paragraphs.append(body[last:])
    pieces: list[str] = []
    current = ""
    only_heading = False
    for paragraph in paragraphs:
        heading = bool(_HEADING.match(paragraph))
        alone = is_block(paragraph.strip())
        full = len((current + paragraph).rstrip()) > limit
        if current and not only_heading and (heading or alone or full):
            pieces.append(current)
            current = ""
        current += paragraph
        only_heading = heading and "\n" not in paragraph.strip()
        if alone:
            pieces.append(current)
            current, only_heading = "", False
    if current:
        pieces.append(current)
    return pieces


def number_blocks(blocks: Sequence[str], page_of: Callable[[str], str],
                  limit: int = MAX_FRAGMENT_CHARS) -> tuple[str, tuple[Fragment, ...]]:
    """The context with a line `[Pn]` before each fragment, and the fragments.
    `page_of(block)` is the page of a block (`preretrieval.context_passage(block).page`)."""
    fragments: list[Fragment] = []
    out: list[str] = []
    for block in blocks:
        label = _LABEL.match(block)
        head, body = (block[:label.end()], block[label.end():]) if label else ("", block)
        if head and not head.endswith("\n"):
            head, body = "", block            # `[datasets/x.md] Values of ...`: label and text on one line
        numbered, heading = [head], ""
        for piece in _pieces(body, limit):
            first = piece.lstrip("\n").split("\n", 1)[0]
            own = bool(_HEADING.match(first))
            text = piece.strip()
            if text:
                number = len(fragments) + 1
                premise = text if own or not heading else f"{heading}\n{text}"
                fragments.append(Fragment(number, page_of(block), text, premise))
                numbered.append(f"[P{number}]\n")
            numbered.append(piece)
            for line in piece.splitlines():
                if _HEADING.match(line):
                    heading = line.strip()
        out.append("".join(numbered))
    return "\n\n".join(out), tuple(fragments)


# --- reading ----------------------------------------------------------------

_ONE = r"\[\s*[Pp]\s*\d+(?:\s*(?:,|;|-|–|y|and)\s*[Pp]?\s*\d+)*\s*\](?!\()"
_MARK = re.compile(_ONE)
_GROUP = re.compile(rf"{_ONE}(?:[^\S\n]*(?:[,;]|y|e|and)?[^\S\n]*{_ONE})*")
_RANGE = re.compile(r"(\d+)\s*[-–]\s*[Pp]?\s*(\d+)")
_LINE_HEAD = re.compile(r"[\s>*+\-•|#]*(?:\d{1,3}[.)]\s+)?[\s*_|]*\Z")
# A mark used as a word («Según el fragmento [P3], …»): without it the sentence is broken. The
# word before it cannot end a clause, or the text after it goes on in the middle of one.
_NEEDS_A_NAME = re.compile(
    r"(?:\A|[\s(¿¡«\"'])(?:fragmentos?|el|la|los|las|del?|al?|seg[uú]n|en|por|con|entre|ver|v[eé]ase"
    r"|fragments?|the|in|of|to|by|from|with|see|per)\s*\Z", re.I)
_CLAUSE_START = re.compile(r"(?:\A|[.!?…:]|[.!?…][»\")*_]+)\s*\Z")
NOTICE_NUMBER = 0        # `[P0]`: the sentence says what the context lacks
MAX_RANGE = 10


def has_marks(text: str) -> bool:
    return bool(_MARK.search(text))


def _numbers(group: str) -> tuple[int, ...]:
    found: list[int] = []
    for mark in _MARK.findall(group):
        for a, b in _RANGE.findall(mark):
            if 0 < int(b) - int(a) <= MAX_RANGE:
                found += range(int(a), int(b) + 1)
        found += [int(n) for n in re.findall(r"\d+", mark)]
    return tuple(dict.fromkeys(found))


def _is_word(before: str, rest: str) -> bool:
    """True if a mark between `before` and `rest`, the text of its line, is used as a word."""
    if _NEEDS_A_NAME.search(before):
        return True
    return bool(_CLAUSE_START.search(before)) and bool(re.match(r"\s*[a-záéíóúñü]", rest))


def read_marks(raw: str, fragments: Sequence[Fragment] = ()
               ) -> tuple[str, tuple[tuple[int, bool, tuple[int, ...]], ...]]:
    """`raw` without its marks, and `(offset in the clean text, opens, numbers)` of each
    group. `opens` is True when the group is at the start of its line, before the text.
    A mark used as a word is replaced by the file names of its `fragments`, in parentheses."""
    files = {f.number: f.page.rsplit("/", 1)[-1] for f in fragments}
    out: list[str] = []
    groups = []
    last = size = 0
    for match in _GROUP.finditer(raw):
        line_start = raw.rfind("\n", 0, match.start()) + 1
        line_end = raw.find("\n", match.end())
        rest = raw[match.end():len(raw) if line_end < 0 else line_end]
        opens = bool(_LINE_HEAD.match(raw[line_start:match.start()])) and bool(re.search(r"\w", rest))
        before, after = raw[last:match.start()], match.end()
        numbers = _numbers(match.group())
        names = ", ".join(dict.fromkeys(files[n] for n in numbers if n in files))
        if names and _is_word(raw[line_start:match.start()], rest):
            before += f"({names})"
            opens = False
        elif opens:
            after += len(rest) - len(rest.lstrip(" \t"))
        else:
            before = before.rstrip(" \t")
        out.append(before)
        size += len(before)
        if not _HEADING.match(raw[line_start:]):       # a heading is not a sentence
            groups.append((size, opens, numbers))
        last = after
    out.append(raw[last:])
    return "".join(out), tuple(groups)


def _same_paragraph(text: str, a: int, b: int) -> bool:
    between = text[a:b]
    return "\n" not in between.strip(" \t")


def cite_sentences(clean: str, groups, count: int) -> tuple[CitedSentence, ...]:
    """The checkable sentences of `clean` with their marks. `count` is the number of
    fragments: a mark over it names none. `[P0]` alone makes the sentence a notice; next
    to another mark it counts for nothing. A lead-in without a mark is left out. A mark after
    the name of a document that follows the full stop («… 6 años. (ods-iron.md) [P4]») is of
    the sentence before the name."""
    sentences = split_sentences(clean)
    marks: dict[int, list[int]] = {}
    for at, opens, numbers in groups:
        owner = None
        for i, s in enumerate(sentences):
            if opens and s.end > at:
                owner = i
                break
            if not opens and s.start < at:
                owner = i
        # Before a lower-case word the names are the subject of the sentence (`_is_word`).
        if (owner and not opens and is_sources_only(clean[sentences[owner].start:at])
                and not re.match(r"[ \t]*[a-záéíóúñü]", clean[at:])
                and clean.count("\n", sentences[owner - 1].end, sentences[owner].start) < 2):
            owner -= 1
        if owner is not None:
            marks.setdefault(owner, []).extend(numbers)
    cited: list[CitedSentence] = []
    following: tuple[int, ...] = ()
    next_start = None
    for i in range(len(sentences) - 1, -1, -1):
        s = sentences[i]
        if next_start is None or not _same_paragraph(clean, s.end, next_start):
            following = ()
        next_start = s.start
        own = tuple(dict.fromkeys(marks.get(i, ())))
        notice = own == (NOTICE_NUMBER,)
        own = tuple(n for n in own if n != NOTICE_NUMBER)
        valid = tuple(n for n in own if 1 <= n <= count)
        if valid:
            following = valid
        if own or notice or (is_checkable(s, clean, []) and not is_lead_in(s.text)):
            cited.append(CitedSentence(s.start, s.end, s.text, valid,
                                       tuple(n for n in own if n not in valid),
                                       () if own or notice else following, notice))
    return tuple(reversed(cited))


def _words_of(text: str) -> str:
    return " ".join(plain_text(text).split()).strip(" .\"'«»“”").lower()


def prompt_sentences(cited: Sequence[CitedSentence], prompt: str) -> tuple[CitedSentence, ...]:
    """The sentences of `cited` without a mark that `prompt`, the system prompt of the wiki,
    holds word for word: a closing notice that the wiki asks the model to write («Esta
    información no reemplaza el consejo de un profesional de la salud.»). It comes from no
    fragment. A sentence with a figure is never one of them: it states a datum."""
    whole = " ".join(plain_text(prompt).split()).lower()
    return tuple(c for c in cited
                 if not (c.numbers or c.invalid or c.notice) and not re.search(r"\d", c.text)
                 and re.search(rf"(?<!\w){re.escape(_words_of(c.text))}(?!\w)", whole))


def anchor(cited: Sequence[CitedSentence], answer: str) -> tuple[CitedSentence, ...]:
    """`cited` with the offsets of the same sentences in `answer`, the text after the
    additions of the code. A sentence that `answer` no longer holds is dropped."""
    out, cursor = [], 0
    for c in cited:
        at = answer.find(c.text, cursor)
        if at < 0:
            continue
        out.append(replace(c, start=at, end=at + len(c.text)))
        cursor = at + len(c.text)
    return tuple(out)


def excerpt(fragment: str, sentence: str, limit: int) -> str:
    """The sentence of `fragment` most like `sentence`, without markdown, for the tooltip of a
    citation; the first one when none shares a word. At most `limit` characters and a «…»."""
    parts = [p for s in split_sentences(fragment) if not is_sources_only(s.text) and (p := plain_text(s.text))]
    best = max(parts, key=lambda p: lexical_overlap(p, sentence), default=plain_text(fragment))
    return best if len(best) <= limit else f"{best[:limit].rstrip()}…"


def missing_figures(sentence: str, sources, tolerance: float) -> tuple[str, ...]:
    """The figures of `sentence` that no `(origin, text)` of `sources` supports."""
    return tuple(f.figure.text for f in check_figures(sentence, sources, tolerance=tolerance).unsupported())


# --- states -----------------------------------------------------------------

VALID, DOUBTFUL, INHERITED, UNCITED, TOOL = "valid", "doubtful", "inherited", "uncited", "tool"
# The model says that the context lacks something (`[P0]`). Shown, and never as supported.
NOTICE = "notice"
# Only after the sentence verifier. Without support, two states: the citation passed the
# checks of the code and only the verifier disagrees, or nothing speaks for the sentence.
SUPPORTED, UNCONFIRMED, UNSUPPORTED = "supported", "unconfirmed", "unsupported"


@dataclass(frozen=True)
class Citation:
    """The verdict on one sentence. `numbers` are the fragments to show; `missing` the
    figures that the cited fragments do not hold."""

    start: int
    end: int
    state: str
    numbers: tuple[int, ...] = ()
    invalid: tuple[int, ...] = ()
    missing: tuple[str, ...] = ()
    corrected: bool = False


@dataclass(frozen=True)
class CitationReport:
    """The verdicts of an answer, and what the sentence verifier needs to go on from them:
    the marked sentences, the fragments and the texts that authorise a figure."""

    citations: tuple[Citation, ...]
    cited: tuple[CitedSentence, ...]
    fragments: tuple[Fragment, ...]
    authorised: tuple[tuple[str, str], ...] = ()
    # The sentences that the prompt of the wiki asks for (`prompt_sentences`): they have no
    # state, and the sentence verifier skips them.
    fixed: tuple[str, ...] = ()

    def count(self, state: str) -> int:
        return sum(1 for c in self.citations if c.state == state)

    def pages(self) -> list[str]:
        """The pages of the fragments shown, in order of appearance, once each."""
        by_number = {f.number: f.page for f in self.fragments}
        return list(dict.fromkeys(by_number[n] for c in self.citations for n in c.numbers))


def check_citations(cited: Sequence[CitedSentence], fragments: Sequence[Fragment],
                    authorised: Sequence[tuple[str, str]], tools: bool, tolerance: float) -> CitationReport:
    """The state of each sentence without the sentence verifier. `authorised` are the
    `(origin, text)` that may hold a figure besides the cited fragments: the messages of
    the user, the advisory table and the returns of the tools. `tools` is True when a tool
    returned evidence in the turn: a sentence without a mark can come from it."""
    by_number = {f.number: f for f in fragments}

    def missing(c: CitedSentence, numbers) -> tuple[str, ...]:
        sources = [(by_number[n].page, by_number[n].premise) for n in numbers]
        return missing_figures(c.text, [*sources, *authorised], tolerance)

    out, kept = [], []
    for c in cited:
        # A figure that nothing authorises is a datum, not a notice: `[P0]` does not hide it.
        refused = c.notice and bool(missing(c, ()))
        kept.append(replace(c, notice=False) if refused else c)
        if c.notice:
            state, numbers, lacks = (UNCITED if refused else NOTICE), (), ()
        elif c.numbers:
            lacks = missing(c, c.numbers)
            state, numbers = (DOUBTFUL if lacks else VALID), c.numbers
        elif c.invalid:
            state, numbers, lacks = DOUBTFUL, (), ()
        elif c.inherited and not missing(c, c.inherited):
            state, numbers, lacks = INHERITED, (), ()
        else:
            state, numbers, lacks = (TOOL if tools else UNCITED), (), ()
        out.append(Citation(c.start, c.end, state, numbers, c.invalid, lacks))
    return CitationReport(tuple(out), tuple(kept), tuple(fragments), tuple(authorised))


def with_verification(report: CitationReport, results: Sequence[SentenceResult],
                      tolerance: float) -> CitationReport:
    """`report` after the sentence verifier. `results` are its `SentenceResult`; a sentence
    it did not check keeps its state."""
    by_span = {(r.start, r.end): r for r in results}
    out = []
    for c in report.citations:
        r = by_span.get((c.start, c.end))
        if r is None:
            out.append(c)
        elif not r.supported:
            nothing = c.state in (DOUBTFUL, UNCITED)
            out.append(replace(c, state=UNSUPPORTED if nothing else UNCONFIRMED))
        else:
            lacks = missing_figures(r.text, [(r.page or "", r.passage or ""), *report.authorised], tolerance)
            out.append(replace(c, state=DOUBTFUL if lacks else SUPPORTED, numbers=r.citation,
                               missing=lacks, corrected=r.corrected))
    return replace(report, citations=tuple(out))
