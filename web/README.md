# web — the web application

A FastAPI application that renders HTML with Jinja2, updates the page with HTMX,
and streams the chat answers and the progress of long operations as
Server-Sent Events (SSE). The routes call `base/services/` (`wiki.py`,
`chat.py`, `ingest.py`, `verification.py`, `vocabulary.py`, `settings.py`,
`model_test.py`) and hold no application logic.

## Launch

```
uv sync --group web
WIKI_PATH=/path/to/wiki WIKI_HOME=/path/to/folder-of-wikis \
  uv run --group web uvicorn web.app:app --port 8765
```

Open http://localhost:8765. The server listens on `localhost` and has no
authentication: it is for one user on one machine. A request that changes something
and that a page of another site sends is answered with 403 (`web/app.py`,
`SameOrigin`). A reverse proxy must pass the `Host` header of the browser: over
plain HTTP to an address that is not `localhost`, the browser sends no
`Sec-Fetch-Site`, and the application compares `Origin` with `Host`.

## Environment variables

| Variable | Use | Read in |
|---|---|---|
| `WIKI_PATH` | The wiki selected by default. | `web/settings.py` |
| `WIKI_HOME` | The folder the picker scans for wikis. Without it, the parent folder of `WIKI_PATH`; without both, the home folder of the user. | `domain/wiki_registry.py`, `resolve_wiki_home` |
| `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` | The model of the chat. | `base/config.py` |
| `WIKI_LLM_BASE_URL`, `WIKI_LLM_API_KEY`, `WIKI_LLM_MODEL` | The model of the ingestion. Each falls back to its `LLM_*` value. | `base/config.py` |
| `VISION_BASE_URL`, `VISION_API_KEY`, `VISION_MODEL` | The vision model that describes images (`[images] describe = true`) and reads scanned PDFs with the `vision` engine. Each falls back to its `WIKI_LLM_*` value, and that one to its `LLM_*` value. The Settings screen edits them. | `base/config.py`, `settings.py` |
| `OCR_ENGINE` | The OCR engine for PDFs with no text layer: `none` (default), `tesseract` or `vision`. The Settings screen edits it. | `base/config.py` |
| `OCR_BASE_URL`, `OCR_API_KEY`, `OCR_MODEL` | The model of the `vision` engine. Each blank value takes the `VISION_*` value, then the `WIKI_LLM_*` value, then the `LLM_*` value. | `base/domain/ingestion/ocr.py` (`vision_config`) |
| `WIKI_TRACE=1` | Writes the spans of each chat turn and ingestion to `<wiki>/.llmwiki/traces/spans.jsonl`. | `domain/tracing.py` |

The application reads the `.env` file at the repository root.

## Layout

