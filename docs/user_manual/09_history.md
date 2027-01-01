# 9. History

A user scans `sources/` after copying a wrong folder into it. The scan writes
twenty pages from documents that do not belong in the wiki, and changes the
overview. Deleting each page by hand would take an afternoon, and would leave
the old overview lost. The wiki keeps a git history: every ingestion, edit,
deletion and repair is a point. The tab **History** goes back to the point
before the scan in one operation.

![The tab History of the wiki nutrition: three points, «edit: concepts/iron»,
marked «current», «edit: concepts/calcium» and «start of history: the wiki before
its first change», the last two with the button «Go back to this point». Each
point shows its date, its short identifier, its count of pages and «index
copy».](images/09_1-history.png)

The first time a wiki without a history opens, the application records its state
as the point «start of history: the wiki before its first change». The first
change of the wiki can then be undone too.

## What a point shows

Each row is one point, the newest first:

- **The date and the message** of the commit, such as `ingest: ods-iron.md` or
  `edit: concepts/iron`.
- **The short identifier** of the commit.
- **What it changed.** A click on the count lists the pages, and the configuration
  or data files. A point that changed no page shows a count of files.
- **«index copy» or «no copy».** A point with a copy of the search index comes
  back with that copy. A point without one comes back with an index rebuilt
  from the files, which needs Java for a PDF or an office file, and also
  LibreOffice for an office file. The wiki keeps the copies of the newest five
  points. The variable `WIKI_SNAPSHOT_KEEP` changes that number, and 0 keeps none.
- **«current»** marks the newest point.

## Go back to a point

1. Open the tab **History**.
2. Find the point to return to: the point before the change to undo.
3. Click **Go back to this point**. A confirmation says what changes and how
   the index comes back.
4. Confirm. The console «Progress» shows each step.

Going back is a new point: the history is not rewritten, and the points after
it stay in the list. A return can itself be undone by going back to the point
before it.

The confirmation refuses the return when a page of `wiki/` or the file
`wiki_config.toml` has changes that are not in any point yet.

## What a point covers

A point restores the pages of `wiki/`, the file `wiki_config.toml` (the
vocabulary lists and the settings), the data tables of `datasets/`, and the
generated aliases. One section of `wiki_config.toml` does not go back:
`[conversations]`, the settings of the record of the conversations of the
answers API, stays as it is. Going back never changes `sources/`. The confirmation names
each document that the pages of the point cite and that is no longer in
`sources/`. The next opening of the wiki deletes those documents from the wiki
again, with the pages only they supported ([chapter 3](03_adding_documents.md)).

## The history of one page

**History** in the toolbar of a page, in the tab **Read**, lists the points
that changed that page. **See this version** opens the page as it was at that
point, read-only. There, **Compare with the current version** shows the lines
that changed since then.

## Example

The screenshot comes from a copy of the wiki `nutrition` in which two pages
were edited: Calcium, then Iron. The copy had no history, so its first point,
«start of history», holds all its 37 pages. **Go back to this point** on the row
«edit: concepts/calcium» would undo the edit of the page Iron and keep the edit
of the page Calcium. The same button on the row «start of history» would undo
both edits.

## API conversations

An employee receives an answer about a leave from the chatbot of the company, and complains a
month later. The section **API conversations**, at the bottom of the tab, shows what the
chatbot answered and with which texts. It holds only the questions of the [answers
API](../api_server.md): the conversations of the tab **Read** are not recorded.

The section appears when the record is enabled ([chapter 10](10_settings.md)) or holds
conversations. With the record disabled and no conversation, the tab does not show it. It also
appears when a value of `[conversations]` is not valid: a warning says that the answers API will
not start, and why.

- **The list.** One row per conversation, the most recent first: the date of the last message,
  the user code, the first question, and the counts of answers, refusals and figures without
  support. «no code» means that the chatbot sent none. The list has 50 conversations per page:
  **Previous** and **Next** change the page.
- **Filters.** **User code** is the exact code. **Text** searches the questions and the answers,
  and ignores the case. **From** and **To** include both days. The text and the dates apply to one
  same question with its answer. Click **Filter**. **Remove the filters** goes back to the whole
  list.
- **The audit.** A click on a question opens the audit of that conversation, with the data of the
  record ([chapter 11](11_tracing.md#the-audit-of-a-recorded-conversation)).
- **Delete.** **Delete** in a row deletes one conversation. With a user code filtered, **Delete
  all the conversations of this code** deletes every conversation of that code. Both ask for a
  confirmation, and neither can be undone.
- **Download.** **Download CSV** gives one row per answer, for a spreadsheet. A cell that a
  spreadsheet would run as a formula starts with an apostrophe. **Download JSON Lines** gives
  the whole record. Both follow the filters.

Anyone who reaches the web interface can read and delete the record: the interface has no
sign-in. Going back to a point of the wiki changes neither the conversations nor the settings of the
record.

## What the history does not do

- **Keep a history without git.** With `WIKI_AUTOCOMMIT=0`, or without git, the
  wiki makes no commit and its changes cannot be undone. The tab has no point, and
  says which of the two is the reason. After installing git, restart the
  application.
- **Restore a document file.** A document deleted from `sources/` stays deleted.
