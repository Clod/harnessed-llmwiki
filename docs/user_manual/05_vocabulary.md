# 5. Vocabulary and aliases

A user in Argentina asks the Spanish wiki `nutricion` «¿Cuántas calorías tiene
la palta?». The data table names that fruit «Aguacate», the name used in
Spain and Mexico. Without help, the wiki does not know that «palta» and
«Aguacate» are the same fruit. An alias is another name for a name the wiki
covers: with the alias «palta» of «Aguacate», the question reaches the row
Aguacate. The tab **Vocabulary** shows the names the wiki covers and edits
their aliases.

![The tab Vocabulary of the wiki nutricion: the panels «Roster · 209»,
«Aliases · 96», «Blacklist · 0», «Rejected aliases · 0» and «Questions about
the whole wiki · 13».](images/05_1-vocabulary.png)

## The panels

- **Roster**: the names the wiki covers. They come from four places: the
  categories and the keys of the data tables, the titles of the concept pages,
  and the topics the pages declare. Each name shows its origin: «dataset»,
  «dataset key», «page» or «page topic». A click on a name opens its page or
  its data table, and the field «Search the roster…» filters the names. In the
  mode Pre-retrieval with the search by keywords, a question that names none of
  them is refused. The vector and hybrid searches look for fragments anyway
  ([chapter 2](02_asking_questions.md#the-three-searches)). The roster only
  reads: it changes with the pages and the data tables.
- **Aliases**: the other names of each name of the roster. An alias marked
  «generated» was proposed by the model during an ingestion. An alias marked
  «hand-written» was written from this tab or in `wiki_config.toml`.
- **Blacklist**: terms the wiki does not cover. A question that mentions one is
  refused at once, before any search.
- **Rejected aliases**: aliases a name must never have. The ingestion does not
  write them again, and the chat does not use them.
- **Questions about the whole wiki**: expressions such as «este wiki» or «cada»
  that mark a question about the whole wiki. Such a question receives the
  overview and the index of the wiki instead of a few pages. The list starts with
  the expressions of the language of the wiki. **Add** and **Remove** change it,
  and the first change writes the whole list into `wiki_config.toml`.
- **Calculation requests**: expressions that mark a request for a calculation.
  The panel appears only when an enabled domain package uses it, as in the wiki
  `finanzas-argentinas` ([chapter 6](06_domain_packages.md)).

Above the panels, «Findings of the vocabulary review» lists the problems that the
code found in the lists. The block appears only when there is one.

## Add an alias

1. Open the tab **Vocabulary**.
2. In the panel «Aliases», type in the field «Name of the roster» the name the
   alias stands for. The field suggests the names of the roster.
3. Type the other name in the field «Alias».
4. Click **Add**. The alias appears as «hand-written».

## Remove a wrong alias

A generated alias can be wrong: two words that look alike but name different
things, which is a false synonym. An alias that sends a question to the wrong
name makes the chat answer about the wrong thing.

1. Find the alias in the panel «Aliases».
2. Click **Reject** next to a generated alias, or **Remove** next to a
   hand-written one.

A rejected alias moves to the panel «Rejected aliases», and the next ingestion
does not propose it again. **Accept again** takes back the rejection. The alias
returns to the panel «Aliases» at once, unless an ingestion ran after the
rejection. In that case, it returns when an ingestion proposes it again.

## Keep a subject out

1. In the panel «Blacklist», type the term in the field «Term».
2. Click **Add**.

The blacklist accepts only a term the roster does not hold: a term the wiki
covers cannot be blacklisted.

Every change of this tab is written to `wiki_config.toml` as one commit of the
wiki, and applies from the next question.

## Example

The file `wiki_config.toml` of the wiki `nutricion` holds regional names of the
foods, written by hand:

```toml
[alias_datos]
"Aguacate" = ["palta"]
"Fresa" = ["frutilla"]
"Maíz dulce" = ["choclo", "elote"]
"Lentejas cocidas" = ["lentejas"]
```

The table `fruits.md` has the row «Aguacate» in its Spanish name column. The
alias «palta» lets the question «¿Cuántas calorías tiene la palta?», one of the
example questions of the wiki, reach that row. The panel «Aliases» of the
screenshot also lists generated aliases, such as «Teens 14–18 years» of the
key «Adolescentes de 14 a 18 años».

## What the vocabulary does not do

- **Guess a name.** A regional name that is not an alias is not recognized as
  the name of the roster it stands for.
- **Edit the roster.** The roster changes only with the pages, their topics and
  the data tables. The topics of a page are edited in the editor of that page.
- **Check a generated alias.** The model proposes the generated aliases, and
  nothing checks them. Each new alias is listed in the console of the scan for
  review ([chapter 3](03_adding_documents.md)).
