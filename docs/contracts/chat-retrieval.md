# Chat Retrieval & Grounding Contracts

> Cross-layer contracts for the chat path (retrieval → plan → answer → citation).
> Captured after the vocab/pre-retrieval UAT surfaced three defects that each
> came from violating one of these. Executable: names files, functions, fields.

---

## 1. FTS5 queries must be sanitized before `MATCH`

**Contract.** `domain.tools.search.search_chunks(db_path, query, ...)` stems each
word of `query` (`stem_fts_query`, which keeps the FTS5 syntax as written) and
passes the result to `chunks_fts MATCH ?`. FTS5 reads `,` `?` `¿` `"` and the
bare keywords `AND`/`OR`/`NOT`/`NEAR` as **query syntax**, so a natural-language
question raises `sqlite3.OperationalError` — which `search_chunks` **catches**: it
logs a warning and returns `[]`. The caller therefore sees "no hits", not an
error.

**Any caller that passes user/NL text MUST first turn it into a valid MATCH
expression.** Reference implementation:

```python
_fts_query(text: str, language: str | None = None) -> str
retrieve_wiki(db_path, query, *, limit=6, language: str | None = None,
              summaries=(), named=(), topical=()) -> list[str]
retrieve_source_chunks(db_path, query, *, limit=4, language: str | None = None) -> list[str]
```

Tokenize `\w+`, drop `language`'s stop words and ≤2-char tokens, `OR`-join each
token quoted (`"plazo" OR "fijo"`). Its callers are the two pre-retrieval
wrappers, the retry with the sources (`Q_RETRY_SOURCES`) and the suggested pages of
a refusal (`refusal.py`). The model's own `search_chunks` tool is exempt because
the model already emits keyword queries.

**Stop words are per language, and a new wiki language MUST add an entry.**
`_STOPWORDS: dict[str, frozenset[str]]` is keyed by ISO code; `_stopwords(lang)`
falls back to `"en"`, matching `wiki_settings.load_wiki_language`. The sets stay
**separate, never merged**: a function word in one language is a content word in
another — Spanish `son` is English "son", present in six chunks of the fairy-tale
corpus, so one shared list would drop the key word of *"Who is the king's son?"*.

| Case | Input | Forwarded to MATCH |
|------|-------|--------------------|
| Good | `_fts_query("¿le gano a la inflación?", "es")` | `"gano" OR "inflación"` → hits |
| Good | `_fts_query("What is the capital of France?", "en")` | `"capital" OR "France"` → 0 wiki hits |
| Bad  | raw `"¿le gano a la inflación?"` | `OperationalError` → `[]`, with a logged warning |
| Bad  | `_fts_query("What is the capital of France?", "es")` | `"What" OR "the" OR …` → matches nearly every chunk |
| Edge | `_fts_query("¿? , .")` | `""` → `search_chunks` short-circuits to `[]` |
| Edge | `_fts_query(q, "it")` — unknown language | English set applied (documented fallback) |

**Two regression bugs this prevents.** (1) Hybrid pre-retrieval was dead for
every real Spanish question — the gate refused covered topics because retrieval
always returned empty. (2) With a Spanish-only stop-word list, an English wiki
matched `the` in nearly every chunk, so `wiki_hits` was **never empty**; because
`doc_hits` is computed only when `wiki_hits` **is** empty (§3), the Tier-2
raw-source branch was unreachable. Measured on the shipped demo: *"What is the
capital of France?"* went 6 injected chunks → 0, and *"Tell me about
Cinderwench"* — an ingest-generated alias no curated page mentions — went
unreachable → Tier 2 with 4 fragments.

Tests: `tests/unit/test_chat_retrieve.py` —
`test_english_function_words_do_not_reach_fts`,
`test_stopword_sets_are_language_specific_not_merged`,
`test_unknown_language_falls_back_to_english`.

---

## 1b. Injected blocks are labelled by page, with front-matter stripped

**Contract.** `domain.chat.preretrieval._format_hits(rows) -> list[str]` turns
`search_chunks` rows into the text handed to the model. Each block is:

```text
[<path><filename>]
<content, front-matter removed>
```

Two rules, and they are **coupled — do not apply one without the other**:

1. **Label = `row["path"] + row["filename"]`.** `path` alone is
   `/wiki/concepts/` for *every* concept page, so labelling by it gives the model
   several blocks it cannot tell apart — in the one mode whose prompt asks it to
   cite. `filename` is present in the row.
