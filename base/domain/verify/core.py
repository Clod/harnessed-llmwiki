"""Verify the sentences of an answer against the passages the model read.

For each checked sentence the core pairs it with the passages most like it,
asks the verifier for the entailment probability of each pair and keeps the best
passage. A sentence is supported when that probability reaches the threshold.
The answer is not changed.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from domain.chat import refusal
from domain.chat.config import DEFAULT_VERIFY_THRESHOLD
from domain.verify.checkable import generated_spans, is_checkable, is_lead_in, plain_text
from domain.verify.models import (
    CitedSentence,
    ContextPassage,
    Fragment,
    Passage,
    SentenceResult,
    VerificationReport,
    image_source,
)
from domain.verify.passages import split_context, split_passages
from domain.verify.preselect import select_candidates
from domain.verify.sentences import split_sentences
from domain.verify.verifier import Verifier, lexical_overlap

DEFAULT_THRESHOLD = DEFAULT_VERIFY_THRESHOLD
# Pairs per sentence: the passages with the highest lexical overlap. It bounds
# the cost on the CPU: a page of 40 passages and 10 sentences would be 400 pairs.
MAX_PASSAGES_PER_SENTENCE = 6


def _scores(verifier: Verifier, pairs: list[tuple[str, str]]) -> list[float]:
    scores = verifier.entailment(pairs) if pairs else []
    if len(scores) != len(pairs):
        raise ValueError(f"the verifier returned {len(scores)} scores for {len(pairs)} pairs")
    return list(scores)


def _cited_passages(numbers, by_number, limit) -> list[tuple[Passage, tuple[int, ...]]]:
    """The premises of the fragments `numbers`, each with the numbers it stands for: the
    passages of each fragment and, with two or more, their texts together when they fit."""
    fragments = [by_number[n] for n in numbers]
    premises = [(p, (f.number,)) for f in fragments
                for p in split_passages(ContextPassage(f.page, f.premise), limit)]
    joined = "\n\n".join(f.premise for f in fragments)
    if len(fragments) > 1 and len(joined) <= limit:
        premises.append((Passage(fragments[0].page, joined), tuple(numbers)))
    return premises


def _fragment_of(passage: Passage, sentence: str, fragments: Sequence[Fragment]) -> tuple[int, ...]:
    """The fragment of the page of `passage` that is most like `sentence`; () when the page
    has none (the return of a tool)."""
    same = [f for f in fragments if f.page == passage.page]
    if not same:
        return ()
    return (max(same, key=lambda f: (lexical_overlap(f.text, sentence), -f.number)).number,)


def verify_answer(
    answer: str,
    context: Sequence[ContextPassage],
    verifier: Verifier,
    *,
    threshold: float = DEFAULT_THRESHOLD,
    generated: Iterable[str] = (),
    max_passages_per_sentence: int = MAX_PASSAGES_PER_SENTENCE,
    candidates: int | None = None,
    language: str = "en",
    cited: Sequence[CitedSentence] = (),
    fragments: Sequence[Fragment] = (),
) -> VerificationReport:
    """The report of `answer` against `context`.

    `generated` holds texts the code appended to the answer (the advisory
    table); the verifier skips them. With `candidates`, each sentence keeps its
    `candidates` passages best ranked by full-text search in `language`
    (`domain/verify/preselect.py`) instead of the lexical-overlap cap.

    `cited` are the sentences of `answer` with citation marks and `fragments` the numbered
    fragments (`domain/chat/citations.py`). A sentence with a mark is compared first with the
    fragments it names; without support there, with the passages most like it, as a
    sentence without marks: a wrong mark never costs a sentence its support.
    """
    if refusal.is_refusal(answer):
        return VerificationReport((), verifier.name, threshold)   # the code wrote it
    by_span = {(c.start, c.end): c for c in cited}
    spans = generated_spans(answer, generated)
    sentences = [s for s in split_sentences(answer) if is_checkable(s, answer, spans)]
    if fragments:       # with citation marks: a lead-in and a notice `[P0]` state no datum
        sentences = [s for s in sentences
                     if not ((mark := by_span.get((s.start, s.end))) and mark.notice)
                     and (mark or not is_lead_in(s.text))]
    if not sentences:
        return VerificationReport((), verifier.name, threshold)

    passages = split_context(context, verifier.max_passage_chars)
    possible = len(passages)
    plain = [plain_text(s.text) for s in sentences]
    pairs: list[tuple[str, str]] = []
    owners: list[tuple[int, int]] = []
    if candidates is not None:
        kept = select_candidates([p.text for p in passages], plain, candidates, language)
    else:
        kept = [
            sorted(range(len(passages)), key=lambda j: -lexical_overlap(passages[j].text, text))
            [:max_passages_per_sentence]
            for text in plain
        ]
    # First round: each sentence with a mark, against the fragments its mark names.
    by_number = {f.number: f for f in fragments}
    marks = [by_span.get((s.start, s.end)) for s in sentences]
    named: dict[int, tuple[int, ...]] = {}          # passage index -> the numbers it stands for
    for i, mark in enumerate(marks):
        for passage, numbers in _cited_passages((mark.numbers or mark.inherited) if mark else (),
                                                by_number, verifier.max_passage_chars):
            named[len(passages)] = numbers
            pairs.append((passage.text, plain[i]))
            owners.append((i, len(passages)))
            passages.append(passage)
    scores = _scores(verifier, pairs)
    settled = {i for (i, j), score in zip(owners, scores, strict=True)
               if score >= threshold and not passages[j].image}
    # Second round: the other sentences, against the passages most like them, as without marks.
    rest = [(i, j) for i in range(len(plain)) if i not in settled for j in kept[i]]
    second = [(passages[j].text, plain[i]) for i, j in rest]
    scores += _scores(verifier, second)
    pairs += second
    owners += rest

    # The best passage of a sentence. The source text wins (D7 of the image design): a
    # passage of the text that reaches the threshold is preferred to a generated
    # description, and a description is the best passage only when no text passage
    # reaches the threshold.
    best: dict[int, tuple[float, int]] = {}
    best_text: dict[int, tuple[float, int]] = {}
    best_image: dict[int, tuple[float, int]] = {}
    for (i, j), score in zip(owners, scores, strict=True):
        if i not in best or score > best[i][0]:
            best[i] = (score, j)
        kind = best_image if passages[j].image else best_text
        if i not in kind or score > kind[i][0]:
            kind[i] = (score, j)
    for i in best_image:
        if i in best_text and best_text[i][0] >= threshold:
            best[i] = best_text[i]
        elif best_image[i][0] >= threshold:
            best[i] = best_image[i]

    total = len(sentences) * possible
    results = []
    for i, sentence in enumerate(sentences):
        score, j = best.get(i, (0.0, -1))
        passage = passages[j] if j >= 0 else None
        citation = named.get(j) or (_fragment_of(passage, sentence.text, fragments) if passage else ())
        mark = marks[i]
        own = mark.numbers if mark else ()
        results.append(SentenceResult(
            sentence.start, sentence.end, sentence.text,
            supported=score >= threshold, probability=score,
            page=image_source(passage.page, passage.image) if passage else None,
            passage=passage.text if passage else None,
            citation=citation if score >= threshold else (),
            corrected=score >= threshold and bool(own) and not set(citation) <= set(own),
        ))
    return VerificationReport(
        tuple(results), verifier.name, threshold,
        pairs=len(pairs), pairs_possible=total,
    )
