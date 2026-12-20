# Skills: adapt the guardrails with a request

An organization that deploys a RAG system has rules of its own. One rule is that a credit card
number never reaches a hosted model. The guardrails shipped with this project do not know that
rule. Adding the rule by hand touches about a dozen files: the guide
[Adding a check to a workflow](../docs/adding_a_check.md) added one check and touched 12. A skill
lets a coding agent make that change from one request in plain language, such as «Refuse every
question that carries a credit card number».

## What a skill is

A skill is a Markdown file of instructions, `SKILL.md`, that a coding agent loads when a request
matches the description of the skill. The skills of this folder are written for Claude Code,
the coding agent of Anthropic. The agent writes the code, and the tests of the repository check
the code.

## Why a filter takes little work here

The guardrails run on a workflow engine, [pydantic-graph](https://ai.pydantic.dev/graph/). Each
check is a named node of a graph, written as a Python function. A new check is one more node and
one more decision, connected between two existing nodes. The rest of the graph does not change.

The tests compare the graph with the documentation, the audit page and the translations. A node
that is missing from one of them fails a test, and the failure names the node. The agent runs the
tests and fixes each failure until every test passes.

## Skills in this folder

| Skill | What it adds | Where |
| --- | --- | --- |
| [`add-preretrieval-filter`](add-preretrieval-filter/SKILL.md) | A filter: a check that refuses a question before the search runs and before any model is called | The input workflow of the Pre-retrieval mode |

The workflows of the chat are described in [Workflow diagrams](../docs/workflow_diagrams.md).

## Install and use

1. Copy the skill into the skills folder of the project:

   ```bash
   mkdir -p .claude/skills
   cp -r skills/add-preretrieval-filter .claude/skills/
   ```

2. Start Claude Code in the root of the repository, and write the rule as a request:

   ```text
   Refuse every question that carries a credit card number.
   ```

3. The agent derives the inputs of the filter from the request, and asks only for a missing
   one. It applies the steps of the guide, runs the tests, and writes a report.

## What a run produces

- **The code of the filter,** with its tests. The agent does not commit: you review the change
  and commit it.
- **A report,** `docs/workflow_changes/<filter>.md`. The report gives the request, the path of
  the question before and after the change, the new nodes, each file touched, and the output of
  the tests. It also says what the filter does not cover.

## Limits

- **One kind of change.** The skill adds a filter that refuses a question. It does not remove a
  node, and it does not add a check that marks a question and lets it through.
- **One workflow.** The filter runs in the Pre-retrieval mode only. The agent mode has its own
  input workflow, which does not run the new filter.
- **A rewritten follow-up question.** A follow-up such as «¿y ella qué dice?» is rewritten with
  the words of the earlier question after the filter has run. The filter does not check the
  rewrite.
