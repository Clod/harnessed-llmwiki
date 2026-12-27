# Adding a check to a workflow

The checks shipped with the chat fit the example wikis. A deployment with stricter requirements
needs its own checks. This document adds one check to the input workflow of the Pre-retrieval
mode, step by step, with the code that was run and the output of the tests.

## The example: a question with an email address

A user asks «¿qué opina ana@example.com de los plazos fijos?». Today the question reaches the
search and the model, with the email address in it. A deployment that must keep personal data
away from a hosted model needs to refuse that question before the search runs.

The new check does that. It is a step named `Q_HAS_EMAIL`, right after the question is
normalised and before the blacklist. When the question carries an email address, the workflow
ends in a new refusal, `R_PERSONAL_DATA`, and no model is called:

```text
Q_QUESTION → Q_NORMALIZE → Q_HAS_EMAIL ─┬─ carries an email address ──→ R_PERSONAL_DATA
                                        └─ carries no email address ──→ Q_IN_BLACKLIST → …
```

The user reads: «No puedo responder esta pregunta: contiene una dirección de correo electrónico.
Escribí la pregunta sin datos personales.»

## How the input workflow is built

The input workflow is a graph of [pydantic-graph](https://ai.pydantic.dev/graph/). Each node is
a step, and each step is an async Python function that receives the state of the turn and returns
it. A decision is a node with branches: each branch has a condition and a label, and the first
branch whose condition is true chooses the next node. Three files hold the workflow:

- **`base/domain/chat/workflow/catalog.py`** holds the step functions and `CATALOG`, which maps
  each node name to its function.
- **`base/domain/chat/workflow/input_checks.py`** registers the steps in the graph and connects
  them with edges and decisions.
- **`base/domain/chat/refusal.py`** holds the text of each refusal, in English and in Spanish.

## Before you write it: what a mistake costs

A check can be wrong in two directions: it says yes when the answer is no, or no when the
answer is yes. Decide first what each mistake costs the user. That decides how strict the
check is: lenient to search, strict to refuse.

The fixed refusal sentence of the model is used in two decisions, with two tests:

| Decision | What a wrong yes costs | Test |
|---|---|---|
| Search the source documents (Q_RETRY_SOURCES) | One more call to the model. A second answer that is not a refusal replaces the first | The sentence anywhere in the answer (`refusal.names_refusal`) |
| Show a refusal (Q_MODEL_REFUSED) | A good answer is hidden | The sentence opens the answer; quotes and bold around it do not count (`preretrieval.is_model_refusal`) |

A cheap first decision must not undo the strict one. When the second round ends in a refusal
and the first answer did not open with the sentence, the first answer is shown
(Q_KEEP_FIRST).

In the example below, a refusal for a text that is not an email address costs the user the
answer. A missed address sends personal data to the model. Write the pattern for the
mistake that costs more in your deployment.

## Step 1. Write the check

In `catalog.py`, next to the blacklist step, add the test and the step. The step records its
answer in the trace with `tracing.mark`, as every step does. The audit page reads that record to
draw the path of the question.

```python
import re

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


def has_email(text: str) -> bool:
    """The text carries an email address."""
    return _EMAIL.search(text) is not None


async def email_check(ctx: InCtx) -> PreRetrievalTurn:
    """A question with an email address is refused before the model sees it."""
    turn = ctx.state
    tracing.mark("Q_HAS_EMAIL", R, answer=has_email(turn.question))
    return turn
```

## Step 2. Write the refusal

In `refusal.py`, add a cause to `RefusalCause` and its text in both languages to `_OPENING`:

```python
class RefusalCause(enum.Enum):
    ...
    PERSONAL_DATA = "personal_data"    # the question carries an email address

_OPENING = {
    "es": {
        ...
        RefusalCause.PERSONAL_DATA: (
            "No puedo responder esta pregunta: contiene una dirección de correo electrónico. "
            "Escribí la pregunta sin datos personales."
        ),
    },
    "en": {
        ...
        RefusalCause.PERSONAL_DATA: (
            "I cannot answer this question: it contains an email address. "
            "Ask the question without personal data."
        ),
    },
}
```

Every refusal except the blacklist's ends with suggested pages or a pointer to the index. A
question refused for its email address needs neither, so `render` treats the new cause as it
treats the blacklist:

```python
    if refusal.cause not in (RefusalCause.BLACKLIST, RefusalCause.PERSONAL_DATA):
```

In `catalog.py`, the refusal step builds the message, and both new steps enter `CATALOG`:

```python
async def refuse_personal_data(ctx: InCtx) -> Refused:
    return Refused(preretrieval.refuse("R_PERSONAL_DATA", ctx.state, Refusal(RefusalCause.PERSONAL_DATA)))

CATALOG = {
    ...
    "Q_IN_BLACKLIST": blacklist,
    "Q_HAS_EMAIL": email_check,
    ...
    "R_BLACKLIST": refuse_blacklist,
    "R_PERSONAL_DATA": refuse_personal_data,
    ...
}
```

## Step 3. Connect the step in the graph

In `input_checks.py`, four changes:

1. Import `has_email` from the catalog, and write the condition of the decision:

   ```python
   def _has_email(turn: PreRetrievalTurn) -> bool:
       return has_email(turn.question)
   ```

2. Add both node names to `PRE_RETRIEVAL_NODES`, the list of the nodes of the graph:

   ```python
   *HISTORY_NODES, "Q_QUESTION", "Q_NORMALIZE", "Q_HAS_EMAIL", "Q_IN_BLACKLIST", ...
   "Q_PROMPT", "R_BLACKLIST", "R_PERSONAL_DATA", "R_NOT_IN_ROSTER", ...
   ```

3. Register both steps:

   ```python
   email = register(g, "Q_HAS_EMAIL")
   refuse_personal_data = register(g, "R_PERSONAL_DATA")
   ```

4. Replace the edge from `Q_NORMALIZE` to the blacklist with the new step and its decision, and
   send the refusal to the end of the graph:

   ```python
   g.edge_from(normalize).to(email),
   g.edge_from(email).to(
       g.decision(node_id="after_Q_HAS_EMAIL", note=N_("Does the question carry an email address?"))
       .branch(g.match(PreRetrievalTurn, matches=_has_email)
               .label(N_("carries an email address")).to(refuse_personal_data))
       .branch(g.match(PreRetrievalTurn).label(N_("carries no email address")).to(blacklist))
   ),
   ...
   g.edge_from(*agent_calls.values(), refuse_blacklist, refuse_personal_data,
               refuse_not_in_roster, refuse_nothing_found).to(g.end_node),
   ```

The code of the graph is now complete. The question with the email address ends in
`R_PERSONAL_DATA`, and the rest of the workflow is unchanged.

## Step 4. Let the tests say what else to change

The graph, the documentation and the audit page must name the same nodes. Tests compare them, so
a node added to the code and missing elsewhere fails a test, with a message that names the node.
Running the suites after step 3 gives the list of what is missing.

The engine suite (`uv run pytest tests/unit tests/regression`) reports first:

```text
E       AssertionError: reading diagram (query_nodes.md):
E           in the document with a record, with no tracing call in base/ or web/: []
E           with a tracing call in base/ or web/, not in the document (or marked 'none:'): ['Q_HAS_EMAIL', 'R_PERSONAL_DATA']
```

The web suite (`uv run --group web pytest tests/web`) reports the audit page and the translations:

```text
E       AssertionError: nodes without a short text
E       assert not ['Q_HAS_EMAIL', 'R_PERSONAL_DATA']
FAILED tests/web/test_i18n.py::test_every_message_has_a_translation_in_every_supported_language[es]
```

Each failure maps to one of the changes below.

| Failing test | What it compares | Change |
| --- | --- | --- |
| `test_flow_nodes.py` | The tracing calls of the code with the node table of `docs/query_nodes.md` | One row per node in `docs/query_nodes.md` |
| `test_workflow_nodes_doc.py` | `docs/workflow_nodes.md` with the node lists of the graphs | `uv run python scripts/workflow_nodes.py` |
| `test_workflow_diagrams_doc.py` | `docs/workflow_diagrams.md` with the graphs | `uv run python scripts/workflow_diagrams.py` |
| `test_workflow_input_checks.py`, `test_model_calls_characterization.py` | The path of each example question, node by node | Add `Q_HAS_EMAIL` after `Q_NORMALIZE` in the expected paths |
| `test_audit.py` (short text) | The nodes of the graphs with the short texts of the audit page | One entry per node in `base/domain/chat/workflow/node_texts.py` |
| `test_audit.py` (branch count) | The number of labelled branches of the four graphs | 59 becomes 61: the new decision has two branches |
| `test_i18n.py` | The texts marked with `N_` with the Spanish catalog | `uv run --group web python -m web.i18n_extract`, then the Spanish text of the four new messages in `web/locale/es/LC_MESSAGES/messages.po` |

The rows of `docs/query_nodes.md` follow the format of the table:

```markdown
| Q_HAS_EMAIL | Checks whether the question carries an email address | `base/domain/chat/workflow/catalog.py`, `has_email`, `email_check` | `answer` | code |
| R_PERSONAL_DATA | Refusal: the question (Q_HAS_EMAIL) carries an email address | `base/domain/chat/refusal.py`, `render`; `base/domain/chat/preretrieval.py`, `refuse`; `base/domain/chat/workflow/catalog.py`, `refuse_personal_data` | `cause`, `final_answer`, `suggestions` | code |
```

The short texts of the audit page go in `node_texts.py`:

```python
    "Q_HAS_EMAIL": N_("Does the question carry an email address?"),
    "R_PERSONAL_DATA": N_("Refusal: email address in the question"),
```

## Step 5. Test the new path

In `tests/unit/test_workflow_input_checks.py`, a test runs the workflow on the example question
and checks the refusal and the path:

```python
def test_email_ends_in_personal_data_refusal(patched):
    out, path = _run(_turn("¿qué opina ana@example.com de los plazos fijos?"))
    assert isinstance(out, Refused)
    assert out.text.startswith("No puedo responder esta pregunta: contiene una dirección de correo")
    assert path == HISTORY + ["Q_QUESTION", "Q_NORMALIZE", "Q_HAS_EMAIL", "R_PERSONAL_DATA"]
```

With every change applied, both suites and the static checks pass:

```text
uv run pytest tests/unit tests/regression -q    2330 passed, 3 skipped
uv run --group web pytest -q tests/web           752 passed, 1 skipped
uv run --group web pyright                       0 errors
uv run ruff check .                              All checks passed!
```

## What the change touched

The whole change touched 12 files: 118 lines added and 15 removed.

- **The code:** `catalog.py`, `input_checks.py`, `refusal.py`, `node_texts.py`.
- **The documentation:** `docs/query_nodes.md`, and the two generated documents.
- **The translations:** `messages.pot` and the Spanish `messages.po`.
- **The tests:** three test files.

The audit page draws the new decision on the diagram of each turn, with its labels in the
language of the interface. The flowcharts of `docs/workflow_diagrams.md` show it too.

## What this example does not cover

- **The agent mode.** The input workflow of the agent mode (`agent_graph`, in the same file) runs
  only the history steps and the blacklist. To refuse an email address there too, register the
  same two steps in `agent_graph` and add them to `AGENT_NODES`. This document did not run that
  change.
- **A follow-up question.** In a conversation, a follow-up such as «¿y ella qué dice?» can be
  rewritten with the words of the earlier question, after `Q_HAS_EMAIL` has run. The blacklist
  checks the rewrite again, in `Q_RW_IN_BLACKLIST`. A strict deployment would add the same check
  after the rewrite.
- **Other personal data.** The regular expression finds email addresses only. Phone numbers or
  national identity numbers need their own expressions, or their own steps.
