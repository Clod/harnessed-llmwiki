# 7. Maintaining the wiki

A user deletes a document from the tab **Ingest**. Three concept pages cited
that document and also cite others, so the three pages stay, marked stale. A
month later, a link of another page points to a page that no longer exists.
Nothing in the tab **Read** shows either problem. The tab **Maintain** finds
those problems and repairs them, page by page or for the whole wiki.

![The tab Maintain of the wiki nutrition: the configuration line with the
model, the server, Java, LibreOffice, OCR and «NLI verifier Installed», then the
panels «Summary pages», «Verify pages», «Lint and repair», «Stale pages · 0» and
«Index of the wiki», and the console «Progress».](images/07_1-maintain.png)

## The configuration line

The line at the top shows what the wiki uses:

- **Model** and **Server**: the model and the address of its service.
- **Java** and **LibreOffice**: the programs that read PDF and office files.
- **OCR**: the engine that reads scanned PDFs.
- **NLI verifier**: the local verifier of sentences. A missing
program shows why an ingestion can fail ([chapter 3](03_adding_documents.md)).

The local verifier is a model that runs on the computer and checks whether a
passage supports a sentence. When the line says «Not installed», **Install the
verifier** downloads it, about 550 MB, after a confirmation. The buttons that
verify are enabled on the next load of each screen, without a restart.

## The panels

Each panel does one task. Each button that deletes or rewrites asks for a
confirmation first, and only one operation runs at a time on a wiki. The
console «Progress» shows each step.

| Panel | Button | What it does | Calls the model |
|---|---|---|---|
| Summary pages | **Regenerate summary pages** | writes again the summary page of each document, from the text already extracted. The concept pages do not change | yes |
| Verify pages | **Verify all pages** | checks each sentence of each page against the text of its documents. The text of the pages does not change | no: the local verifier only |
| Lint and repair | **Run Wiki Lint & Repair** | reviews every page of the wiki and repairs the problems it finds, such as a link to a page that does not exist | yes |
| Stale pages | **Delete N stale pages** | deletes the pages marked stale | no |
| Index of the wiki | **Rebuild the index** | rebuilds the search index from `sources/` and `wiki/`. The previous index is kept as a copy | no |

A stale page is a page that cites a deleted document and was not written again
afterwards. The page can still rely on its other documents. Its text can also
still hold sentences from the deleted document.

## Check and repair the whole wiki

1. Open the tab **Maintain**.
2. Click **Run Wiki Lint & Repair**, and follow the console.
3. When the panel shows stale pages, read them in the tab **Read**. Then click
   **Delete N stale pages**, or edit each page to keep it.
4. To mark the sentences that no document supports, click **Verify all pages**.
   A verified page shows its marks in the tab **Read**.

Each operation that changes pages makes a commit, which is a point of the tab
**History** ([chapter 9](09_history.md)).

## Work on one page

The toolbar of a page in the tab **Read** acts on that page only:

- **Edit** opens the editor: the Markdown at the left, a preview at the right,
  and the topics of the page. **Save** writes the page as one commit.
- **Verify** checks each sentence of the page against its documents.
- **Delete** deletes the page after a confirmation. The links to the page are
  removed, and the page stays in the history. The pages `index`, `overview` and
  `log` cannot be deleted.

## Example

The panel «Stale pages · 0» of the screenshot says that no page of the wiki
`nutrition` cites a deleted document. The configuration line shows «NLI
verifier Installed», so **Verify all pages** is enabled.

## What maintenance does not do

- **Check what a page claims.** Lint and repair fix the form of the pages and
  their links. Whether a sentence states its document correctly depends on the
  model that wrote the page. **Verify all pages** marks the sentences that no
  passage supports, and the verifier can be wrong.
- **Remove the text of a deleted document.** A stale page does not record which
  sentence came from which document. The user edits the page, or deletes it.
- **Change `sources/`.** No button of this tab edits or deletes a document file.
