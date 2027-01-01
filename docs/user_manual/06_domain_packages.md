# 6. Domain packages and the tab Tools

A user asks «How much protein and fibre do 150 g of lentils and 200 g of skim
milk give?». The data tables hold the figures per 100 g, so the answer needs a
calculation: 9.02 g × 1.5 plus 3.37 g × 2. A model that does that arithmetic in
its head can get it wrong, and nothing would show the error. A domain package
adds calculation tools that the chat calls. The code computes the figures from
the tables, and appends the result to the answer as a table.

## The tab Tools

The tab **Tools** lists the tools the model can call, in two groups:

- **Generic tools**: the four tools of every wiki. They read a page, search the
  pages, search the documents and read a data table.
- **One section per domain package**: the tools the package adds, its data
  requirements and its calculation functions, with their code.

Each tool shows its state, its description and a table with its arguments. An
«Inactive» tool says why. For example, `query_dataset`, which reads a data table,
is inactive in a wiki with no data tables, and in a wiki whose domain package
brings its own tools to read them.

The application ships with two packages. This chapter describes `nutrition`. The
other one, `finance_argentina`, compares Argentine investments, and the example
wiki `finanzas-argentinas` enables it. Its section in the tab **Tools** describes
its tools and the data each one needs.

## What the nutrition package adds

The nutrition package adds four tools.

| Tool | What it computes | Question it answers |
|---|---|---|
| `meal_totals` | the nutrients of a meal: each food with its weight in grams | «How much protein do 150 g of lentils and 200 g of skim milk give?» |
| `rank_foods` | the foods ordered by one nutrient, per 100 g or per 100 kcal | «Which fruit has the most vitamin C?» |
| `grams_for_target` | the grams of one food that give a target amount of a nutrient | «How many grams of spinach give 5 mg of iron?» |
| `daily_share` | the recommended daily amount of a nutrient for every life stage and, when the question names a food, the share that a portion gives | «How much iron does a 30-year-old woman need per day?», «What part of the daily calcium do 200 g of yogurt cover?» |

Each tool carries the label «Verbatim: the code appends its result to the
answer». The model writes the sentences of the answer, and below them the code
appends the table the tool returned, exactly as the tool returned it.

## Enable the package in a wiki

A package runs only in a wiki whose owner enables it. The example wikis
`nutrition` and `nutricion` ship with the package enabled.

1. Open the tab **Tools**. The section of each package shows its name and the
   state «Enabled in the wiki» or «Not enabled in the wiki».
2. Click the name of the package to open its section.
3. Tick **Enabled in this wiki**, or untick it to disable the package.
4. Click **Save**. The choice is written to `wiki_config.toml`, in the list
   `enabled` of the section `[domains]`, and applies from the next question.

![The section nutrition of the tab Tools: the box «Enabled in this wiki»
ticked, the line «Categories that meet the requirements: dairy, fruits,
legumes, recommended_amounts, vegetables», and the tools meal_totals,
rank_foods and grams_for_target, each marked «Active».](images/06_1-tools.png)

## The data checks

An enabled package checks the data tables of the wiki before it activates a
tool. Each table of the wiki is one of three kinds for the nutrition package:

- **A food table** declares `per: 100 g` in its settings and has rows. The
  tools use it.
- **The table of recommended amounts**, `recommended_amounts.md`, has the
  figure `amount` and the columns `nutrient` and `unit` in its rows.
  `daily_share` needs it.
- **Any other table** the package does not use.

The section of the package lists the «Categories that meet the requirements»,
and the «Excluded categories» with the reason of each, for example «declares
`per: 1 cup`, not `per: 100 g`». The table «Data requirements» shows each
category with the value its file declares and the state «Meets them» or «Does
not meet them».

A tool is «Active» when the chat can call it in this wiki. The tools are active
when at least one food table passes its check. `daily_share` also needs the
table of recommended amounts to pass. The header of the section counts the
active tools, for example «4 of 4 active».

## Ask a question that needs a calculation

1. In the tab **Read**, choose the mode **Agent with evidence check**.
2. Ask a question that names the foods, their weights and the nutrients.
3. Read the table the code appended below the sentences of the model.

![The answer to «How much protein and fibre do 150 g of lentils and 200 g of
skim milk give?»: the sentences of the model, the note on who wrote each part,
the table «Meal totals» with a row per food and a total, and the line «Data:
datasets/legumes.md (as of 2018-04-01); datasets/dairy.md (as of
2018-04-01)».](images/06_2-tool-answer.png)

Between the sentences and the table, a note says who wrote each part: «The
figures in the text above were written by the model, and the code compared them
with the data consulted. The figures in the table below were computed by the
code from the data the table cites.»

## Example

The question of the screenshot, in the wiki `nutrition`, called `meal_totals`.
For 150 g of cooked lentils, the table «Meal totals» gives 13.53 g of protein
and 11.85 g of fibre: 9.02 g and 7.9 g per 100 g, times 1.5. For 200 g of skim
milk it gives 6.74 g of protein (3.37 g per 100 g, times 2). The total is 20.27
g of protein. The table of skim milk has no fibre figure, and the line under
the table says so: «Fibre: the table of Skim milk has no value; the total
leaves it out.»

## What a domain package does not do

- **Check the sentences of the model.** The note says so: the figures in the
  sentences above the table come from the model. The figures to trust are the
  figures of the table.
- **Run in a wiki that does not enable it.** A wiki that holds food tables but
  does not list `nutrition` in `[domains] enabled` gets no nutrition tool. The
  chat still reads its rows ([chapter 4](04_data_tables.md)).
- **Give medical advice.** The recommended amounts are general reference values
  of the NIH Office of Dietary Supplements, by life stage.
