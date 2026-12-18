# Search evaluation: keywords, vectors and two ways to join them

*[Versión en castellano](evaluacion_busqueda.md)*

A user asks «¿Cómo castigaron a la reina al final de Blancanieves?». The keyword search puts the
first fragment that answers in position 9. The chat sends the model 4 fragments of the source
documents, so the model does not receive the answer. The vector search puts a fragment that
answers first.

This document measures how often a fragment that answers reaches the model, for each search of
the chat. It also compares the hybrid search of the chat with reciprocal rank fusion, the usual
way to join two lists of results.

## What it measures

A fragment is a piece of a source document or of a wiki page, as the index stores it. For each
question, a file marks which fragments hold the answer: the fragments that answer.

The chat has three searches (`base/domain/tools/retrieval.py`):

- **Keywords.** The full-text search of SQLite (FTS5), ordered by BM25.
- **Vector.** The fragments whose vectors are nearest to the vector of the question.
- **Hybrid.** One fragment of the vector list, one of the keyword list, and so on, without
  repeats. This document calls that method the alternation.

The measurement adds a fourth list: reciprocal rank fusion (RRF) of the keyword list and the
vector list. RRF adds 1 / (k + position) over the lists where each fragment appears, and orders
the fragments by that sum. The method and the value k = 60 come from Cormack, Clarke and
Büttcher (SIGIR 2009).

For each list, and for n = 2, 4, 6, 8, 10 and 15, the measurement counts the questions whose
first n fragments include one that answers. By default the pre-retrieval mode sends 4 fragments
of the source documents and 6 of the wiki pages (`[pre_retrieval] source_fragments` and
`wiki_fragments`).

## The data

The measurement runs on three example wikis of `examples/`:

| Wiki | Fragments | Questions on source documents | Questions on wiki pages |
| --- | ---: | ---: | ---: |
| `cuentos-de-hadas` | 44 | 9 | 10 |
| `nutricion` | 92 | 8 | 0 |
| `finanzas-argentinas` | 53 | 5 | 12 |

The questions and their fragments that answer are in
[`scripts/evaluate_search_questions.toml`](../scripts/evaluate_search_questions.toml).

- **Questions on source documents (22).** Claude, the model that assists the author, wrote them
  for this measurement. Each one uses words that the document does not use. The questions of
  `nutricion` are in Spanish, and its documents are in English. A fragment answers when the file
  name of its document and its text match two regular expressions.
- **Questions on wiki pages (22).** They are the first questions of the conversations that the
  author uses to test the chat. A fragment answers when it belongs to one of the pages that the
  conversation expects. Four conversations are left out. Two refer to the page open on the
  screen («¿Esto le gana a la inflación?»). The chat gives the model that page without a search.
  The other two expect a data table, which has no fragments.

## The method

`scripts/evaluate_search.py` runs the code of the application:

1. It copies the three wikis to a temporary folder (`services.wiki.copy_example`). It never
   writes `examples/`.
2. It computes the vector of every fragment with the embedding model of the application,
   `intfloat/multilingual-e5-small` (`services.vectors.compute`).
3. It runs the keyword search as the pre-retrieval mode does: `search_chunks`, with the words of
   the question joined by OR, without stop words (`any_word_query`).
4. It runs `retrieval.combine` in the vector mode and in the hybrid mode. Each search returns 20
   fragments.
5. It joins the keyword list and the vector list by RRF. Two fragments with the same sum keep
   the order in which they first appear: the keyword list is read first.
6. For each list, it records the position of the first fragment that answers.

The first n fragments of the alternation do not depend on the number of fragments that each
search returns, from n up. The hybrid column is therefore what the chat sends. RRF depends on
that number. With 20 fragments per list, a fragment in position 15 of both lists adds 2/75 =
0.027. A fragment in position 1 of one list only adds 1/61 = 0.016.

To run it, with the vector search installed:

```bash
uv run --group vector python scripts/evaluate_search.py              # the two tables
uv run --group vector python scripts/evaluate_search.py --positions  # and the position per question
```

It asks no chat model. It took 31 seconds on the author's Mac.

## Results

