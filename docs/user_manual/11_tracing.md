# 11. Tracing

A user asks «What is heme iron?» and gets an answer that cites
`wiki/concepts/heme-iron.md`. The user wants to know why the wiki chose that
page, which other pages the model received, and whether the code changed the
text of the model. The answer alone does not say. The application records the
path of each question through the system. Each step is a node with a name, such
as `Q_SEARCH_WIKI` for the search of the pages, and each node records what it
decided. Two places show that path: the audit page of a conversation, in the
browser, and the trace, a file for a closer look.

## The audit page of a conversation

Under the last answer, above the question field, three buttons open the audit
page of the conversation in a new tab, each at its own section:

- **Criterion**: the path of the question, node by node, with what each node
  decided, and the tokens of the turn.
- **Sources (N)**: the passages the wiki gave the model, N of them.
- **Model answer**: the text of the model, when the code replaced it. When the
  answer shown holds that text, the section says «The code did not change the
  answer of the model».

![The audit page of a conversation of the wiki nutrition: the summary of the
conversation with the question «What is heme iron?» and the answer shown, the
section Criterion of turn 1 with its path of nodes, and at the right the
diagram of the input workflow with each node of the path.](images/11_1-audit.png)

1. Ask a question in the tab **Read**.
2. Click **Criterion**, **Sources (N)** or **Model answer**.
3. In the new tab, read the summary of the conversation, then the section of
   each answer. **Show in the diagram** marks the path of the answer on the
   diagram at the right.

The audit page needs no setting: the application records the path of every
answer. The application keeps the conversations of the tab **Read** in memory.
The audit page of one of them lasts until the application stops.

## The audit of a recorded conversation

An employee complains about an answer that the chatbot of the company gave a
month ago. That conversation did not go through the tab **Read**: the record of
the [answers API](../api_server.md) saved it. Its audit page opens from the tab
**History**:

1. Open the tab **History**.
2. In the section **API conversations**, click the first question of the
   conversation ([chapter 9](09_history.md#api-conversations)).
3. Read the summary, then the section of each answer.

The page has the same sections as the one of a conversation of the chat, and adds
these data:

- **The user code and the start date**, at the top of the page. «no code» means
  that the chatbot sent none.
- **Record**, in each answer: the date, the model, the version of llmwiki and the
  point of the wiki at that moment. It also shows the cause of the refusal, the
  sources sent and the figures without support, when the answer has them.
- **Answer the chatbot received.** It is the text that the API sent.
- **Answer of the chat, before it was adapted for the chatbot.** It appears when
  the two texts differ. The API takes the names of the files of the wiki out of
  its text, for example.

Part of the page is from the day of the answer, and part is current:

- The roster of topics and the texts the model received are the ones of that day.
- A page that no longer exists in the wiki appears without a link.
- The diagrams are the ones of the installed version of llmwiki.

A warning replaces the sections of an answer whose data cannot be read, or whose
format this version does not know. The answer is not deleted.

Opening this page does not change the conversation of the tab **Read**. **Back to
History** returns to the list. The page lasts as long as the record keeps the
conversation ([chapter 10](10_settings.md)).

## The trace

The trace records more than the audit page. It adds the duration of each step,
the whole prompt the model received, the tools it was offered and the tokens of
each call. The trace is off by default.

1. Stop the application.
2. Start it again with the variable `WIKI_TRACE=1`, for example
   `WIKI_TRACE=1 bash open_web.sh` on macOS and Linux.
3. Ask the question.
4. Render the trace in a terminal, in the folder of the application:
   `uv run python scripts/render_trace.py <folder of the wiki>`.

The trace of each wiki is written to `.llmwiki/traces/spans.jsonl`, inside the
folder of the wiki, one line per step. Every question adds its lines to the
same file. The prompts and the answers of the model go to separate files in
`.llmwiki/traces/payloads/`.

`render_trace.py` prints one block per question, one line per node, indented
under its parent. `--conversation <id>` keeps one conversation, and `--show
prompts,responses` prints the prompts and the answers inside the block.

## Example

The question «What is heme iron?», in the pre-retrieval mode on a copy of the
wiki `nutrition`, wrote 45 lines to `spans.jsonl`. Part of the output of
`render_trace.py`:

```text
  Q_IN_BLACKLIST (0.0ms) llmwiki.answer=False
  Q_IN_ROSTER (0.1ms) llmwiki.answer=True llmwiki.roster_size=174 llmwiki.aliases=125 llmwiki.matched=['Heme Iron', 'Iron']
  Q_SEARCH_WIKI (20.1ms) llmwiki.fts_query="heme" OR "iron" llmwiki.pages=['/wiki/summaries/ods-iron.md', '/wiki/concepts/heme-iron.md', '/wiki/concepts/iron.md', '/wiki/concepts/iron-deficiency-anemia.md', '/wiki/concepts/hemochromatosis.md', '/wiki/concepts/dietary-guidelines-for-americans.md'] llmwiki.summaries=['/wiki/summaries/ods-iron.md'] llmwiki.named=['/wiki/concepts/heme-iron.md', '/wiki/concepts/iron.md'] llmwiki.topical=[]
  Q_PAGE_FOUND (0.0ms) llmwiki.answer=True llmwiki.wiki_fragments=6
  Q_AGENT_PAGES (1968.2ms) llmwiki.tier=curado llmwiki.context_chars=8085 llmwiki.prompt.bytes=8490 …
  C_FIGURES (0.0ms) llmwiki.figures_checked=0 llmwiki.figures_unsupported=0 llmwiki.figures_rounded=0 llmwiki.note_added=False
```

Read from top to bottom, the lines answer the questions of the user:

- **Why that page.** `Q_IN_ROSTER` found the names «Heme Iron» and «Iron» in
  the question. `Q_SEARCH_WIKI` searched the pages for «heme» or «iron», and
  found six pages.
- **What the model received.** `Q_AGENT_PAGES` handed the six pages to the
  model, 8,085 characters, and the call took about two seconds.
- **What the code checked.** `C_FIGURES` found no figure in the answer to
  check.

In the pre-retrieval mode, the path has two more nodes, of the citation numbers
([chapter 2](02_asking_questions.md#read-the-answer)):

- **`Q_READ_MARKS`** takes out of the answer the fragment numbers the model
  wrote, and assigns each number to its sentence.
- **`Q_CHECK_MARKS`** records how many sentences have a valid citation, a
  doubtful citation or none. A refusal does not reach this node.

The output of the example is older than these two nodes, and does not show them.

## The trace node of a tool

In the tab **Tools**, each tool shows a node name next to its own name, such as
`K_MEAL_TOTALS` next to `meal_totals` ([chapter 6](06_domain_packages.md)). A
call of that tool appears in the path and in the trace under that node name.
The node names of the chat are listed in
[`docs/query_nodes.md`](../query_nodes.md).

## What tracing does not do

- **Replay a question.** The trace is a record to read. It cannot run a
  question again with the same answers of the model.
- **Keep the audit page.** A conversation that neither the application nor the
  record holds any more has no audit page. The trace stays in its file.
- **Trace every operation.** The trace covers the questions and the
  ingestions. Lint and repair are not traced.
- **Stay small.** The trace holds the whole prompts and answers, and grows
  with every question until the file is deleted.
- **Enter the history.** The git of the wiki ignores the folder `.llmwiki/`, so
  going back to a point does not change the trace.
