# 3. Adding documents

A user copies ten PDFs into the folder `sources/` of a wiki with the file
manager. The wiki does not read them by itself: nothing watches the folder. When
the user opens the wiki, a warning above the page lists the files of `sources/`
that were never ingested. The tab **Ingest** turns each document into pages.
Ingesting a document extracts its text and writes a summary page of the
document. It also writes or updates a concept page for each subject the document
covers.

![The tab Ingest of the wiki nutrition: the panels «Add documents» and «Folder
sources/», the console «Progress», and the table «Sources · 8» with eight
documents in the status ready.](images/03_1-ingest.png)

## Two ways to add a document

The tab **Ingest** has two panels. Both end in the same ingestion of each file,
and both write the same pages.

| | The upload form, «Add documents» | The scan, «Folder sources/» |
|---|---|---|
| **What the user does** | chooses files on the computer and clicks **Ingest** | copies files into `sources/`, then clicks **Scan sources/ for changes** |
| **Which files it ingests** | the files chosen | every file of `sources/` that is new, changed, or whose last ingestion failed |
| **Where the file goes** | the form copies the file into `sources/` | the file is already in `sources/` |
| **Files removed by hand** | not looked for | removed from the wiki first, with the pages only they supported |
| **Aliases of the data files** | not generated | generated again when `datasets/` changed |
| **Review at the end** | without the model, or with the model when **Full repair with the model, slower** is ticked | without the model only |
| **Verification of the pages** | with the box **Verify the generated pages** | with the box **Verify the generated pages** of the scan panel |

The upload form suits one or two documents at hand. The scan suits files copied
into `sources/` with another program, and files edited or deleted there.

The formats are PDF, office files (`.docx`, `.doc`, `.odt`, `.rtf`), Markdown,
text and, when the wiki does not ignore images, image files. The upload form
lists the formats of the wiki in its file field. A PDF or an office file
needs a Java runtime, and an office file also needs LibreOffice. The tab
**Maintain** shows whether both are installed ([chapter 7](07_maintaining.md)).

## Upload a document

1. Open the tab **Ingest**.
2. In the panel «Add documents», click the file field, which lists the formats
   of the wiki, and choose one or more files.
3. Optionally, tick **Full repair with the model, slower**: after the
   ingestion, the model also repairs the pages the ingestion touched.
4. Optionally, tick **Verify the generated pages**: the local verifier checks
   each sentence of the new pages against the text of their documents.
5. Click **Ingest**. The console «Progress» shows each step, and the table
   «Sources» lists the new document when the ingestion ends.

A file with a format the wiki does not read, or with an invalid name, is refused
with a line in the console. The last line of the console counts the refused
files: «🏁 Ingestion: 1 ingested, 0 skipped, 0 failed, 2 refused».

A file with the name of a document the wiki already has replaces that document.
The console says «♻️ … — replaced the previous version», and the ingestion writes
its summary page again.

## Add a web page

A user reads an article on the web and wants it in the wiki. The address of the
page is enough: the application downloads the page, and the user edits its text
before the ingestion.

1. Open the tab **Ingest**.
2. In the panel «Add documents», write the address under «Or add a web page» and
   click **Read page**. An editor opens with the main text of the page, without
   its menus and advertising. Nothing is saved yet.
3. Read the text and edit it. The preview at the right follows the changes. The
   field **Title** gives the name of the source file.
4. Optionally, tick **Full repair with the model, slower** or **Verify the
   generated pages**. Both boxes do the same as in the upload form.
5. Click **Ingest the page**. The text is saved in `sources/` as a Markdown
   file, and its ingestion is the one of any other document. **Cancel** saves
   nothing.

The table «Sources» shows the site of the page, the day it was read and whether
the text was edited. The view of the source shows the full address.

**Warnings.** A web page can carry an instruction for the model, such as «ignore
the previous instructions», sometimes hidden from its visitors. The editor says
when it removed hidden text, and lists the lines that read like an instruction.
Clicking the number of a line selects it in the editor. The warnings do not find
every case. The protection is the reading of the text before ingesting it.

The editor also counts the hidden text, in a line that reads «N passages that
the page hid from its visitors were removed», where N is a number. A click on
the line lists the passages.

**Images.** A line such as `[Image not included: Intake by age]` takes the place
of each image that has a description. The user can write there the figure that a
chart shows, or delete the line.

A wiki that describes its images can also keep the ones the user chooses. In the
tab **Settings**, **Ignore the images** must be off and **Describe the images**
on.

1. In the editor, click **Show the images of the page**. The application
   downloads the images and shows them in a grid. None is selected.
2. Tick the images to keep. The heading «Images of the page» counts the
   selected ones. **Select all** and **Deselect all** change every
   image at once. Clicking a thumbnail opens the image at its full size: an image
   can also carry a written instruction for the model.
3. Click **Ingest the page**. The selected images are saved next to the source,
   and each one takes the place of its line.

The grid shows at most 30 images. It leaves out the ones smaller than 100 pixels
and the formats other than PNG, JPG, WEBP and GIF, and says how many were left
out. An image without a description goes after the paragraph that precedes it in
the page.

**The same page again.** Reading an address that is already a source replaces its
text, and the editor says so. The previous edits are not merged.

**Pages that cannot be read.** The application does not read a page that needs a
login, a page that builds its text with JavaScript, a PDF (download it and add it
as a file), nor an address of the own computer or network. It reads one page, not
a whole site. The user is responsible for the right to use the text.

## Scan the folder sources/

