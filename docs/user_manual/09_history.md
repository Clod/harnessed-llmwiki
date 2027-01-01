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
generated aliases. Going back never changes `sources/`. The confirmation names
each document that the pages of the point cite and that is no longer in
`sources/`. The next opening of the wiki deletes those documents from the wiki
again, with the pages only they supported ([chapter 3](03_adding_documents.md)).

## The history of one page

**History** in the toolbar of a page, in the tab **Read**, lists the points
that changed that page. Each one shows the page as it was at that point, and
compares it with the current text.

## Example

The screenshot comes from a copy of the wiki `nutrition` in which two pages
were edited: Calcium, then Iron. The copy had no history, so its first point,
«start of history», holds all its 37 pages. **Go back to this point** on the row
«edit: concepts/calcium» would undo the edit of the page Iron and keep the edit
of the page Calcium. The same button on the row «start of history» would undo
both edits.

## What the history does not do

- **Keep a history without git.** With `WIKI_AUTOCOMMIT=0`, or without git, the
  wiki makes no commit and its changes cannot be undone. The tab has no point, and
  says which of the two is the reason. After installing git, restart the
  application.
- **Restore a document file.** A document deleted from `sources/` stays deleted.
