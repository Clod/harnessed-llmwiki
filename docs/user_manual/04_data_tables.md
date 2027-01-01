# 4. Data tables

A user asks «How much protein do lentils have per 100 g?». A page of the wiki
can say «lentils are rich in protein». A page is prose that a model wrote, and a
model can copy a figure wrong. A data table holds the figures as they
were published, one row per food. The chat reads the row and cites the table,
and no model rewrites the figures on the way.

## What a data table is

A data table is a Markdown file in the folder `datasets/` of the wiki, one file
per category. The file has two parts: a block of settings between two lines of
`---`, and one Markdown table. The start of `datasets/legumes.md`, from the wiki
`nutrition`:

```markdown
---
type: dataset
category: legumes
format: long
key: food
key_languages:
  es: alimento
metrics:
  energy: kcal
  protein: g
  fibre: g
  iron: mg
dimensions: [fdc_id]
as_of: 2018-04-01
source: USDA FoodData Central, SR Legacy (April 2018), CC0 1.0
per: 100 g
---

| food | alimento | energy | protein | fibre | iron | fdc_id |
|---|---|---|---|---|---|---|
| Lentils, cooked | Lentejas cocidas | 116 | 9.02 | 7.9 | 3.33 | 172421 |
| Chickpeas, cooked | Garbanzos cocidos | 164 | 8.86 | 7.6 | 2.89 | 173757 |
```

Each setting does one thing:

- **type**: `dataset`. A file without it is not a data table.
- **category**: the name of the table. It equals the file name without `.md`.
- **format**: `long`, one row per key with one column per figure, as above.
  The other value, `matrix`, makes a grid. Its first column holds the key, and
  each other column header is a value of one dimension, such as a term in days.
- **key**: the column that names each row, here `food`.
- **key_languages**: optional. It names one more name column per language. An
  English wiki shows the names of `food`; a Spanish wiki shows the names of
  `alimento`, and both wikis share one file. The chat accepts either name.
- **metrics**: each column that holds a figure, with its unit.
- **dimensions**: columns that describe a row but are not figures, here the id
  of each food in FoodData Central.
- **as_of** and **source**: the date and the origin of the figures. The chat
  cites both.
- **per**: a setting of the nutrition domain, not of every table. The food
  tables declare `per: 100 g` ([chapter 6](06_domain_packages.md)).

Each setting can also be written in Spanish (`categoria`, `formato`, `clave`,
and so on). A file that writes the same setting in both languages is rejected.
The programmer reference of the format is
[`docs/contracts/datasets-format.md`](../contracts/datasets-format.md).

## Add a data table

1. Write the file, with its settings and its table, and save it as
   `datasets/<category>.md` inside the folder of the wiki.
2. Open the tab **Data** and check that the file has no mark. The mark «not
   valid» means that the chat does not use the file. The mark «incomplete» means
   that the chat uses it without some values. A click on the file shows each
   reason, such as «invalid date “april 2018” (expected YYYY-MM-DD)».
3. Open the tab **Ingest** and click **Scan sources/ for changes**. The scan
   generates the other names of the new terms, for review in the tab
   **Vocabulary** ([chapter 5](05_vocabulary.md)).

A data table is never ingested into pages: the scan reads its settings and its
rows, and no model rewrites them.

## Read a table in the tab Data

The tab **Data** lists the data files at the left. A click on a file shows its
settings, as the file writes them, and its table, one row per key. The figures
are not rounded: `0.0254` is shown as `0.0254`. Only the zeros at the end are
left out, so `9.50` is shown as `9.5`.

![The tab Data of the wiki nutrition: the list «Data files · 5» at the left
and, at the right, the settings of datasets/dairy.md and its table, with the
columns energy, protein, calcium, vitamin_d and fdc_id.](images/04_1-data.png)

The tab **Data** only reads. The files are edited with a text editor. The
application records those edits when the user opens the tab **History**, as the
point «datasets: data files edited by hand» ([chapter 9](09_history.md)).

## Ask for a figure

1. In the tab **Read**, ask a question that names the food and the figure, for
   example «How much protein do lentils have per 100 g?».
2. Read the figure and its citation in the answer.
3. Open the block «Data the model received (N rows)» under the answer. Compare
   the rows the model received with the figure of the answer.

![The answer to «How much protein do lentils have per 100 g?»: «Lentils,
cooked, contain 9.02 g of protein per 100 g (as of 2018-04-01, …)», with the source
and datasets/legumes.md, and the open block «Data the model received (5
rows)».](images/04_2-figure.png)

In the pre-retrieval mode, the code reads the rows the question names and hands
them to the model with the pages. In the agent mode, the model asks for the rows
with a tool. The audit page of the answer shows which of the two paths a
question took ([chapter 11](11_tracing.md)).

## Example

The screenshot shows the question «How much protein do lentils have per 100 g?»
in the wiki `nutrition`, in the pre-retrieval mode. The answer gives «9.02 g of
protein per 100 g», with the date 2018-04-01, and cites `datasets/legumes.md`. The row
`Lentils, cooked` of the file above holds `9.02` in the column `protein`.

## What a data table does not do

- **Calculate.** The chat reads rows as they are. A sum, such as the protein of
  a meal, needs a domain package ([chapter 6](06_domain_packages.md)).
- **Check the prose of the answer.** The model writes the sentence around the
  figure. A figure that no row, passage or question supports gets the red mark
  of [chapter 2](02_asking_questions.md).
- **Update itself.** The figures are as of the date in `as_of`. New figures
  need a new version of the file.