2. **Strip front-matter** (`datasets.frontmatter.split_frontmatter`). It is
   metadata, not text to answer from — the same reason
   `retrieve_collection_pages` already strips it. A chunk that is *only*
   front-matter keeps it, so no block is ever emitted empty.

**Why coupled.** Nothing in code guarantees a citation on this path (§2 below:
`ensure_citation` reads tool returns, and the pre-retrieval agent holds no wiki
tools). In practice the model cited from the front-matter's `sources:` line, so
stripping it *before* the label identified the page would remove the attribution
and put nothing back.

| Case | Row | Emitted |
|------|-----|---------|
| Good | `path=/wiki/concepts/`, `filename=glass-slipper.md`, content with front-matter | `[/wiki/concepts/glass-slipper.md]` + body only |
| Base | source chunk, `path=/sources/`, no front-matter | passes through unchanged |
| Bad  | label from `path` alone | six blocks all reading `[/wiki/concepts/]` |
| Edge | chunk that is *only* front-matter | kept verbatim rather than emptied |
| Edge | `content` blank/whitespace | row dropped |

**Note on granularity.** Blocks are *chunks*, not whole pages — Tier 1 injects
the 6 best-ranked, Tier 2 the 4 best. In both shipped demos every wiki page fits
in one chunk (longest ≈ 400 of the 512-token budget), so chunk == page there **by
margin, not by design**. A longer page arrives in pieces of which only the first
carries the heading, which is the case the label rule exists for.

Tests: `tests/unit/test_chat_retrieve.py` —
`test_injected_block_is_labelled_by_page_not_directory`,
`test_injected_block_drops_front_matter`,
`test_chunk_that_is_only_front_matter_keeps_it`,
`test_block_without_front_matter_is_untouched`.

---

## 1c. The search mode of a turn travels in a context variable

**Contract.** The four searches of the chat (`retrieve_wiki`, `retrieve_source_chunks`,
`search_wiki_fts`, `search_source_chunks`) run their keyword search and pass its rows to
`domain.tools.retrieval.combine(db_path, text, lexical, *, scope, limit)`, which returns the rows
the model receives. Then they call `record(rows, lexical)`.

- The mode is the `Session` opened by `retrieval.using(mode, embedder)`. The tools of the agent
  receive only the path of the index, so it cannot be an argument.
- Without a session, or in the `lexical` mode, `combine` returns the same list object it received.
- A failure of the vector search, or a scope without vectors, returns the keyword rows. The turn
  never fails because of the vector search, and the answer says which of the two happened
  (`Report.failed`, `Report.no_vectors`).
- `search_chunks` does not change. Lint, repair, the suggestions of a refusal and the search box
  use it to know **whether a topic exists**. The vector search always returns rows, so it cannot
  answer that question.
- `nearest` has no distance limit. The distances of questions about the wiki and about other
  subjects overlap (0.136–0.233 and 0.196–0.324, measured on three example wikis).

- The node `Q_KEY_ROWS` calls `record_data_rows()` when it gives the model the rows of a key that
  the question names. The report then has `only_by_meaning=False`: "¿Y el blue?" gets its price
  from `datasets/dolar.md`, not from the nearest fragments.

- In the pre-retrieval mode, a question that names no topic, no data and not the whole wiki is
  refused by the keyword search and searched by the vector and hybrid ones (node
  `Q_BEYOND_ROSTER`): "¿Quién fue Wilhelm Grimm?" finds the page `hermanos-grimm.md`. The model
  decides whether the fragments answer. The blacklist refuses in every mode.
- After `Q_BEYOND_ROSTER`, the fragments of a search that went on by keywords are dropped
  (`beyond_roster_hits`): one shared word let a fragment answer about CEDEARs, which is why the
  roster exists.
- The trace records each step: the search mode of the turn (`C_WHICH_MODE`), the search that found
  each fragment and the reason of a fallback (`attributes`, in every search node and in
  `Q_RETRY_SOURCES`), and the reason of the warning (`C_MEANING_WARNING`).

**A new search of the chat MUST go through `combine` and `record`**, or the answer shows a list of
fragments that is not what the model received.

Tests: `tests/unit/test_retrieval.py`, `tests/unit/test_vector_store.py`,
`tests/unit/test_workflow_input_checks.py`,
`tests/web/test_vector_search.py`.

---

## 1d. Citation marks live between the prompt and the output workflow

A user reads «Tiene un plazo mínimo de 180 días.¹», with a number that links to the page. The
model wrote «Tiene un plazo mínimo de 180 días. [P3]».

