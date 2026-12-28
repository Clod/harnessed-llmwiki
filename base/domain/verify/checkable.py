"""Which sentences of an answer the verifier checks.

The verifier checks what the model wrote. It skips what the code writes (the
citation line, the advisory table, the Tier 2 warning, the key offer line, the
refusal messages) and the sentences that hold no claim (questions, headings of
a table, fragments with fewer than three words).
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from domain.chat import refusal
from domain.chat.guardrail import LEGACY_REFUSALS, REFUSAL_EN, REFUSAL_ES
from domain.chat.postprocess import TABLE_NOTE
from domain.verify.models import Sentence

# `Referencia: x`, `**Fuente:** y`, `- Fuentes: z`, in Spanish and English, also with
# its author: `Referencia según el modelo: x`.
_CITATION_LINE = re.compile(
    r"^[\s>*_\-]*(referencias?|fuentes?|sources?|references?)"
    r"(\s+(según|according to)\b[^:\n]*)?\s*[*_]*\s*:", re.IGNORECASE,
)


def is_citation_line(line: str) -> bool:
    """True when `line` is a citation line, in any of the forms `_CITATION_LINE`
    accepts. The figure check skips the same lines (`domain.chat.figure_check`)."""
    return bool(_CITATION_LINE.match(line))


# The note of the injected pages when the answer has a reference line
# (`postprocess._INJECTED_EXTRA`): a line the code wrote, like a citation line.
_INJECTED_EXTRA = re.compile(r"^(además, el modelo recibió|in addition, the model received)\b", re.IGNORECASE)
# The line `offer_available_keys` appends: "Datos disponibles en `x` (y): ...".
_KEY_OFFER = re.compile(r"^(datos disponibles en|data available in)\s+`", re.IGNORECASE)
# The Tier-2 warning of `domain.i18n`, in Spanish and in English.
_TIER2_WARNING = re.compile(
    r"^>?\s*⚠️?\s*(?:esta respuesta proviene de un documento fuente"
    r"|this answer comes from a source document)", re.IGNORECASE)
# The sentences of the note `answer_with_table` puts above the advisory table.
_TABLE_NOTE = frozenset(s.lower() for pair in TABLE_NOTE.values() for s in pair)
_FIXED = tuple(s.lower() for s in (*refusal.FIXED_SENTENCE.values(), REFUSAL_ES, REFUSAL_EN, *LEGACY_REFUSALS))
_MARKUP = re.compile(r"[*_`#>|~\[\]()]|https?://\S+")
_WORD = re.compile(r"[^\W\d_]{2,}", re.UNICODE)
MIN_WORDS = 3


# Only names of documents, each group in parentheses or brackets: "(ods-iron.md)",
# "[/wiki/concepts/hierro.md]", "(La Cenicienta.pdf; blancanieves.md)". A name has six words
# at most, so that a statement in parentheses that names its document is still checked.
_NAME = r"[\"'«“`*_]*(?:[^\s\[\]();,]+[ \t]+){0,5}[^\s\[\]();,]+\.(?:md|docx?|pdf|txt|csv|html?|pptx?|xlsx?)[\"'»”`*_]*"
_SOURCES_ONLY = re.compile(
    rf"^\s*(?:[*_]*[\[(]\s*{_NAME}(?:\s*[;,]\s*{_NAME})*\s*[\])](?:\([^)\s]*\))?[*_]*[\s;,.]*)+$", re.IGNORECASE)


def is_sources_only(text: str) -> bool:
    """True if `text` holds only names of documents in parentheses or brackets. The splitter
    gives such a text as a sentence when it follows a full stop; it states nothing."""
    return bool(_SOURCES_ONLY.match(text))


def plain_text(sentence: str) -> str:
    """The sentence without markdown marks, as the verifier receives it."""
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", sentence)
    text = text.replace("|", " ; ").replace("**", "").replace("__", "").replace("`", "")
    text = re.sub(r"^[\s>#*\-]+", "", text)
    return re.sub(r"\s+", " ", text).strip(" ;")


def is_table_header(sentence: Sentence, answer: str) -> bool:
    """True for the row of a table that is followed by a separator row."""
    if not sentence.text.lstrip().startswith("|"):
        return False
    nxt = answer[sentence.end:].lstrip("\r\n").split("\n", 1)[0]
    return bool(re.match(r"^\s*\|?\s*:?-{2,}", nxt))


def _in_spans(sentence: Sentence, spans: list[tuple[int, int]]) -> bool:
    return any(start <= sentence.start and sentence.end <= end for start, end in spans)


def generated_spans(answer: str, generated: Iterable[str]) -> list[tuple[int, int]]:
    """The character ranges of `answer` that are texts the code wrote."""
    spans = []
    for text in generated:
        text = (text or "").strip()
        if not text:
            continue
        index = answer.find(text)
        if index >= 0:
            spans.append((index, index + len(text)))
    return spans


def is_lead_in(text: str) -> bool:
    """True if `text` only introduces what follows («Actores que intervienen:»): it ends with
    a colon and has no figure. With a figure it states something, and it is checked."""
    plain = plain_text(text).rstrip()
    return plain.endswith(":") and not re.search(r"\d", plain)


def is_checkable(sentence: Sentence, answer: str, spans: list[tuple[int, int]]) -> bool:
    """True if the verifier checks `sentence`."""
    text = sentence.text.strip()
    if _in_spans(sentence, spans):
        return False
    if (_CITATION_LINE.match(text) or _INJECTED_EXTRA.match(text) or _KEY_OFFER.match(text)
            or _TIER2_WARNING.match(text)):
        return False
    # A citation line the code wrote can hold several sentences (the note of the
    # injected pages, `postprocess.mark_injected`): each one is skipped.
    line_start = answer.rfind("\n", 0, sentence.start) + 1
    line_head = answer[line_start:sentence.start]
    if _CITATION_LINE.match(line_head) or _INJECTED_EXTRA.match(line_head):
        return False
    plain = plain_text(text)
    if plain.lower().rstrip(".") in {f.rstrip(".") for f in _FIXED} or refusal.is_refusal(plain):
        return False
    if plain.lower() in _TABLE_NOTE:
        return False
    if plain.endswith("?") or is_sources_only(text):
        return False
    if is_table_header(sentence, answer):
        return False
    return len(_WORD.findall(_MARKUP.sub(" ", plain))) >= MIN_WORDS
