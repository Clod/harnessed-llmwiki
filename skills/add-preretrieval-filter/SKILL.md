---
name: add-preretrieval-filter
description: "Add a filter to the input workflow of the Pre-retrieval mode of the chat: a check that refuses a question before the search runs and before any model is called. Use when someone asks, in plain language, that the chat refuse a kind of question, for example every question that carries a credit card number. Ends with a report of the changes in docs/workflow_changes/."
---

# Add a Pre-retrieval filter

A filter is a check that refuses a question before the search runs and before any model is
called. This skill adds one filter to the input workflow of the Pre-retrieval mode, the graph
`PRE_RETRIEVAL_NODES` in `base/domain/chat/workflow/input_checks.py`.

The guide [`docs/adding_a_check.md`](../../docs/adding_a_check.md) adds one filter step by step:
`Q_HAS_EMAIL`, which ends in the refusal `R_PERSONAL_DATA`. Read the guide before you start. It
holds the code of each step. This skill says how to apply the guide to a new request, and what
the report at the end contains.

## 1. Derive the inputs from the request

The request is in plain language, for example «Refuse every question that carries a credit
card number». Derive four inputs from the request. Ask the person only for an input the request
does not give, one question at a time.

1. **What the filter detects.** Write one example question that the filter must refuse, and one
   similar question that the filter must let through. For a credit card number, the second
   question carries an amount or a date, for example «¿Cuánto rinden $ 1.234.567 a 30 días?».
2. **The names of the two nodes.** The check is `Q_HAS_<THING>`, and the refusal is
   `R_<CAUSE>`, in capital letters, as in `Q_HAS_EMAIL` and `R_PERSONAL_DATA`.
3. **The position.** By default, after `Q_NORMALIZE` and before `Q_IN_BLACKLIST`, as in the
   guide. A different position needs a reason from the person.
4. **The refusal text, in English and in Spanish.** If the request gives no text, write one in
   the form of the guide: «I cannot answer this question: it contains …. Ask the question
   without ….». The report shows the text, so the person can change it.

## 2. Apply the five steps of the guide

Replace the names of the guide (`has_email`, `Q_HAS_EMAIL`, `R_PERSONAL_DATA`,
`PERSONAL_DATA`) with the names of step 1. Do not change any other node.

1. **Write the check** (guide, step 1). The detection is plain Python code: a regular
   expression, a check digit, a list. It calls no model. It must not fire on the second example
   question of step 1.
2. **Write the refusal** (guide, step 2): the cause in `RefusalCause`, its text in both
   languages in `_OPENING`, the cause in the condition of `render`, and both nodes in `CATALOG`.
3. **Connect the step in the graph** (guide, step 3): the condition, both names in
   `PRE_RETRIEVAL_NODES`, the two `register` calls, the new edges and the refusal sent to the
   end node.
4. **Let the tests say what else to change** (guide, step 4). Run both suites. Each failure
   names the node that is missing, and the table of step 4 of the guide maps it to a change.
   The branch count of `tests/web/test_audit.py` grows by 2, from its current value. Regenerate
   the two generated documents with their scripts, never by hand.
5. **Test the new path** (guide, step 5). Add two tests to
   `tests/unit/test_workflow_input_checks.py`. The first example question ends in the new
   refusal, with its full path. The second example question does not end in the new refusal.

## 3. Check that the change is complete

The change is complete when the four commands pass:

```bash
uv run pytest tests/unit tests/regression -q
uv run --group web pytest tests/web -q
uv run --group web pyright
uv run ruff check .
```

A failure is fixed in the code. A test is never removed or skipped to make a command pass.

## 4. Write the report

Save the report as `docs/workflow_changes/<filter>.md`, where `<filter>` names the filter in
lowercase words with hyphens, for example `credit-card-filter`. The report documents how this
deployment differs from the original workflow. It has these sections, in this order:

1. **Request.** The request, word for word, in a quotation block.
2. **What changes for the user.** The first example question and the refusal the user reads,
   in both languages. The second example question, and the node it reaches after the new check.
3. **Path of the question.** The path before and after the change, in the text form of the
   guide:

   ```text
   Q_NORMALIZE → Q_IN_BLACKLIST → …
   Q_NORMALIZE → Q_HAS_<THING> ─┬─ <label of the refusing branch> ──→ R_<CAUSE>
                                └─ <label of the other branch> ──→ Q_IN_BLACKLIST → …
   ```

4. **New nodes.** One row per node: its name, what it does, its function and its file. Then the
   new decision: its question and the label of each branch.
5. **Files touched.** One row per file of `git status`, with what changed in it. Count the lines
   with `git diff --stat` and give the total.
6. **Tests.** The tests added, by name. The last line of the output of each of the four
   commands of section 3, copied literally.
7. **What the filter does not cover.**
   - The agent mode: its input workflow (`agent_graph`, `AGENT_NODES`) does not run the new
     check.
   - A follow-up question rewritten with the words of an earlier question: the rewrite is
     checked again by `Q_RW_IN_BLACKLIST`, not by the new check.
   - Any other form of the data that the detection of step 2.1 does not recognize.
8. **How to check this report.** The diff of `docs/workflow_diagrams.md` shows the change of the
   graph. `scripts/workflow_diagrams.py` generates that file from the code, so that diff is not
   a text written by the agent.

Write only what you ran or read. A number in the report comes from a command of this session.

## 5. Finish

Do not commit. Tell the person where the report is, and give its section «What changes for the
user».