| Path | Content |
|---|---|
| `app.py` | `create_app(settings)`: the application factory. `app`: the instance uvicorn loads. |
| `settings.py` | `WebSettings`: the wiki folders and the model settings. |
| `state.py` | `AppState`: the open wikis, the conversations, the pending turns and the running operations. One per application. |
| `deps.py` | The context every screen shares: the header, the index column. |
| `i18n.py` | The interface language: the catalogs, the choice of language (`negotiate`), `_()`, `N_()`, `ngettext()`. No FastAPI import. |
| `i18n_extract.py` | Extracts the message ids of `web/` and updates the catalogs: `uv run --group web python -m web.i18n_extract`. |
| `locale/` | `messages.pot` and `<lang>/LC_MESSAGES/messages.po`: one catalog per language except English, the source. |
| `routes/lang.py` | `POST /lang`: sets the `ui_lang` cookie and returns to the page the switch was on. |
| `routes/picker.py` | The wiki picker and its folder browser. Creating a wiki in the browser asks its language (`language` of `POST /open`); `services.wiki.open_wiki` writes only `[wiki] language` into the new wiki's `wiki_config.toml`. |
| `routes/pages.py` | View, edit, verify (`POST /w/{wiki_id}/verify/{page}`) and delete a page; the text search of the index column (`GET /w/{wiki_id}/search?q=`, `services.wiki.search_page_text`), which returns `templates/_search_results.html`, one entry per page with its section and a fragment of its text; the live preview of the editor (`POST /w/{wiki_id}/preview/{page}`, rendered by `render.py`, nothing saved); the source documents at `/w/{wiki_id}/view/{filename}`; the images kept from a source at `/w/{wiki_id}/images/{document_id}/{file}` (a `.desc.json` description file is not served); a sentence supported only by the generated description of an image is marked with a dotted underline and a link to the image. |
| `routes/chat.py` | A chat turn over SSE (the line under each answer, `templates/_chat_meta.html`, gives the mode and the tokens of the turn and of the conversation), the thread of a conversation, clear, and the two steps of saving: the draft (`/chat/draft`, which opens the review dialog), the preview, the verification of the draft (`/chat/verify-draft`), and the write of the page the user approved (`/chat/save`). |
| `routes/audit.py` | The audit page of a conversation (`/w/{wiki_id}/audit/{conversation_id}`): its index, the summary and, for each answer, the criterion (the path of the question through the nodes), the passages the wiki gave the model and the text of the model. The buttons Criterion, Sources and Model answer of the reading screen open it at the last answer (`templates/_audit_buttons.html`). The page has two columns that scroll apart: on the right, the Mermaid diagrams of the selected turn (`audit_diagram.py`), with the nodes of the turn highlighted. A pre-retrieval or agent turn shows three: the input workflow and the output workflow, generated from the graphs (`graph.render()`) by the conversion of `base/domain/chat/workflow/flowchart.py`, which also writes `docs/workflow_diagrams.md`, and between them the call to the model with each tool it called. A streaming turn shows the diagram of section 1 of `docs/query_nodes.md`, read at run time. Selecting a turn replaces them (`static/js/audit-diagram.js`). |
| `routes/ingest.py` | Two screens and their operations, streamed over SSE. Ingest (`/w/{wiki_id}/ingest`): ingest, scan the `sources/` folder, delete a source. Maintain (`/w/{wiki_id}/maintain`): regenerate, verify every page (`/verify-all`), lint and repair, rebuild the index (`services.wiki.reindex`, no model call), delete stale pages. `GET /w/{wiki_id}/sources` returns the sources panel alone, which Ingest asks for again when an operation ends. The panel "Images" of the Maintain screen counts the images and starts "Describe the images" (`POST /w/{wiki_id}/describe-images`), a streamed operation under the wiki's lock, after a confirmation that states the number of images and the vision model. |
| `routes/history.py` | The history of the wiki and of each page: the list of commits, the revert as a streamed operation, the version of a page at a commit and its comparison with the current one. |
| `routes/conversations.py` | The conversations of the answers API, a section of the History screen: the filtered list, the audit of a recorded conversation (`/w/{wiki_id}/conversations/{id}`), the deletion of one or of every one of a user code, and the CSV and JSON Lines downloads. A user code or a searched text travels only in the body of a `POST`. |
| `conversation_log.py` | The SQLite file of the recorded conversations (`<wiki>/.llmwiki/conversations.db`). The answers API writes it; the History screen reads and deletes. No other module runs SQL on it. |
| `routes/relations.py` | The relations screen and the graph it draws (`relations.json`). |
| `routes/settings.py` | The Settings screen (`/w/{wiki_id}/settings`): the scalar keys of `wiki_config.toml` (`[assistant]`, `[pre_retrieval]`, `[verify]`, `[images]`), read with their defaults and saved through `services.settings` (one commit of the wiki). `[wiki] language` is shown read only. A save drops the cached agents of the wiki (`AppState.reset_agents`), as every change of the vocabulary does. The block Models edits the reading, ingestion and vision models of `.env` and the OCR engine, with the API keys as password fields that never show a saved key. Each group has three buttons. Test (`POST /w/{wiki_id}/settings/models/{group}/test`) runs the model test of the group (`services.model_test`) with the values of the form, as a streamed operation, one at a time in the server (`AppState.model_test_lock`), and writes nothing. The ? button opens a dialog with the explanation of the test (`static/js/settings.js`). Save (`POST /w/{wiki_id}/settings/models/{group}`) writes only the keys of its group (`web.settings.write_models`) and applies them to every open wiki without a restart (`AppState.set_models`). The vision group also writes `OCR_ENGINE`. `AppState.set_models` assigns the values to `config.settings` (`config.apply_values`), which the OCR engine and the vision model read at each ingestion. Save asks for a confirmation when those values were not tested or failed their last test (`AppState.model_tests`, in memory). |
| `routes/vocabulary.py` | The Vocabulary screen: the roster, the aliases, the rejected aliases and the blacklist of a wiki (`services.vocabulary`), and one route per change (`POST …/vocabulary/{op}`). |
| `routes/datasets.py` | The Data screen (`/w/{wiki_id}/data`): the data files of the wiki (`datasets/*.md`), and the front matter and the table of one of them. A file that cannot be read, or only in part, is listed with its reasons. Read only. |
| `routes/tools.py` | The Tools screen (`/w/{wiki_id}/tools`): every tool the chat can use, active or not in the open wiki, and the calculation functions behind the tools of each domain. The checkbox of a domain section enables the domain in the wiki (`POST /w/{wiki_id}/tools/domains/{name}`, `[domains] enabled` of `wiki_config.toml`). |
| `routes/help.py` | Help: `GET /help` (redirects to `/help/1`), `GET /help/{number}` (a chapter of the user manual in the interface language) and `GET /help/images/{lang}/{file}`. The header links to the chapter of the current screen (`manual.CHAPTER_OF`, by the `section` of the template). |
| `manual.py` | The chapters of `docs/user_manual/` and `docs/manual_usuario/`, read at each request and rendered: links between chapters stay in Help, and links to other files of the repository go to GitHub. No FastAPI import. |
| `render.py` | `render_markdown`: markdown to HTML with every internal reference rewritten to an application URL, including the links to kept images (`.llmwiki/cache/local/<id>/images/<file>` becomes the images route). No FastAPI import. |
| `templates/` | The Jinja2 templates. |
| `static/` | The CSS (design B, blue and yellow: every colour, size and spacing step is a custom property of `css/tokens.css`; `tests/web/test_design.py` checks the contrast) and the JavaScript, including `htmx.min.js` (htmx 2.0.4) and `htmx-ext-sse.js` (htmx-ext-sse 2.2.2) and `mermaid.min.js` (Mermaid 12.1.0, MIT; see `NOTICE`). `fonts/` holds the Geist and Geist Mono files (SIL Open Font License 1.1; see `NOTICE`): no screen requests anything from an external host. |

