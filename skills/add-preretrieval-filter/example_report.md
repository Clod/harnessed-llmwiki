# Workflow change: a filter for credit card numbers

> **Example report.** A new Claude Code session, with no context other than this skill, received
> one request: «Refuse every question that carries a credit card number.» The session wrote the
> report below, in `docs/workflow_changes/credit-card-filter.md`. The change and the report are
> on the branch [`example/credit-card-filter`](https://github.com/Clod/harnessed-llmwiki/compare/master...example/credit-card-filter)
> (commit `7ced1e61`), which is never merged. Its CI run, started by hand, passed:
> [run 50643377443](https://github.com/Clod/harnessed-llmwiki/actions/runs/50643377443). The text
> below is the report as the session wrote it, with one change: the link to the guide points
> from this folder.

This report documents how this deployment differs from the original input workflow of the
Pre-retrieval mode. The change follows the guide [`docs/adding_a_check.md`](../../docs/adding_a_check.md).

## 1. Request

> Refuse every question that carries a credit card number.

## 2. What changes for the user

A user asks «Pagué con la tarjeta 4111 1111 1111 1111, ¿me cobran interés?». Before the change,
the question reached the search and the model, with the card number in it. After the change, the
workflow refuses the question, and no model is called. The user reads, in a Spanish wiki:

> No puedo responder esta pregunta: contiene un número de tarjeta de crédito. Escribí la pregunta
> sin el número de tarjeta.

In an English wiki, the user reads:

> I cannot answer this question: it contains a credit card number. Ask the question without the
> card number.

The refusal lists no suggested pages and no pointer to the index, as the blacklist refusal.

A user asks «¿Cuánto rinden $ 1.234.567 a 30 días?». The new check finds no card number, and the
question goes on to `Q_IN_BLACKLIST`, as before the change.

## 3. Path of the question

Before the change:

```text
Q_NORMALIZE → Q_IN_BLACKLIST → …
```

After the change:

```text
Q_NORMALIZE → Q_HAS_CARD_NUMBER ─┬─ carries a credit card number ───→ R_CARD_NUMBER
                                 └─ carries no credit card number ──→ Q_IN_BLACKLIST → …
```

## 4. New nodes

| Node | What it does | Function | File |
| --- | --- | --- | --- |
| `Q_HAS_CARD_NUMBER` | Checks whether the question carries 13 to 19 digits, with spaces or hyphens between groups, that pass the Luhn check digit | `has_card_number`, `card_number_check` | `base/domain/chat/workflow/catalog.py` |
| `R_CARD_NUMBER` | Ends the turn with the refusal of section 2 | `refuse_card_number`; `render` | `base/domain/chat/workflow/catalog.py`; `base/domain/chat/refusal.py` |

The new decision, `after_Q_HAS_CARD_NUMBER`, asks «Does the question carry a credit card
number?». It has two branches:

- **carries a credit card number** goes to `R_CARD_NUMBER`.
- **carries no credit card number** goes to `Q_IN_BLACKLIST`.

The detection is a regular expression followed by the Luhn check digit (ISO/IEC 7812). The Luhn
check digit is the last digit of every card number, computed from the other digits. A digit, or a
decimal mark followed by a digit, on either side of the sequence makes the sequence part of a
longer number, and the check does not fire. The check calls no model.

## 5. Files touched

| File | What changed |
| --- | --- |
| `base/domain/chat/workflow/catalog.py` | The detection, the two step functions, and the two entries of `CATALOG` |
| `base/domain/chat/refusal.py` | The cause `CARD_NUMBER`, its text in both languages, and the cause in the condition of `render` |
| `base/domain/chat/workflow/input_checks.py` | The condition `_has_card_number`, the two nodes in `PRE_RETRIEVAL_NODES`, their registration, the decision and the edge to the end node |
| `base/domain/chat/workflow/node_texts.py` | The short text of each new node, for the audit page |
| `docs/query_nodes.md` | One row per new node |
| `docs/workflow_nodes.md` | Regenerated with `scripts/workflow_nodes.py` |
| `docs/workflow_diagrams.md` | Regenerated with `scripts/workflow_diagrams.py` |
| `web/locale/messages.pot` | Regenerated with `web.i18n_extract`: the four new messages |
| `web/locale/es/LC_MESSAGES/messages.po` | The Spanish text of the four new messages |
| `tests/unit/test_workflow_input_checks.py` | The two new tests, and `Q_HAS_CARD_NUMBER` in the expected paths |
| `tests/unit/test_model_calls_characterization.py` | `Q_HAS_CARD_NUMBER` in the expected paths |
| `tests/web/test_audit.py` | The branch count, from 57 to 59 |

`git diff --stat` counts 12 files: 138 lines added and 15 removed. This report is a 13th file,
outside that count.

## 6. Tests

Two tests were added to `tests/unit/test_workflow_input_checks.py`:

- **`test_card_number_ends_in_card_number_refusal`** runs the first question of section 2. The
  test checks the Spanish refusal and the full path, which ends in `R_CARD_NUMBER`.
- **`test_amount_does_not_end_in_card_number_refusal`** runs the second question of section 2.
  The test checks that `R_CARD_NUMBER` is not in the path, and that `Q_IN_BLACKLIST` follows
  `Q_HAS_CARD_NUMBER`.

The last line of the output of each command:

```text
uv run pytest tests/unit tests/regression -q    2337 passed, 1 skipped, 1 warning in 208.80s (0:03:28)
uv run --group web pytest tests/web -q           752 passed, 1 skipped, 3 warnings in 191.47s (0:03:11)
uv run --group web pyright                       0 errors, 1 warning, 0 informations
uv run ruff check .                              All checks passed!
```

The pyright warning is in `base/domain/finance_argentina/__init__.py`, a file this change does not
touch.

## 7. What the filter does not cover

- **The agent mode.** The input workflow of the agent mode (`agent_graph`, `AGENT_NODES`) does not
  run `Q_HAS_CARD_NUMBER`. A question with a card number reaches the model in the agent mode.
- **A follow-up question.** The rewrite of a follow-up question with the words of an earlier
  question is checked again by `Q_RW_IN_BLACKLIST`, not by `Q_HAS_CARD_NUMBER`.
- **Other forms of the number.** The detection does not recognize these forms:
  - a number with dots or slashes between groups, such as `4111.1111.1111.1111`;
  - a number with more than one space or hyphen between two digits;
  - a number written partly in words, or a masked number such as `**** 1111`;
  - a number with a wrong check digit, such as a mistyped card number.
- **False positives.** A sequence of 13 to 19 digits that is not a card number fires the check
  when its last digit passes the Luhn check digit. For a random sequence, one in ten passes. This
  rate is inferred from the Luhn check digit, not measured on real questions.

## 8. How to check this report

The diff of `docs/workflow_diagrams.md` shows the change of the graph: the node
`Q_HAS_CARD_NUMBER`, the decision with its two labels, and the edge from `R_CARD_NUMBER` to the
end node. `scripts/workflow_diagrams.py` generates that file from the code, so that diff is not a
text written by the agent.