The output of the script, on 2026-12-18:

```
Source documents: 22 questions.

| Fragments | Keywords | Vector | Hybrid: alternation | Hybrid: RRF, k = 60 |
| ---: | ---: | ---: | ---: | ---: |
| 2 | 9 | 18 | 18 | 15 |
| 4 | 9 | 22 | 19 | 17 |
| 6 | 14 | 22 | 20 | 18 |
| 8 | 14 | 22 | 22 | 21 |
| 10 | 15 | 22 | 22 | 21 |
| 15 | 17 | 22 | 22 | 22 |

Wiki pages: 22 questions.

| Fragments | Keywords | Vector | Hybrid: alternation | Hybrid: RRF, k = 60 |
| ---: | ---: | ---: | ---: | ---: |
| 2 | 10 | 19 | 19 | 16 |
| 4 | 16 | 22 | 21 | 21 |
| 6 | 19 | 22 | 22 | 22 |
| 8 | 22 | 22 | 22 | 22 |
| 10 | 22 | 22 | 22 | 22 |
| 15 | 22 | 22 | 22 | 22 |
```

- **Keywords against vectors.** With the 4 fragments of the source documents that the chat
  sends, the keyword search brings a fragment that answers in 9 of 22 questions. The vector
  search brings one in 22 of 22. The questions favour the vector search (see «Limits»).
- **Alternation against RRF.** With the 4 fragments of the source documents, the alternation
  brings a fragment that answers in 19 of 22 questions, and RRF in 17. With the 6 fragments of
  the wiki pages, both bring one in 22 of 22. With 2 fragments, the alternation brings one in 18
  and 19 questions, and RRF in 15 and 16.
- **Where RRF loses.** For «¿Qué pasa si no consumo suficiente magnesio?», the fragment that
  answers is first in the vector list. The keyword list does not have it among its 20. RRF puts
  it in position 7. Five fragments that appear in both lists, some in positions 11 to 16, have a
  higher sum. The first fragment of the keyword list has the same sum, 1/61, and comes before
  it. The alternation keeps the first fragment of each list among the first two positions.

## The earlier version of this measurement

The choice of the alternation, in December 2026, used an earlier version of this measurement. It
had 24 questions on wiki pages: the 22 of this file and the two about the open page. With those
24 questions, the script gives the numbers of that version. With 6 fragments of the wiki pages:
keywords 20, vector 22, alternation 23 and RRF 22. The questions on source documents give the
same numbers in both versions.

## Limits

- **The questions on source documents favour the vector search.** They use words that the
  document does not use, or another language. The keyword column is low because of that choice.
- **The wikis are small.** They have between 44 and 92 fragments. The measurement says nothing
  about a wiki with thousands of fragments.
- **One set of questions.** The script gives the same numbers on each run. The variation that
  another set of questions would give is not estimated. 44 questions do not show that one method
  is better in general.
- **RRF depends on two settings.** They are the number of fragments of each list, 20 here, and
  the order of two fragments with the same sum. With the vector list read first, RRF brings a
  fragment that answers in 19 of 22 questions on source documents with 6 fragments, not 18. No
  other count of the two tables changes.
- **It measures the fragments, not the answer.** A fragment that answers can reach the model,
  and the answer can still be wrong.
- **It runs only the search.** The pre-retrieval mode first checks the vocabulary of the wiki.
  It also sends the pages that the question names before the results of the search
  (`retrieve_wiki`). In the two modes where the model searches with tools, the model writes the
  text of each search. It also chooses the number of fragments, 10 when it does not say.
- **The pages come from one model.** Haiku 5.5 wrote the pages of `cuentos-de-hadas` and
  `finanzas-argentinas` when the example wikis were regenerated on 2026-11-17. The measurement
  does not cover pages written by another model.

## Reference

Cormack, G. V., Clarke, C. L. A., and Büttcher, S. (2009). Reciprocal rank fusion outperforms
Condorcet and individual rank learning methods. *Proceedings of the 32nd International ACM SIGIR
Conference on Research and Development in Information Retrieval*, 758–759.
https://doi.org/10.1145/1571941.1572114