**Contract.** In the pre-retrieval mode, with `[pre_retrieval] citation_marks` (on by default),
`preretrieval.compose_prompt` writes a line `[Pn]` before each fragment of the injected context
and appends `prompts/citation_marks.<lang>.md` to the prompt
(`citations.number_blocks`). `compose_prompt` builds the prompt of Q_PROMPT and of the retry
Q_RETRY_SOURCES.

- **The numbers exist only in the prompt.** `plan.blocks`, `plan.context` and the
  `ContextPassage` objects have no numbers. The figure check, the judge, the evidence quote,
  the resent passages and the audit page read them. Without the lines `[Pn]`, the text of the
  prompt is the text of the context, character by character.
- **The model receives** the numbered context, the question and the instruction. With the switch
  off, the prompt has no byte more than before. A context that already holds a text such as
  `[P3]` goes without marks.
- **The marks do not reach the history or the saved pages.** Q_READ_MARKS, the first step of the
  output workflow, takes them out before any check. `Message.content`, the draft of a saved page
  and `raw_answer` (the button «Model answer») hold the clean text.
- **The numbers of an answer belong to the call that wrote it.** `FirstRound` keeps the fragments
  of the first call, so Q_KEEP_FIRST reads the first answer with them.
- **Every test of the text reads it clean.** `evidence_check` and Q_RETRY_SOURCES call
  `citations.read_marks` before they look for the quoted sentence or the refusal sentence.
- **The result travels beside the text:** `ChatResult.citations` (a `CitationReport`), and
  `Message.citations` in the web interface, which shows the numbers again after a reload. It is
  None for a refusal, without marks, and in the agent and streaming modes.
- **The reference line.** When a mark names a fragment, `mark_cited` adds `Referencia según las
  citas del modelo: <pages>.` After the sentence verifier, `resolve_cited` replaces it with
  `Referencia según las citas comprobadas: <pages of the supported sentences, or ninguna>.`
  `graders._line_refs` reads the first form and not the second.

A valid citation does not prove that the fragment says the same as the sentence.

Tests: `tests/unit/test_citations.py`, `tests/unit/test_citation_prompt.py`,
`tests/unit/test_citation_output.py`, `tests/web/test_citation_screens.py`.

---

## 2. The citation format is `Referencia:` / `Fuente:` lines, not parentheses

**Contract.** The canonical citation an answer carries is a **trailing line**:
- `Referencia: <wiki page or source file>` — from a curated page or a document
- `Fuente: <external origin>` — for a datum's external origin (e.g. `ambito.com`)

In a wiki that is not in Spanish (`[wiki].language`), the code writes the English
labels `Reference:` and `Source:`. The language of the wiki decides, not the language
of the answer: a question in Spanish in the wiki `nutrition` gets `Source:`.

This is specified in every wiki's `wiki_config.toml` system prompt and emitted
deterministically by `domain.chat.postprocess.ensure_citation`. An inline
parenthesized `(wiki/….md)` may *also* appear, but is **not** the guaranteed
form.

**Any code that detects, counts, or extracts citations MUST recognize the
line form, with the labels in both languages** (and source-doc extensions `.docx`/`.pdf`, not only `.md`).
Reference: `domain.eval.graders._CITATION_LINE` / `_line_refs`, and
`domain.chat.postprocess._CITATION_MARKERS` / `looks_cited`.

| Case | Answer ends with | `has_citation` / `cited` |
|------|------------------|--------------------------|
| Good | `Referencia: wiki/concepts/caucion-bursatil.md` | True |
| Good | `Fuente: ambito.com` | True |
| Good | `... (wiki/summaries/x.md).` | True |
| Bad  | no reference line, no `(…​.md)` | False |

**Regression bugs this prevents (bit twice):** `postprocess.looks_cited` matched
only `.md` → a curated answer citing a `.docx` read as uncited/ungrounded;
`graders.has_citation` matched only parenthesized refs → the `uat_finanzas`
concept-citation check false-failed a correctly cited answer. Tests:
`test_chat_postprocess.py`, `test_eval_graders.py`.

---

## 3. Pre-retrieval plan order — both tiers gated on the roster

The nodes of the plan (from Q_PAGE_FOUND to Q_ROSTER_REFUSAL in the order of the table) and of the whole pre-retrieval turn are in
`docs/query_nodes.md`, section 2; `tests/unit/test_flow_nodes.py` keeps that
document and the tracing calls of the code in step. The flowcharts of the two
workflows of the mode are in `docs/workflow_diagrams.md`, generated from the
graphs.

**Contract.** `domain.chat.preretrieval.plan_retrieval(question, *, blacklist,
wiki_hits, doc_hits, has_data, in_roster, collection_hits=[])` decides in this
order:

