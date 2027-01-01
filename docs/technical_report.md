# Technical report: harnessed-llmwiki

This report describes the problem the project addresses, the system, the measurement of its
search and its limits. Each claim names the file of the code, the published measurement or the
reference that supports it.

1. [Abstract](#1-abstract)
2. [Problem](#2-problem)
3. [Related work](#3-related-work)
4. [System](#4-system)
5. [Evaluation of the search](#5-evaluation-of-the-search)
6. [What the report does not measure](#6-what-the-report-does-not-measure)
7. [Limits and future work](#7-limits-and-future-work)
8. [References](#8-references)

## 1. Abstract

A chat over a set of documents can fail in ways that the user does not see. The answer can come
from the training of the model and not from the documents. The search can leave out the fragment
that holds the answer. The answer can cite a page that does not support it.

harnessed-llmwiki is a proof of concept of the LLM-Wiki pattern (Karpathy, 2026). A model
compiles the documents once into a wiki: a set of linked pages, each page with its sources. A
chat then answers from the wiki pages and from the documents. The checks around the model run as
the steps of workflows, before and after the calls to the model. Each step is a
Python function, so a project that adopts the code rewrites a step, removes it or adds its own.

The report measures the search. On 44 questions over three example wikis, it counts how often a
fragment that answers reaches the model. It compares the search by keywords, the search by
vectors and two ways to join them. The report does not measure the answers: the answers depend
on the model, and section 6 gives the reason.

## 2. Problem

A user asks a question about a set of documents: a nutrition guide, a set of fairy tales, the
terms of a bank deposit. Retrieval-augmented generation, or RAG (Lewis et al., 2020), searches
the documents for fragments and gives them to the model with the question. A fragment is a piece
of a document, as the search index stores it. The model writes the answer from the fragments.
The answer can fail in three ways, and none of the three shows on the screen.

**The answer comes from outside the documents.** In the wiki of fairy tales, the user asks «What
is the capital of France?». No document of that wiki names the capital of France. A model that
receives the question answers «Paris» from its training (inferred, not measured). The user
cannot tell an answer from the documents from an answer from the training of the model.

**The search leaves out the fragment that answers.** The user asks «¿Cómo castigaron a la reina
al final de Blancanieves?». The search by keywords puts the first fragment that answers in
position 9. The chat sends the model 4 fragments of the documents, so the model does not receive
the answer ([search evaluation](search_evaluation.md)). The model then says that it does not
know, or it answers from its training, which is the first failure again (inferred, not
measured).

**The answer cites a page that does not support it.** The case comes from an earlier version of
this project. The user asked «¿Qué es un plazo fijo UVA?». The answer ended in `Referencia:
index.md, plazo-fijo-uva.md`. The answer came from `plazo-fijo-uva.md`: the index only served to
find that page. The code counted every page that the model read as a source. Since November
2026, the citations leave out the index and the overview of the wiki (`_NAVIGATION_PAGES`,
`base/domain/chat/postprocess.py`).

The project does not remove these failures. It runs each check as a named step that a reader can
find in the code, test and change. Section 4 describes the steps, and section 5 measures the
second failure.

## 3. Related work

**Retrieval-augmented generation.** Lewis et al. (2020) join a language model with a search over
an index of documents. The search returns passages, and the model writes the answer from the
question and the passages.

**The survey of Gao et al. (2023).** The survey names the simplest form of that process
«Retrieve-Read», in the Naive RAG paradigm (§II-A). The survey calls the piece of a document
that the search returns a chunk (§III-B1). This report calls it a fragment. In adaptive
retrieval, the model decides when to search and what to search for (§V-C).

**The LLM-Wiki pattern.** Karpathy (2026) proposes that a model read the documents and write a
wiki of linked Markdown pages. A question then reads pages that the model wrote before the
question, and not only fragments of the original documents. In Karpathy's flow, the model
discusses each document with the user and writes the pages under the user's direction. This
project ingests each document in one pass, without that conversation
([reference](reference.md#limitations--non-goals)).

**The search.** The search by keywords of this project is the full-text search of SQLite (FTS5).
SQLite orders its results by BM25 (Robertson and Zaragoza, 2009). The search by vectors compares
the vector of the question with the vector of each fragment. A multilingual E5 model computes
the vectors (Wang et al., 2024). Reciprocal rank fusion joins two lists of results by the
position of each result in each list (Cormack et al., 2009). Section 5 compares it with the join
that this project uses.

**The check of each sentence.** A natural language inference (NLI) model gives the probability
that a passage entails a sentence. The verifier of this project uses an NLI model built on
mDeBERTa (Laurer, 2022), the multilingual model of DeBERTaV3 (He et al., 2023). The verifier
compares each sentence of a page or of an answer with the passages of its sources
(`base/domain/verify/core.py`).

**Terms.** Some names of this project differ from the names that Gao et al. (2023) give to the
same thing.

| Term of this project | Term of the literature | Difference |
| --- | --- | --- |
| **Pre-retrieval** (a mode of the chat) | Retrieve-Read (§II-A) | In the literature, *pre-retrieval* is the stage before the search, which optimises the index and the question (§II-B). In this project, it names a mode: the code searches before it calls the model. |
| **Agent with evidence check** (a mode of the chat) | Adaptive retrieval (§V-C) | The model searches with tools. The code adds a warning to the answer when no tool returned evidence. |
| **Fragment** | Chunk (§III-B1) | Same thing. |
| **Page** | A page of the LLM Wiki (Karpathy, 2026) | A document that the model wrote from the original documents at ingestion. |

## 4. System

### 4.1 The wiki

Ingestion turns each document into pages, in steps that the code names and traces ([ingestion
nodes](ingestion_nodes.md)). One model call returns the concepts of the document, with their
aliases, topics and description (I_CONCEPTS). One model call per concept writes the concept page
(I_CONCEPT_PAGES). The code builds the summary page of the document without a model call
(I_SUMMARY_PAGE). After the last document, the code checks the pages, repairs the defects that
it can repair and adds the links between related pages (I_FINAL_REVIEW, I_CROSSLINKS).

Each page lists its sources in its front matter. For example, the page `calcium.md` of the
`nutrition` wiki cites three documents: `dga-fiber-calcium-vitamin-d.md`, `ods-calcium.md` and
`ods-vitamin-d.md`. That wiki has 26 concept pages and 8 summary pages. The search index of
SQLite stores the fragments of the pages and of the original documents.

### 4.2 The chat turn as workflows

The chat runs five workflows, written with pydantic-graph ([workflow nodes](workflow_nodes.md)).
The pre-retrieval mode and the agent mode each have an input workflow and an output workflow. The
input workflow checks the question before the call that writes the answer. The output workflow
checks the answer. The pre-retrieval mode has a third workflow, the model workflow, which calls
the model. A third mode of the chat, *No verification*, runs no workflow and no check. Each step
is a node with an identifier, and the catalog of nodes is one Python file
(`base/domain/chat/workflow/catalog.py`).

| Workflow | Nodes, pre-retrieval mode | Nodes, agent mode |
| --- | ---: | ---: |
| Input | 39 | 9 |
| Model | 2 checks around the calls to the model | the agent, outside the workflows |
| Output | 17 | 7 |

The table counts the nodes of the catalog that each workflow declares, as [workflow
nodes](workflow_nodes.md) lists them. The calls to the model are not counted.

The diagrams of [`workflow_diagrams.md`](workflow_diagrams.md) are generated from the same
graphs. A test fails when a diagram and its graph differ
(`tests/unit/test_workflow_diagrams_doc.py`). With `WIKI_TRACE=1`, each node writes a trace
record with its identifier, so the trace of a turn is its path through the workflows.

### 4.3 The two modes

The two modes with workflows differ in who searches. In the pre-retrieval mode, the code searches
before it calls the model. In the agent mode, the model searches with tools: `search_wiki_fts`,
`read_wiki_page`, `search_source_chunks` and, for the data tables, `query_dataset`. A tool domain
that a wiki enables can add tools or replace `query_dataset`.

**Pre-retrieval.** The input workflow checks that the question names a topic of the wiki: the
title of a concept page, a topic of a page, an alias or a dataset. The demo of the fairy-tale
wiki asks «What is the capital of France?». The question names no topic of the wiki. With the
search by keywords, which is the default, the input workflow ends in the refusal R_NOT_IN_ROSTER
and calls no model. With the vector search or the hybrid search, the code searches anyway, and
the model decides whether the fragments answer.

When the question names a topic, the code searches the wiki pages. The model workflow gives the
model 6 fragments of the pages by default. When the answer holds the fixed refusal sentence, the
code searches the original documents. With fragments, it calls the model a second time, with 4 of
them by default. When the first search finds no wiki page, the code searches the original
documents before the first call.

**Agent with evidence check.** The input workflow checks only the history and the blacklist of
the wiki. The model then calls the tools as it decides. When no tool returned evidence, the
output workflow adds a warning to the answer (T_NO_EVIDENCE_WARNING).

The pre-retrieval mode refuses more questions than the agent mode. With the search by keywords,
a question that names no topic of the wiki can be refused even when a search would find a
fragment. A question about the whole wiki, or asked with a page open, needs no topic. The
[reference](reference.md#who-goes-looking-the-mode-selector) describes that trade.

### 4.4 Adapting the checks

The checks of this project fit the example wikis. A project with other requirements rewrites a
step, removes it or adds its own. [Adding a check to a workflow](adding_a_check.md) adds one
step to the input workflow: a question that carries an email address ends in a new refusal
before the search runs. The example touches 12 files, and the tests of the workflows say which
files: the generated documents, the short texts of the audit and the translations.

## 5. Evaluation of the search

The measurement answers one question: how often does a fragment that answers reach the model?
The full method, the data and the position of each question are in the [search
evaluation](search_evaluation.md). This section summarises it.

**Data.** The measurement uses 44 questions over three example wikis: `cuentos-de-hadas` (44
fragments), `nutricion` (92) and `finanzas-argentinas` (53). For 22 questions, the answer is in
a source document. Claude, the model that assists the author, wrote those 22 questions with
words that the document does not use.

For the other 22 questions, the answer is in a wiki page. Those 22 questions are the first
questions of the conversations that the author uses to test the chat. A file marks the fragments
that answer each question (`scripts/evaluate_search_questions.toml`).

**Method.** `scripts/evaluate_search.py` runs the search code of the application on a copy of
the wikis, and calls no chat model. For each question, it records the position of the first
fragment that answers in four lists:

- **Keywords:** the full-text search of SQLite, ordered by BM25.
- **Vector:** the fragments nearest to the question, with `intfloat/multilingual-e5-small`.
- **Hybrid, alternation:** one fragment of the vector list, one of the keyword list, and so on,
  without repeats. The chat uses this join (`base/domain/tools/retrieval.py`).
- **Hybrid, RRF:** reciprocal rank fusion of the two lists, with k = 60.

**Results.** The table counts the questions with a fragment that answers among the fragments
that the pre-retrieval mode sends by default: 4 of the source documents and 6 of the wiki pages.
The script gave the same counts on 2026-12-18 and on 2026-12-19.

| Questions | Fragments sent | Keywords | Vector | Hybrid: alternation | Hybrid: RRF |
| --- | ---: | ---: | ---: | ---: | ---: |
| 22 on source documents | 4 | 9 | 22 | 19 | 17 |
| 22 on wiki pages | 6 | 19 | 22 | 22 | 22 |

- **Keywords against vectors.** On the source documents, a fragment that answers reaches the
  model in 9 of 22 questions with keywords, and in 22 with vectors. The questions use other words
  than the documents, so this result favours the vector search by construction.
- **Alternation against RRF.** On the source documents, the alternation brings a fragment that
  answers in 19 of 22 questions, and RRF in 17. On the wiki pages, both bring one in 22 of 22.
- **Where RRF loses.** For «¿Qué pasa si no consumo suficiente magnesio?», the fragment that
  answers is first in the vector list and absent from the 20 fragments of the keyword list. RRF
  puts that fragment in position 7. Five fragments that appear in both lists, some in positions
  11 to 16, have a higher sum. The alternation keeps the first fragment of each list among the
  first two positions.

**Limits of the measurement.** The wikis have between 44 and 92 fragments, so the measurement
says nothing about a wiki with thousands of fragments. 44 questions do not show that one join is
better in general. The measurement counts fragments, not answers: a fragment that answers can
reach the model, and the answer can still be wrong. Haiku 5.5 wrote the pages of two of the
three wikis, and pages written by another model are not measured.

## 6. What the report does not measure

The report measures the search and does not measure two other things: the answers and the
accuracy of the checks. This section gives the reason for each one.

**The answers.** The project does not fix the model. The file `.env` names it in `LLM_MODEL`,
and any endpoint compatible with the OpenAI API works: `.env.example` shows Ollama, OpenRouter
and LM Studio. The same question, with the same fragments, gets a different answer from a small
local model and from a large hosted model (inferred, not measured). A score of the answers would
therefore measure the model chosen for the test, and not the code of this project.

**The accuracy of the checks.** The checks that ship with the project fit the example wikis. Two
of the checks have thresholds that nobody measured:

- **`[pre_retrieval] min_coverage`**, default 0.2 (`base/domain/chat/config.py`). When the
  pre-retrieval mode answers from the original documents, the code counts the fraction of the
  content words of the answer that the fragments contain. An answer below the threshold becomes a
  refusal. The sentence verifier, when installed and enabled, replaces this check.
- **`[verify] threshold`**, default 0.5 (`DEFAULT_VERIFY_THRESHOLD`,
  `base/domain/chat/config.py`). The interface marks a sentence as unsupported when the NLI
  probability is below the threshold. No one has compared the marks of the verifier with the
  marks of a person on the same sentences.

The right value of each threshold depends on the documents and on the questions of each wiki. A
project that adopts the code sets the thresholds, and changes the checks, for its own case
(section 4.4). A measurement on the example wikis would not carry over to that case.

**What the report shows instead.** The report shows the architecture that makes each check a
named step. A reader finds the step in the code, traces it in a turn, tests it and replaces it.
Section 4 describes that architecture, and the tests of the workflows guard it.

## 7. Limits and future work

The limits below concern the system. Section 5 gives the limits of the measurement. The
[roadmap](../ROADMAP.md) keeps each limit with its state.

**Limits.**

- **Ingestion runs in one pass.** The model writes the pages of a document without a review by a
  person before the pages are written. The person corrects the wiki afterwards: edits a page, or
  saves a conversation as a new page after a review.
- **A page does not record which sentence came from which source.** Deleting `La Cenicienta.pdf`
  from the fairy-tale demo deletes the three pages that cite only that document. The page
  `moraleja.md` also cites `Caperucita Roja.pdf`, so the page stays, and the page keeps its
  sentences about *La Cenicienta*. Only a rebuild of the wiki from the remaining documents
  removes those sentences.
- **A change of a page does not mark the pages that link to it.** The lint check of stale pages
  compares a page with the documents it cites, never with another page (`staleness_check`,
  `base/domain/lint/checks.py`).
- **The vector search compares the question with every vector.** The comparison takes 18 ms with
  20,000 fragments and 105 ms with 100,000, measured on one Mac. No model reorders the results.
- **One machine and no user accounts.** A workspace is a folder on one machine. The web interface
  has no sign-in. The [answers API](api_server.md) serves the users of a chatbot with one key,
  without permissions per page. The chat never searches the web.

**Future work.** The roadmap and the
[reference](reference.md#how-it-differs-from-classic-rag) record three directions, none of them
built:

- **A citation per sentence in the agent mode.** In the pre-retrieval mode, the model writes the
  number of the fragment of each sentence (`base/domain/chat/citations.py`). In the agent mode,
  the sentence verifier, when installed and enabled, compares each sentence with the passages
  after the answer is written.
- **Marks of stale pages along the links between pages.** The table of links between pages
  already exists in the database (`document_references`).
- **A search for a larger wiki.** The search would need three parts that this project does not
  have. The parts are an embedding model chosen on the questions of that wiki, an index that does
  not compare every vector, and a model that reorders the results.

## 8. References

- Cormack, G. V., Clarke, C. L. A., & Büttcher, S. (2009). Reciprocal rank fusion outperforms Condorcet and individual rank learning methods. In *Proceedings of the 32nd International ACM SIGIR Conference on Research and Development in Information Retrieval* (pp. 758–759). ACM. https://doi.org/10.1145/1571941.1572114
- Gao, Y., Xiong, Y., Gao, X., Jia, K., Pan, J., Bi, Y., Dai, Y., Sun, J., Wang, M., & Wang, H. (2023). Retrieval-augmented generation for large language models: A survey. arXiv:2312.10997. https://arxiv.org/abs/2312.10997
- He, P., Gao, J., & Chen, W. (2023). DeBERTaV3: Improving DeBERTa using ELECTRA-style pre-training with gradient-disentangled embedding sharing. In *The Eleventh International Conference on Learning Representations (ICLR 2023)*. https://openreview.net/forum?id=sE7-XhLxHA
- Karpathy, A. (2026, April 2). LLM Knowledge Bases [Post on X]. https://x.com/karpathy/status/2039805659525644595
- Laurer, M. (2022). mDeBERTa-v3-base-xnli-multilingual-nli-2mil7 [Model card]. Hugging Face. https://huggingface.co/MoritzLaurer/mDeBERTa-v3-base-xnli-multilingual-nli-2mil7
- Lewis, P., Perez, E., Piktus, A., Petroni, F., Karpukhin, V., Goyal, N., Küttler, H., Lewis, M., Yih, W., Rocktäschel, T., Riedel, S., & Kiela, D. (2020). Retrieval-augmented generation for knowledge-intensive NLP tasks. In *Advances in Neural Information Processing Systems 33 (NeurIPS 2020)* (pp. 9459–9474). https://proceedings.neurips.cc/paper/2020/hash/6b493230205f780e1bc26945df7481e5-Abstract.html
- Robertson, S., & Zaragoza, H. (2009). The probabilistic relevance framework: BM25 and beyond. *Foundations and Trends in Information Retrieval*, 3(4), 333–389. https://doi.org/10.1561/1500000019
- Wang, L., Yang, N., Huang, X., Yang, L., Majumder, R., & Wei, F. (2024). Multilingual E5 text embeddings: A technical report. arXiv:2402.05672. https://arxiv.org/abs/2402.05672