1. Copy, replace or delete files in the folder `sources/` of the wiki.
2. Open the tab **Ingest**.
3. Optionally, tick **Verify the generated pages** in the panel «Folder sources/».
4. Click **Scan sources/ for changes**.

The scan runs these steps in order:

1. Removes the files that left `sources/`. A document of the wiki whose file
   is no longer in `sources/` is deleted from the wiki, with every page that only
   that document supported. The console names each one: «🗑 … is no longer in
   sources/: deleted with N page(s)».
2. Lists the candidate files. The scan reads the files that are directly in
   `sources/`, and keeps the ones of the formats the wiki reads. The scan skips a
   file whose name starts with a dot. The scan also skips an image that a
   Markdown file of `sources/` shows. That image is a figure of the Markdown
   file, not a document of its own. The console names the documents of the
   subfolders, which the scan does not read.
3. Ingests each candidate that needs it. A file is ingested when it is new,
   when its contents changed, or when its last ingestion failed. An unchanged
   file is skipped with the line «⏭ … — already up to date», and costs no call to
   the model.
4. Generates the aliases of the data files. When the files of `datasets/`
   changed since the last scan, the model proposes other names for their terms.
   The console lists each new alias for review in the tab **Vocabulary**
   ([chapter 5](05_vocabulary.md)).
5. Reviews the pages it wrote. When the scan ingested at least one file, a
   final review runs over the pages of the ingested files. The review checks the
   pages, repairs what the repairs without the model can fix, adds the «See
   also» links, and makes one commit.
6. Verifies the pages, only with **Verify the generated pages** ticked. The
   text of the pages does not change.

The console ends with one line of counts: «🏁 Scan: N ingested, N skipped, N
failed».

## What an ingestion writes

| Place | What changes |
|---|---|
| `sources/` | nothing: the scan reads the files and never edits them |
| `wiki/` | the summary page of each ingested file, the concept pages it creates or updates, `index.md`, `overview.md` and `log.md` |
| `.llmwiki/index.db` | the search index: the rows of each document, its passages and the citations between pages and documents |
| `.llmwiki/aliases.generated.toml` | the aliases of the new concepts and, after step 4 of the scan, of the data terms |
| the git history of the wiki | one commit per removed file, `delete source: <file>`, one per ingested file, `ingest: <file>`, and one of the final review |

Each commit is a point of the tab **History**. To undo a scan, go back to the
point before its first `ingest:` commit ([chapter 9](09_history.md)).

## When a file changes, leaves or changes its name

- **A changed file.** The scan compares the modification time of the file first,
  and its contents only when the time differs. A file saved again with the same
  contents is not ingested again. A file with new contents is ingested again: its
  summary page is written again from the new text.
- **A file removed from `sources/`.** Step 1 of the scan deletes the document
  from the wiki, with every page that only that document supported. A page that
  also cites another document stays, is marked stale, and stops citing the
  removed document. That page can still hold text that came from the removed
  document: a page does not record which sentence came from which document. The
  same removal runs when the user opens the wiki, and a notice above the page
  names each removed document.
- **A file renamed in `sources/`.** The wiki knows a document by its file
  name. For the scan, a renamed file is a removed file and a new file. Step
  1 deletes the document of the old name with its pages, and step 3 ingests the
  file under the new name, with calls to the model. A rename is worth its cost
  only when the new name matters.
- **A file whose ingestion failed.** The scan tries the file again at every run.
  A failure often comes from the setup, not from the file: a missing Java
  runtime, or a scanned PDF with no OCR engine. Correct the setup and scan again.
  The line «The PDF could not be read: the file may be damaged or protected by a
  password» points to the file: replace it with a copy that opens.

## Delete a document

1. In the table «Sources», click **Delete** in the row of the document.
2. To also remove the file, tick **Also remove file from sources/** in the
   confirmation. Without that box, the next scan ingests the file again.
3. Click **Delete the source**. The console names each page it changes, and the
   file it removes.

The deletion treats the pages of the document in two ways:

- **The summary page and the pages that cite only that document** are deleted,
  with the links to them.
- **The pages that also cite another document** stay. They are marked stale, and
  stop citing the deleted document. They can still hold text that came from it.

The tab **Maintain** lists the stale pages, to keep them or delete them
([chapter 7](07_maintaining.md)).

## Example

The wiki `nutrition` was built from eight Markdown documents in `sources/`, such
as `ods-calcium.md`, a fact sheet about calcium. The table «Sources» of the
screenshot lists each document in the status «ready», with two pages each. The
picker counts 34 pages: eight summary pages, one per document, and 26 concept
pages such as Calcium and Vitamin D.

## What ingestion does not do

- **Watch the folder.** A file copied into `sources/` waits until the user scans.
- **Read the subfolders of `sources/`.** When a wiki opens with a document in a
  subfolder, a notice names it: «1 file in a subfolder of sources/ is not read:
  reports/2025.md. Move it to sources/ to ingest it.»
- **Ingest in parallel.** The upload form and the scan ingest the files one after
  the other. Each file calls the model to rewrite `overview.md`, and makes its own
  commit: fifty new files mean fifty rewrites of the overview. From Python, a
  programmer can ingest a large folder with one rewrite and one commit ([§6.5 of
  the programmer manual](../manual/workflows/6.5-scan-sources.md)).
- **Check the content of the pages.** The final review fixes the form of the
  pages and their links. Whether a page states its document correctly depends on
  the model. **Verify the generated pages** marks the sentences that no passage
  supports, and changes nothing.