1. `is_blacklisted` → **refuse** (blacklist wins over any hit).
2. `wiki_hits and in_roster` → **Tier-1 curated** (inject, no verify).
3. `collection_hits` → **Tier-1 curated** (inject the collection pages, no verify).
4. `has_data` → **tools only** (no injected context; `query_dataset` /
   `estimar_alternativas`).
5. `doc_hits and in_roster` → **Tier-2 raw doc** (inject, verify vs source + warn).
6. else → **refuse** without invoking the model.

**Both** tiers are gated on `in_roster` (the coverage *padrón*), because lexical
FTS can match a curated or raw chunk on a shared word for an uncovered topic — so
the padrón, not the search hit, is the coverage authority. `has_data` is checked
**before** Tier-2 so a data question (e.g. "¿a cuánto el billete verde?") reaches
`query_dataset` instead of being answered from raw prose.

**The collection branch is deliberately outside the padrón**, because the padrón
cannot answer for it: a question about the collection as a whole ("what is in
this wiki?", "compare all of them") names no item, so a roster of item names is
the wrong instrument — widening it with summary and document titles was measured
and leaves every such question uncovered. It sits **after** Tier 1 so a question
that is both collection-shaped and names covered subjects gets those pages rather
than the overview, and **before** `has_data` so "what data do you have?" reaches
the overview rather than the tools. It cannot fire without something to inject:
`retrieve_collection_pages` returns `[]` when the wiki has neither
`wiki/overview.md` nor `wiki/index.md`, and the question then refuses as before.

**Caller (`pre_retrieval_answer`) computes, in the reading diagram's order:**
first `is_blacklisted(q)`, by whole normalized word (the blacklist is never
stemmed); for a question that passes it,
`has_data = mentions_known_data(q, categories, aliases, language=…, exact=keys)
or advisory_intent(q, intent.advisory, intent.advisory_shapes)` — the second
disjunct routes a generic advisory question (an amount + horizon, no named
instrument) to the tools instead of refusing. `intent` is
`preretrieval.intent_lists(turn)`: the `[intent]` section of the config, the base
lists for the keys it lacks (`domain/chat/intent.py`), resolved once per turn. A
wiki without an active advisory domain has no shapes, and `advisory_intent` is
False.
`in_roster = mentions_known_data(q, categories ∪ concept page names, aliases,
language=…, exact=keys)`. Categories, concept-page titles and aliases compare by
Snowball stem in the wiki's language (`domain/text/stemming.py`); the dataset
keys compare by whole normalized word. The wiki search runs only when
`in_roster` is true, and the source search only when it also found no page;
`collection_hits = retrieve_collection_pages(workspace) if collection_intent(q,
intent.collection, intent.language) else []` — read off disk, since `overview.md` and `index.md` have no `documents`
row and are invisible to FTS.

Tests: `test_chat_retrieval_plan.py`, `test_chat_pre_retrieval_answer.py`,
`test_chat_scope.py`, `test_chat_collection_intent.py`, `test_chat_intent.py`.

## 3b. Tier 1 from wiki pages also carries the dataset the question names

**Contract.** When the plan is Tier 1 from wiki pages (branch 2 of section 3,
span `Q_AGENT_PAGES`), `pre_retrieval_answer` calls
`dataset_injection(question, source, config.data_aliases, language)` and appends
its blocks to the injected context. A category is named when the question names
the category, one of its keys, or an alias of either, by whole normalized word.
For each named category:

1. The question names keys of it → the code injects those keys' rows, rendered
   by `format_rows_as_table` (`domain/chat/dataset_tools.py`), under the label
   `[datasets/<categoria>.md]` (span `Q_KEY_ROWS`).
2. The question names no key → the code injects only the category's key names,
   without values (span `Q_KEY_NAMES`).

**Why.** The wiki pages hold no values, and the model, told to answer from the
context, called `query_dataset` only when the bank in the question matched the
example in the tool's docstring: 0 of 3 runs for Banco Galicia (measured
2026-09-28). With the rows injected, 3 of 3 runs give the dataset's rates.

**Citation.** Injected rows carry no tool call, so the caller passes
`extra_references` (`<categoria>.md`) and `extra_fuentes` (the rows' `fuente`)
to `ensure_citation`.

**Keys offered.** `offer_available_keys` appends one line,
``Datos disponibles en `<categoria>` (<clave>): …``, when the model called
`query_dataset` with a key the category lacks and the answer names none of the
category's keys. A concept question makes no such call and gets no line.

Tests: `test_chat_dataset_injection.py`.
