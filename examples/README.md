# Example wikis

Pre-ingested, ready-to-browse demo workspaces. The installer copies them to your
wikis folder, the wiki picker lists them (**Open a copy**), and
[`quickstart.py`](../quickstart.py) installs one. Each folder is a complete wiki
workspace: the web interface shows real content immediately, **no ingestion or LLM
required just to browse** (chat needs an LLM; browsing the generated pages does not).

| Demo | Language | Contents |
|------|----------|----------|
| `fairy-tales/` | English | Three public-domain fairy tales (Cinderella, Snow White, Little Red Riding Hood) ingested into concept + summary pages, with a prebuilt FTS index. |
| `cuentos-de-hadas/` | Spanish (`es`) | Three public-domain tales (La Cenicienta, Blancanieves, Caperucita Roja — Perrault & the Grimms) ingested into Spanish concept + summary pages, with a prebuilt FTS index. Mirrors `fairy-tales/` to show the `language = "es"` path. |
| `finanzas-argentinas/` | Spanish (`es`) | Argentine personal-finance advisor. Six instrument docs (plazo fijo, FCI money market, caución, acciones, bonos CER/UVA, dólar linked) ingested into Spanish concept + summary pages, **plus a `datasets/` folder** of live rates/prices that a deterministic `estimar_alternativas` advisory ranks and cites (never fabricating a number; equities/FX flagged non-estimable). Ships `GUIA_DEMO.md`, a step-by-step demo script that doubles as a 9-question acceptance test. |
| `nutrition/` | English | Vitamins, minerals and a healthy dietary pattern: six NIH Office of Dietary Supplements fact sheets and two excerpts of the *Dietary Guidelines for Americans, 2020-2025*, **plus four data tables** (fruits, vegetables, legumes, dairy) with the nutrients per 100 g of 36 foods from USDA FoodData Central, and a fifth table of recommended daily amounts. The `nutrition` domain tools compute meal totals, food rankings, the grams of a food for a target and the share of the daily amount. Shares its documents and tables with `nutricion/`. |
| `nutricion/` | Spanish (`es`) | The same documents and the same data tables as `nutrition/`. The tables declare an English and a Spanish name per food (`key_languages`), so this wiki answers «Aguacate» where `nutrition/` answers «Avocado». `wiki_config.toml` declares regional names as aliases (palta, frutilla, choclo, poroto, …). |

## What's inside a demo

```
fairy-tales/
├── wiki/              # generated concept/summary/overview/index pages (markdown)
├── sources/           # the original PDFs the wiki was built from
├── .llmwiki/index.db  # prebuilt SQLite + FTS5 index (so search/chat work offline)
├── wiki_config.toml   # per-wiki assistant config (language, system prompt, prompts)
└── .gitignore         # a realistic per-wiki ignore (note: it ignores .llmwiki/)
```

> The `.llmwiki/index.db` is **force-added** in this repo so the demo ships
> search-ready. The demo's own `.gitignore` still excludes `.llmwiki/`, so when
> the installer copies this folder into your wikis folder and you later ingest your
> own documents there, your index churn won't be tracked.

A demo may also carry a **`datasets/`** folder (markdown tables of live,
structured data such as rates or prices) and a **`GUIA_DEMO.md`** walkthrough —
`finanzas-argentinas/` has both. Datasets feed the chat's `query_dataset` tool
and any domain advisory; see that demo's guide for a worked example.

## Sources and credits of the nutrition demos

- **Fact sheets** (`sources/ods-*.md`): National Institutes of Health, Office of
  Dietary Supplements (ods.od.nih.gov), consumer versions, saved from the website as text. Works of the United States
  Government. Images and site navigation were not kept.
- **Dietary Guidelines excerpts** (`sources/dga-*.md`): U.S. Department of
  Agriculture and U.S. Department of Health and Human Services, *Dietary Guidelines
  for Americans, 2020-2025*, DietaryGuidelines.gov (public domain information).
- **Food tables** (`datasets/fruits.md`, `vegetables.md`, `legumes.md`, `dairy.md`):
  USDA FoodData Central, SR Legacy (April 2018), CC0 1.0. Each row carries its
  `fdc_id`, so every figure can be checked at fdc.nal.usda.gov.
- **Recommended amounts** (`datasets/recommended_amounts.md`): the «How much … do I
  need?» tables of five of the fact sheets (calcium, iron, potassium, vitamin C,
  vitamin D). Each row names its fact sheet and the date of its last update.

**These wikis do not replace medical advice.** As the fact sheets say, the
information should not take the place of the advice of a health professional.

## Adding a demo

Drop another pre-ingested workspace folder here. The installer, the wiki picker and
`quickstart.py` find any subfolder that contains a `wiki/` directory.
