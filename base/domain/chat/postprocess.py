"""Deterministic post-processing of chat answers.

Runs AFTER the guardrail, in the output workflow of the chat (`chat/workflow/`). It provides two guarantees
the system prompt alone could NOT hold under multi-turn history priming (gpt-4o,
temp=0 still drifts to prose / drops citations once a conversation accumulates):

  - `answer_with_table`: if the advisory tool ran, its verbatim markdown table
    (ranked options + `fuente` column + nominal/real disclaimer + "no estimable"
    table) is APPENDED below the model's answer. The table therefore never
    depends on the model reproducing it.
  - `ensure_citation`: if the answer names no source but the run DELIBERATELY
    used one (read a wiki page, queried a dataset), an honest `Fuente:` line is
    appended. Search results are NOT counted — "buscar ≠ usar" — to avoid
    citing candidate pages the model only listed but never used.

These are pure functions over the run's message log (`result.all_messages()`):
no LLM, no I/O. The advisory table and the page/dataset source names already
live in the tools' return values that pydantic-ai records — we read them back.

Known limitation (deferred, see project memory 'chat grounding post-process'):
`ensure_citation` names what was deliberately retrieved; it does not verify that
the source actually supports every claim (answer-vs-source verification). If we
observe over-citing, add a lenient lexical-overlap second filter.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Iterable
from typing import TYPE_CHECKING

from pydantic_ai.messages import ModelMessage

from domain.chat.guardrail import is_tool_result
from domain.extensions import roles
from domain.i18n import get_locale

if TYPE_CHECKING:
    from domain.verify.models import ContextPassage

# Tools whose returns represent a DELIBERATE use of a source (not a search
# candidate): the page the model opened (READ_TOOL), and the dataset values it
# looked up. The dataset tools are the evidence tools of `domain.extensions.roles()`
# other than READ_TOOL: `query_dataset` and the data tools of the domains, which
# return the `format_rows_as_table` table. search_wiki_fts / search_source_chunks
# are intentionally excluded.
READ_TOOL = "read_wiki_page"

_WIKI_PAGE_RE = re.compile(r"\[wiki page:\s*([^\]]+)\]")
# The index and the overview list the pages of the wiki. The model reads the index to
# find the page that answers (the strict prompt of a wiki asks it to); neither one is
# the source of the answer, so neither one is cited.
_NAVIGATION_PAGES = frozenset({"wiki/index.md", "wiki/overview.md"})
# query_dataset returns start with: **N dataset row(s)** for categoria='dolar':
_DATASET_CAT_RE = re.compile(r"categoria='([^']+)'")

# A tool "return" that means "nothing found / not applicable" is not substantive.
_NEGATIVE_MARKERS = (
    "no dataset rows found",
    "no hay opciones",
    "no options",
    "page not found",
    "invalid path",
    "error reading",
    "no wiki pages found",
    "no results found",
)


def _tool_returns(messages: list[ModelMessage]):
    for message in messages or []:
        for part in getattr(message, "parts", []):
            if is_tool_result(part):
                yield part


def _is_substantive(content: str) -> bool:
    low = content.strip().lower()
    return bool(low) and not any(marker in low for marker in _NEGATIVE_MARKERS)


# ── advisory table ───────────────────────────────────────────────────────────

def advisory_table(messages: list[ModelMessage]) -> str | None:
    """Verbatim markdown of the LAST substantive return of a tool whose role is
    `verbatim` (`domain.extensions.roles()`; the finance advisory), or None if no such
    tool ran / returned nothing usable."""
    verbatim = roles().verbatim
    table: str | None = None
    for part in _tool_returns(messages):
        if part.tool_name in verbatim:
            content = str(part.content)
            if _is_substantive(content):
                table = content.strip()
    return table


def _without_copy(answer: str, table: str) -> str:
    """`answer` without the parts it copied from the tool's `table`.

    A copied table is a run of lines that start with `|`, from a line equal to a
    header row of `table` (the first row of each of its tables): it is removed with
    every figure in it, changed or not. Any other line equal to a line of `table`
    (its title, its warning about nominal figures) is removed too. A table whose
    header the model changed is not found, and stays."""
    lines = [line.strip() for line in table.splitlines()]
    headers = {line for previous, line in zip([""] + lines, lines, strict=False)
               if line.startswith("|") and not previous.startswith("|")}
    others = {line for line in lines if line and not line.startswith("|")}
    kept: list[str] = []
    in_copy = False
    for line in answer.splitlines():
        stripped = line.strip()
        in_copy = stripped in headers or (in_copy and stripped.startswith("|"))
        if not in_copy and stripped not in others:
            kept.append(line)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(kept)).strip()


# The note between the prose and the advisory table: it says who wrote each part. The
# figure check (node C_FIGURES, `domain/chat/figure_check.py`) compares the figures of the
# prose afterwards, in the two modes that append the table. The streaming mode appends no
# table. The first sentence goes only when the prose has a digit.
TABLE_NOTE = {
    "es": ("Las cifras del texto anterior las escribió el modelo, y el código las comparó "
           "con los datos consultados.",
           "Las cifras de la tabla siguiente las calculó el código con los datos que la "
           "tabla cita."),
    "en": ("The figures in the text above were written by the model, and the code "
           "compared them with the data consulted.",
           "The figures in the table below were computed by the code from the data the "
           "table cites."),
}


def answer_with_table(answer: str, messages: list[ModelMessage], language: str | None = None) -> str:
    """Put the advisory table below the model's answer, in place of any copy of it
    (`_without_copy`), with a note that names the author of each part
    (`TABLE_NOTE`). The prose around the table stays, so a comparison or the
    prose of a single instrument is preserved. A table the model copied is not
    checked against the tool's, so the copy goes and the figures the user sees
    always come from the tool. The prompt asks the model not to copy the table."""
    table = advisory_table(messages)
    if not table:
        return answer
    prose = _without_copy(answer, table)
    written, computed = TABLE_NOTE[_lang(language)]
    note = f"{written} {computed}" if re.search(r"\d", prose) else computed
    return f"{prose}\n\n{note}\n\n{table}" if prose else f"{note}\n\n{table}"


# ── citation ─────────────────────────────────────────────────────────────────

def _dataset_fuentes(table_md: str) -> list[str]:
    """The `fuente` (last) column of a query_dataset markdown table."""
    fuentes: list[str] = []
    for raw in table_md.splitlines():
        line = raw.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        last = cells[-1] if cells else ""
        if not last or last.lower() == "fuente" or set(last) <= {"-"}:
            continue  # skip header row, separator row, empty
        fuentes.append(last)
    return fuentes


def _dedupe(names: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for name in names:
        if name and name not in seen:
            seen.add(name)
            ordered.append(name)
    return ordered


def deliberate_sources(messages: list[ModelMessage]) -> tuple[list[str], list[str]]:
    """`(referencias, fuentes)` the run DELIBERATELY used, de-duplicated:
      - referencias: internal artifacts — the wiki page read (`read_wiki_page`)
        and the dataset FILE a value came from (a dataset tool, `<categoria>.md`);
      - fuentes: external origins of dataset values (the `fuente` column of a
        dataset tool, e.g. ambito.com, bcra.gob.ar).
    A dataset value therefore yields BOTH a fuente (origin) and a referencia
    (file). Search candidates are excluded (buscar ≠ usar), and so are the index
    and the overview of the wiki (`_NAVIGATION_PAGES`)."""
    references: list[str] = []
    fuentes: list[str] = []
    dataset_tools = roles().evidence - {READ_TOOL}
    for part in _tool_returns(messages):
        content = str(part.content)
        if not _is_substantive(content):
            continue
        if part.tool_name == READ_TOOL:
            match = _WIKI_PAGE_RE.search(content)
            if match and match.group(1).strip() not in _NAVIGATION_PAGES:
                references.append(match.group(1).strip().rsplit("/", 1)[-1])  # basename
        elif part.tool_name in dataset_tools:
            fuentes.extend(_dataset_fuentes(content))
            cat = _DATASET_CAT_RE.search(content)
            if cat:
                references.append(f"{cat.group(1)}.md")  # the dataset file
    return _dedupe(references), _dedupe(fuentes)


# A citation the answer already has: the label, anywhere in the text, followed by a
# file name ("Referencia: dolar.md", "... en Referencia: datasets/dolar.md"). The word
# alone is not a citation: "Cotización de referencia: los valores pueden cambiar".
_REFERENCE_CITED = re.compile(
    r"\b(referencias?|references?)\b[^:\n]{0,40}?[*_]*\s*:\s*[*_`\[]*[^\s,;)]+\.(md|docx?|pdf|txt|csv)\b",
    re.IGNORECASE,
)
_FUENTE_LABEL = re.compile(r"\b(fuentes?|sources?)\b[*_]*\s*:", re.IGNORECASE)


# The labels of the citation lines `ensure_citation` appends: (external origin, wiki
# page or dataset file), by the language of the wiki.
_CITATION_LABELS = {"es": ("Fuente", "Referencia"), "en": ("Source", "Reference")}


def _note_language(language: str | None) -> str:
    """`es` for a Spanish wiki, `en` for any other: the key of the notes of this module."""
    return "es" if (language or "en").lower().startswith("es") else "en"


def ensure_citation(
    answer: str,
    messages: list[ModelMessage],
    *,
    extra_references: Iterable[str] = (),
    extra_fuentes: Iterable[str] = (),
    language: str | None = "es",
) -> str:
    """Append attribution the answer is missing, distinguishing the internal
    artifact from the external origin: `Referencia:` for a wiki page or dataset
    file, `Fuente:` for a dataset's external origin. The labels follow the
    language of the wiki, as the other notes of this module do: `Reference:` and
    `Source:` in a wiki that is not in Spanish (`_CITATION_LABELS`). A caller that
    passes no language gets the Spanish labels, as before the labels had a language.

    Each label is decided independently, so a dólar answer that already mentions
    its origin inline still gets its dataset `Referencia:` added. No-op when the
    answer already carries that kind of attribution (the label with a file name or a
    colon, or a named source — including an advisory table's `fuente` column) and on
    refusals.

    `extra_references` / `extra_fuentes` cite dataset rows the code injected
    into the context itself (pre-retrieval Tier 1, decision 16): those rows
    carry no tool call, so `deliberate_sources` cannot see them."""
    references, fuentes = deliberate_sources(messages)
    references = _dedupe([*references, *extra_references])
    fuentes = _dedupe([*fuentes, *extra_fuentes])
    if not references and not fuentes:
        return answer
    add_fuentes = [] if (_FUENTE_LABEL.search(answer) or any(f in answer for f in fuentes)) else fuentes
    add_refs = [] if (_REFERENCE_CITED.search(answer) or any(r in answer for r in references)) else references
    if not add_fuentes and not add_refs:
        return answer
    source_label, reference_label = _CITATION_LABELS[_note_language(language)]
    lines: list[str] = []
    if add_fuentes:
        lines.append(f"{source_label}: {', '.join(add_fuentes)}")
    if add_refs:
        lines.append(f"{reference_label}: {', '.join(add_refs)}")
    return f"{answer.rstrip()}\n\n" + "\n".join(lines)


# The note of an answer that cites nothing (agent mode, node T_MARK_UNCITED). The model may
# answer from a search result (`search_wiki_fts`, `search_source_chunks`), which
# `deliberate_sources` does not cite: a search candidate is not a page used. The
# answer is delivered, marked, rather than refused.
# The note is one line that opens like a citation line, so the sentence verifier
# skips it as a text the code wrote (`domain/verify/checkable.py`, `_CITATION_LINE`).
_UNCITED_NOTE = {
    "es": "Referencia: ninguna (la respuesta no se apoya en ninguna página leída ni en ningún dato consultado)",
    "en": "Reference: none (the answer rests on no page read and no data queried)",
}


def mark_uncited(answer: str, messages: list[ModelMessage], language: str | None) -> str:
    """`answer` with a closing note when it cites nothing: no page was read, no data
    was queried, and the answer names no source itself. Otherwise `answer` as it is.

    Run after `ensure_citation`, on an answer that is not a refusal."""
    references, fuentes = deliberate_sources(messages)
    low = (answer or "").lower()
    if references or fuentes or "referencia" in low or "fuente" in low or looks_cited(answer):
        return answer
    note = _UNCITED_NOTE[_note_language(language)]
    return f"{answer.rstrip()}\n\n{note}"


# The notes of a pre-retrieval answer that names none of the wiki pages the code
# injected into its prompt. The code knows which pages the model received; it does
# not know which ones the answer used. The first note says so, before the list of
# pages: what cannot be determined is which page the answer used, not the reference. The sentence
# verifier, when it runs, replaces it with the second note, which splits the pages
# by whether they support at least one sentence of the answer. When the model wrote
# its own reference line, the verifier keeps that line, labels it as the model's,
# and adds the second note below it. Both notes open like a citation line, for the
# reason `_UNCITED_NOTE` gives.
_INJECTED_NOTE = {
    "es": ("Referencia: el modelo recibió esta página de la wiki, y no se puede determinar "
           "si la respuesta la usó: {names}.",
           "Referencia: el modelo recibió estas páginas de la wiki, y no se puede determinar "
           "cuáles usó la respuesta: {names}."),
    "en": ("Reference: the model received this wiki page, and whether the answer used it "
           "cannot be determined: {names}.",
           "Reference: the model received these wiki pages, and which of them the answer "
           "used cannot be determined: {names}."),
}
# The same note when the answer already has a reference line, for example the
# `Referencia: dolar.md` of a dataset: a second "Referencia:" line would contradict it.
_INJECTED_EXTRA = {
    "es": ("Además, el modelo recibió esta página de la wiki: {names}. "
           "No se puede determinar si la respuesta la usó.",
           "Además, el modelo recibió estas páginas de la wiki: {names}. "
           "No se puede determinar si la respuesta las usó."),
    "en": ("In addition, the model received this wiki page: {names}. "
           "Whether the answer used it cannot be determined.",
           "In addition, the model received these wiki pages: {names}. "
           "Whether the answer used them cannot be determined."),
}
_VERIFIED_NOTE = {
    "es": ("Referencia según el verificador de oraciones: aparentemente usadas: {used}. "
           "Aparentemente no usadas: {unused}. Una página cuenta como usada si el verificador "
           "juzga que dice lo mismo que al menos una oración de la respuesta, con una "
           "seguridad de {threshold} o más en una escala de 0 a 1.", "ninguna"),
    "en": ("Reference according to the sentence verifier: apparently used: {used}. "
           "Apparently not used: {unused}. A page counts as used when the verifier judges "
           "that it says the same as at least one sentence of the answer, with a confidence "
           "of {threshold} or more on a scale from 0 to 1.", "none"),
}
# The reference line the model wrote, and the label that names its author.
_MODEL_REFERENCE = re.compile(
    r"^[\s>*_\-]*(referencias?|references?)(?=\s*[*_]*\s*:)", re.IGNORECASE | re.MULTILINE,
)
_MODEL_LABEL = {"es": " según el modelo", "en": " according to the model"}


def _lang(language: str | None) -> str:
    return "es" if (language or "en").lower().startswith("es") else "en"


def injected_pages(passages: Iterable[ContextPassage]) -> list[str]:
    """The file names of the wiki pages the code injected into the prompt, in order,
    de-duplicated: the passages with no tool whose page is under `/wiki/`."""
    return _dedupe([p.page.rsplit("/", 1)[-1] for p in passages
                    if p.tool is None and p.page.lstrip("/").startswith("wiki/")])


def _model_reference_line(answer: str, pages: list[str]) -> tuple[int, int] | None:
    """Where the label ends and where the line ends, in the first reference line of
    `answer` that names one of the injected `pages`; None when no such line exists.

    In pre-retrieval the model has no wiki tools, so `ensure_citation` never cites an
    injected page: a reference line that names one was written by the model."""
    for match in _MODEL_REFERENCE.finditer(answer):
        line_end = answer.find("\n", match.end(1))
        line_end = len(answer) if line_end < 0 else line_end
        if any(page in answer[match.start():line_end] for page in pages):
            return match.end(1), line_end
    return None


def mark_injected(answer: str, pages: list[str], language: str | None) -> str:
    """`answer` with the undetermined-reference note when the code injected wiki
    `pages` (file names) and the answer names none of them. When the answer already
    cites a file, the note opens with "Además" instead of "Referencia:".

    When the model wrote its own reference line with injected pages, the line is
    labelled as the model's ("Referencia según el modelo"), and the "Además" note
    below it lists every page the model received: nothing checks the model's line.
    Otherwise `answer` as it is."""
    if not pages:
        return answer
    lang = _lang(language)
    line = _model_reference_line(answer, pages)
    if line is not None:
        label_at, line_end = line
        note = _INJECTED_EXTRA[lang][len(pages) > 1].format(names=", ".join(pages))
        return (answer[:label_at] + _MODEL_LABEL[lang] + answer[label_at:line_end]
                + f"\n\n{note}" + answer[line_end:])
    if any(page in answer for page in pages):
        return answer
    # Any file the answer names is a citation: "Fuente: ambito.com (datasets/dolar.md)".
    cited = _MODEL_REFERENCE.search(answer) or looks_cited(answer)
    notes = _INJECTED_EXTRA if cited else _INJECTED_NOTE
    note = notes[_lang(language)][len(pages) > 1].format(names=", ".join(pages))
    return f"{answer.rstrip()}\n\n{note}"


def resolve_injected(
    answer: str, pages: list[str], used: Collection[str], language: str | None,
    threshold: float = 0.5,
) -> tuple[str, list[tuple[int, int]]]:
    """`answer` with the note that splits the injected `pages` into apparently used
    (in `used`) and apparently not used. The note states `threshold`, the probability
    from which the verifier counts a sentence as supported.

    The note replaces the undetermined-reference note of `pages`. With no such note,
    the first reference line the model wrote is labelled as the model's, and the
    note goes below it. With neither, or with no `pages`, `answer` stays as it is.

    Returns the new answer and its edits, as `(offset in answer, change of length)`
    in order, so the offsets of the text after each edit can be shifted."""
    if not pages:
        return answer, []
    lang = _lang(language)
    template, none = _VERIFIED_NOTE[lang]
    number = f"{threshold:g}"
    note = template.format(
        used=", ".join(p for p in pages if p in used) or none,
        unused=", ".join(p for p in pages if p not in used) or none,
        threshold=number.replace(".", ",") if lang == "es" else number,
    )
    for variants in (*_INJECTED_NOTE.values(), *_INJECTED_EXTRA.values()):
        old = variants[len(pages) > 1].format(names=", ".join(pages))
        at = answer.find(old)
        if at >= 0:
            return answer[:at] + note + answer[at + len(old):], [(at, len(note) - len(old))]
    match = _MODEL_REFERENCE.search(answer)
    if not match:
        return answer, []
    label_at = match.end(1)
    line_end = answer.find("\n", label_at)
    line_end = len(answer) if line_end < 0 else line_end
    label, below = _MODEL_LABEL[lang], f"\n\n{note}"
    text = answer[:label_at] + label + answer[label_at:line_end] + below + answer[line_end:]
    return text, [(label_at, len(label)), (line_end, len(below))]


# The reference line the code builds from the citation marks, before and after the sentence
# verifier. Both match `checkable._CITATION_LINE`, so no check reads them as prose, and
# neither matches `_MODEL_REFERENCE`.
_CITED_LINE = {
    "es": ("Referencia según las citas del modelo", "Referencia según las citas comprobadas", "ninguna"),
    "en": ("Reference according to the model's citations", "Reference according to the checked citations", "none"),
}


def file_names(pages: Iterable[str]) -> list[str]:
    """The file names of `pages`, without the datasets, which `ensure_citation` cites."""
    return _dedupe([p.rsplit("/", 1)[-1] for p in pages if not p.startswith("datasets/")])


def mark_cited(answer: str, cited: Iterable[str], injected: list[str], language: str | None) -> str:
    """`answer` with the reference line of the pages its marks cite. A reference line that
    the model wrote is labelled as the model's, as `mark_injected` does."""
    lang = _lang(language)
    line = _model_reference_line(answer, injected)
    if line is not None:
        answer = answer[:line[0]] + _MODEL_LABEL[lang] + answer[line[0]:]
    names = file_names(cited)
    return f"{answer.rstrip()}\n\n{_CITED_LINE[lang][0]}: {', '.join(names)}." if names else answer


def resolve_cited(answer: str, cited: Iterable[str], language: str | None) -> tuple[str, list[tuple[int, int]]]:
    """`answer` with the line of `mark_cited` replaced by the pages of the supported
    sentences, and its edits, as `resolve_injected` returns them."""
    before, after, none = _CITED_LINE[_lang(language)]
    at = answer.rfind(f"{before}: ")
    if at < 0:
        return answer, []
    end = answer.find("\n", at)
    end = len(answer) if end < 0 else end
    line = f"{after}: {', '.join(file_names(cited)) or none}."
    return answer[:at] + line + answer[end:], [(at, len(line) - (end - at))]


_CITATION_MARKERS = (".md", ".docx", ".doc", ".pdf", ".txt", ".csv")


def looks_cited(text: str) -> bool:
    """Heuristic: a grounded answer names its source.

    A curated wiki page (``*.md``) or the source document it came from
    (``*.docx`` / ``*.pdf`` …) — the pre-retrieval curated path cites the source
    document, so matching only ``.md`` would miss it and read as uncited.
    """
    return any(marker in (text or "") for marker in _CITATION_MARKERS)


# ── the answer for another screen ────────────────────────────────────────────

# The openings of the notes about the wiki pages, up to the names of the pages.
_PAGE_NOTES = tuple(
    [variant.split("{names}", 1)[0]
     for notes in (_INJECTED_NOTE, _INJECTED_EXTRA) for variants in notes.values() for variant in variants]
    + [f"{label}: " for before, after, _ in _CITED_LINE.values() for label in (before, after)]
    + [note for notes in TABLE_NOTE.values() for note in notes]
)
# "Referencia: x.md", "**Fuentes:** x.docx, y.md": a label at the start of a line, and the rest.
_LABELLED = re.compile(r"^[\s>*_\-]*(?:referencias?|references?|fuentes?|sources?)\b[^:]{0,40}:[*_]*(?P<rest>.+)$",
                       re.IGNORECASE)
_SEPARATOR = re.compile(r"[,;]|\s+(?:y|e|and)\s+")
_WIKI_LINK = re.compile(r"(?P<image>!?)\[(?P<text>[^\]\n]*)\]\((?!https?://|mailto:)[^)\n]*\)")
_PARENTHESES = re.compile(r"[ \t]*(?<!\])\((?P<inside>[^()\n]+)\)")


def _names_only_files(text: str, *, spaces: bool) -> bool:
    """True if `text` is a list of file names of the wiki, linked or not, and nothing else.

    A file name can have spaces, and so can a sentence that ends with one. With `spaces`
    False, a name with a word in lower case is not taken as a file name: "(30 días según
    caucion.md)" says more than the name of a file, and "(12 Cauciones.docx)" does not."""
    items = [item.strip(" \t*_`") for item in _SEPARATOR.split(text.strip().rstrip("."))]
    for item in items:
        name = item.split("](", 1)[1].rstrip(")") if item.startswith("[") and "](" in item else item
        if "://" in name or not name.lower().endswith(_CITATION_MARKERS):
            return False
        if not spaces and " " in name and any(word[0].islower() for word in name.split()):
            return False
    return True


# The warning of an answer that comes from a source document, for that same reader.
_CLIENT_WARNING = {
    get_locale("es").tier2_warning.strip(): "> ⚠️ Conviene verificar esta respuesta antes de usarla.",
    get_locale("en").tier2_warning.strip(): "> ⚠️ Please verify this answer before you use it.",
}


def without_wiki_references(answer: str) -> str:
    """`answer` for a reader who does not see the wiki, such as the user of a chatbot.

    The lines that name files of the wiki go, written by the code or by the model, and so
    does the note on who wrote the figures. A link to the wiki becomes its text. The warning
    of an answer that comes from a source document stays, in words that do not name the
    wiki. These stay as they are: a source outside the wiki ("Fuente: bcra.gob.ar"), a link
    to the web and any other warning. The rest of the text does not change."""
    for warning, shown in _CLIENT_WARNING.items():
        answer = answer.replace(warning, shown)
    kept = []
    for line in answer.split("\n"):
        labelled = _LABELLED.match(line)
        if line.startswith(_PAGE_NOTES) or (labelled and _names_only_files(labelled["rest"], spaces=True)):
            continue
        line = _WIKI_LINK.sub(lambda m: "" if m["image"] else m["text"], line)
        kept.append(_PARENTHESES.sub(
            lambda m: "" if _names_only_files(m["inside"], spaces=False) else m[0], line))
    return re.sub(r"\n{3,}", "\n\n", "\n".join(kept)).strip()