## Sentence verification

The checkbox "Verify the sentences" sits under the mode selector. It is valid
in "Pre-retrieval" and "Agent with evidence check", and its
state is kept in `localStorage` (`llmwiki.verify`). It is disabled in "No
verification" and when the local verifier is not installed; each tooltip says why (`static/js/reader.js`).

With the box checked, the answer streams as before. Then
`routes/chat.py:chat_stream` calls `services.chat.chat_turn_with_context`,
verifies each sentence of the answer against the passages the model read
(`domain/verify/`, in a thread), and sends one more SSE event, `verification`,
before `done`. The event replaces the answer bubble with the same answer, each
unsupported sentence wrapped in a `<mark>` with a tooltip, and a summary line.
The stored text of the answer has no `<mark>`. The message keeps the ranges of
the marks, so a reload of the thread shows them again. When the verification
fails, the bubble keeps the answer and the line says "Could not verify".

| `<mark>` class | When | Look |
|---|---|---|
| `unsupported` | a turn without citation marks: the agent mode, or `citation_marks = false` | yellow |
| `unconfirmed` | the sentence has a possible origin, almost always a valid citation, and the verifier does not confirm it | yellow, single underline |
| `no-support` | the sentence has no valid citation, and the verifier found no text that supports it | orange, double underline |

A turn without citation marks has the summary line "N of M sentences without
support". A turn with citation marks counts the two kinds apart: "N of M
sentences unconfirmed; K without support", and then the corrected citations,
when there are any.

## Citation numbers

A pre-retrieval answer shows after each sentence the number of the fragment it
cites (`[pre_retrieval] citation_marks`, on by default). `render.citation_chips`
builds the numbers from `Message.citations`, and `render_marked` inserts them.
The number links to the page or the source document, and its tooltip holds the
state and the sentence of the fragment most like the cited one. A sentence without a number can show "no
citation" or "notice". Without the verifier, a line under the answer counts the
sentences with a valid citation, when a citation is doubtful or missing. A valid
citation does not prove that the fragment says the same as the sentence.

The verifier is the local NLI model. The Maintain screen installs it into the
environment of the server (the line "NLI verifier", `domain.verify.install`), and so do
`python3 quickstart.py --with-verifier` and `uv sync --group web --group verify` (see
`CONTRIBUTING.md`). The threshold is
`[verify] threshold` in `wiki_config.toml`. `create_app(..., verifier=...)` takes
another verifier, as the tests do with `FakeVerifier`.

The figure check runs in the pre-retrieval and agent modes, with or without the verifier. The streaming mode runs no check. Each figure of the answer that no passage, table or question supports is wrapped in `<mark class="unsupported-figure">` (red) with a tooltip that names the nearest authorised value and its origin, and a line "N figures without support" follows the answer. The tolerance for rounded figures is `[verify] number_tolerance`. `web/render.py` `render_marked` draws both kinds of mark; a figure mark nests inside a sentence mark.

In the pre-retrieval mode, the radio group "Check that the pages answer the question" of the chat form chooses how the model workflow (`base/domain/chat/workflow/model_calls.py`) checks an answer written from the wiki pages: no check, the evidence quote (the answer opens with a sentence copied from the pages, and the code looks for it there) or the judge (a separate call to the model answers yes or no). A failed check keeps the answer and shows it with a warning that names the check; only a refusal of the model sends the turn to the retry with the source documents. The option "Jev — not implemented" is disabled: it marks an alternative that is not built. The route stores the choice in `Turn.relevance`; the other modes ignore it.

Below an answer of the pre-retrieval and agent modes, a folded block "Data the model received (N rows)" holds the dataset tables the model received: the returns of the data tools and the row blocks that pre-retrieval injected (`web/render.py:data_tables_html`, from `Message.context`). The column names and the line "Values per 100 g." are in the language of the interface; the model received the names of the data contract (`clave`, `metrica`, …). The user compares the figures of the prose with those rows. The answer text does not change: the tables are not in the history, the verification or the save-to-wiki draft. The advisory table of `estimar_alternativas` stays open in the answer, and the streaming mode shows no block.

## Page verification

The pages of the wiki are verified against their sources with the same core and
verifier (`domain/verify/page.py`, `services/verification.py`). The text of a
page never changes.

| Where | What |
|---|---|
| Ingest | The checkbox "Verify the generated pages" in the upload form and in "Scan sources/ for changes". Each page the operation wrote is verified at the end; the console prints "✔ concepts/x: 20 sentences, 1 without support". |
| Maintain | The same checkbox in "Regenerate summary pages" and in the lint and repair; and the task "Verify all pages": a streamed operation under the wiki's lock, with an in-page confirmation that states the number of pages that have sources. |
| Reading screen | The action "Verify" next to "Edit" (`routes/pages.py:verify`, which runs under the lock and redirects back). |
| Review dialog of a saved conversation | "Verify the draft" (`/chat/verify-draft`): the sentences of the draft that no passage the model read supports. Nothing is written. |

All the entry points are disabled, with a tooltip that says how to install it,
when the local verifier is not installed.

When a page opens, the server reads its last verification and compares the hash
of the page body and the hashes of the context sources with the stored ones:

| State | What the page shows |
|---|---|
| No verification | "Not verified". |
| Hashes differ | "Verification outdated: the page or one of its sources changed since the last verification", no highlights. |
| Hashes match | A line "N of M sentences without support". Each sentence below `[verify] threshold` is wrapped in `<mark class="unsupported">` with the tooltip "No source of this page supports this sentence"; each sentence at or above it, in `<span class="supported">` with "Supported by <source>". |
| No sources | "No sources to verify". |

The marks are placed by the stored offsets on the page body
(`render.py:render_page_verified`). A sentence is marked per line, outside the
markup that opens a block, and a table row cell by cell, so links, lists and
tables keep working. The threshold is read when the page is shown, so changing
it reclassifies the stored sentences without verifying again.

## Reading panels

Two separators in the reading page change the width of the index and of the chat
(`static/js/panels.js`): drag, arrow keys (16 px, Shift 64 px) or double click to
restore the default. Minimums: index 160 px, chat 280 px, page 360 px. The widths
are kept in `localStorage` (`llmwiki.indexW`, `llmwiki.chatW`) and applied by an
inline script of the head. Under 1100 px there are no separators.

## State

The state lives in memory and is lost on restart: open wikis, conversations,
running operations. The wikis on disk are not affected.

- A conversation belongs to one wiki. The browser keeps its id per wiki in
  `sessionStorage`, so the conversation survives navigation, the editor and a
  reload in the same tab (`static/js/reader.js`, `routes/chat.py:chat_thread`).
  A new tab starts a new conversation.
- A chat turn runs in a task of the server (`state.py:start_turn`, `RunningTurn`), so it
  ends although the browser closes the stream. A thread loaded before the end holds the
  bubble that opens the stream again, and the stream sends the events of the turn from the
  first one. "Clear" stops the turns of the conversation.
- One operation runs at a time per wiki (`state.py:start_operation`,
  `OpenWiki.busy`). A second ingestion, scan, regeneration, lint, deletion of
  stale pages, deletion of a source or save of a conversation gets the message
  "Another operation is running on this wiki." ("Hay otra operación en curso
  sobre esta wiki." in Spanish)

## Source formats

The accepted formats come from `base/domain/ingestion/formats.py`
(`SUPPORTED_EXTENSIONS`): `.pdf`; the office formats `.docx`, `.doc`, `.odt`,
`.rtf` (LibreOffice converts each to PDF); `.md`, `.txt` (read directly, no
Java and no LibreOffice); and the image files `.png`, `.jpg`, `.jpeg`, `.webp`,
`.gif`. The upload filter and the ingestion screen import the list through
`supported_extensions`. A wiki with `[images] ignore = true`, the default, takes
no image file: the ingestion screen does not name the image formats, and the
upload refuses an image file before it reaches `sources/`
(`web/routes/ingest.py`). `/w/{wiki}/view/<file>` shows a PDF or an office file as a PDF, a `.txt`
as `text/plain; charset=utf-8`, and a `.md` rendered inside the application
layout, read-only.

## Interface language

The interface is in English and in Spanish, and a person chooses. Two languages
exist and must not be confused:

- **The interface language** is the language of the labels, tooltips,
  confirmations, notices and console lines that `web/` writes. It is chosen by
  the `ui_lang` cookie (`en` or `es`), set by the "EN | ES" switch at the right of
  the header on every screen; without the cookie, by the browser's
  `Accept-Language`; without that, English. `<html lang>` follows it.
- **The wiki language** is `[wiki].language` in the wiki's `wiki_config.toml`. It
  governs what the model writes and what ends up inside the wiki: page bodies,
  the saved conversation (`services.chat.conversation_markdown`) and `log.md`.
  The interface language never reaches the wiki. A Spanish wiki with the English
  interface is a valid combination, and so is the reverse.

The message ids are the English texts. In a template they are written
`{{ _("…") }}` or `{% trans %}…{% endtrans %}` (`{% trans count=n %}…{% pluralize %}…{% endtrans %}`
for a plural); in `web/` Python, `_("…")`, `ngettext(…)` and, for a constant
defined at import time that is translated where it is used, `N_("…")`. A text with
a variable uses a named placeholder: `_("Deleted the page “%(title)s”.", title=title)`.
The scripts hold no human text: what they write comes from `data-*` attributes the
template renders (`data-label-edit`, `data-label-preview`, `data-counts-label`).

The catalogs are GNU gettext files compiled in memory when `web/i18n.py` loads; no
`.mo` file is written or committed. Each request sets its language in a context
variable (`ui_language`, `web/i18n.py`), which a template, a route and a thread started
from a route (`state.start_operation` copies the context) all read.

To add a language (Italian is planned): add its code and its name to `LANGUAGES` in
`web/i18n.py`, run `uv run --group web python -m web.i18n_extract` (it creates
`locale/it/LC_MESSAGES/messages.po` with every id empty), and translate it.
`tests/web/test_i18n.py` fails while an id has no translation, while a catalog holds
an id the code no longer uses, and when a translation changes the placeholders of its id.

The progress lines of `base/` (ingestion, scan, lint and repair, verification,
rebuild of the index, revert) and the messages of `delete_source`, `PageConflict`,
`source_view` and `NothingExtracted` are written with
`M_()` (`base/domain/messages.py`): a `Message` is the English text, and it keeps
its message id and its values. `state.start_operation` translates each line with
`translate_message` before the console shows it, and `i18n_extract` extracts the
ids of `M_()` from `base/`.

A notice of a redirect travels in the URL as a key and its values
(`?notice=stale-deleted&n=2`, `web/notices.py`); the screen translates it when it
shows it, so a kept link shows it in the current language. An unknown key shows
nothing.

Left in English on every interface language: the values a line quotes (a file
name, a lint summary) and the errors of the model or of git that a notice quotes.

## Tests

```
uv run --group web pytest -q tests/web                        # routes, render, Playwright
uv run --group web pytest -q tests/web --ignore=tests/web/e2e # without a browser
```

No test calls a model, and none needs Java or LibreOffice. The agents are
simulated (`tests/web/conftest.py`, `FakeAgent`) and the ingestion services are
replaced. The Playwright tests (`tests/web/e2e/`) start the application on a free
port over a copy of `tests/fixtures/wikis/finanzas-argentinas`, and skip when Playwright
cannot start a browser (`uv run playwright install chromium`).

## CI

`.github/workflows/test.yml` has a job `web` that runs `uv sync --group dev --group web`,
`uv run playwright install --with-deps chromium` and `uv run --group web pytest -q tests/web`.

## Limits

- The HTML of a page or an answer is sanitized with an allow-list
  (`web/render.py:sanitize_html`, `nh3`): no script, event handler or `javascript:`
  link reaches the browser, only `http`, `https` and `mailto` links, and the
  only style property kept is a table's `text-align`. The server still has no
  authentication: keep it on `localhost`, for one user.
- The marks of a verified answer are not stored: reloading the page or opening
  the thread again shows the answer without them. The marks of a verified page
  are: they come from the stored verification.
- The first verification of a run loads the NLI model (several seconds on the
  CPU); the answer is already on the screen by then.
