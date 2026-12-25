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
- **NLI verifier**: the local verifier of sentences.
- **Vector search**: the SQLite extension and the model that search by meaning.

A missing program shows why an ingestion can fail ([chapter
3](03_adding_documents.md)).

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
| Vectors of the fragments | **Compute the vectors** | computes the vector of each fragment that has none. The title of the panel counts the fragments with a vector and all of them | no: only the local model that computes the vectors |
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

## The vector search

The vector search finds a fragment that shares no word with the question
([chapter 2](02_asking_questions.md#the-three-searches)). It is optional and off
by default.

To use it in a wiki that already has documents:

1. Click **Install the vector search** in the configuration line, and confirm.
   The installation downloads the model that computes the vectors, about 470 MB,
   and the same packages that the verifier uses.
2. Reload the tab and click **Compute the vectors**. The operation runs on the
   computer and does not call the language model.
3. Tick **Compute the vectors** in the tab **Settings**. From then on, each
   operation that writes pages or documents ends by computing the new vectors.
4. Choose the search in the chat.

### When it says «This Python cannot run it»

The vector search is an extension of SQLite. The Python of some installers does
not load extensions: it happens with the one of python.org on macOS. The wiki
works, and searches by keywords. The remedy is to create the environment again
with another Python:

1. Install Python with Homebrew (`brew install python@3.12`) or with `uv` (`uv
   python install 3.12`).
2. Delete the folder `.venv` of the application. The wikis are not in that
   folder.
3. Run `quickstart.py` with the new Python.

### A pocket RAG

This vector search is made for one wiki on one computer. It serves to compare the
searches on one's own documents before designing a system. **A production system
at scale needs another architecture.**

| | In this wiki | In a system at scale |
|---|---|---|
| The model that computes the vectors | fixed, `multilingual-e5-small`: it runs on the computer, in several languages | chosen by measuring several models with its own questions |
| The comparison | with every vector, in each question | with an index that compares only a part |
| The union of the two lists, in the hybrid search | made by the code of the application: one fragment of each list in turn | made by the database, in the same query |
| The order of the results | the one of each search | the one of a second model, which reads the first results again |

**The database does not do the hybrid search.** SQLite runs the search by
keywords and compares the vectors. The application joins the two lists. Some
databases, such as Weaviate, Qdrant or Elasticsearch, receive one query and
return one list. They usually add up the positions of each fragment in both
lists. The results of the hybrid search of this wiki do not predict the results
of those databases.

The model reads 512 tokens of each fragment. The end of a longer fragment does
not count in its vector.

## Load content from another process

The chat searches the database of the wiki, `.llmwiki/index.db`. It does not
depend on the process that wrote the pages. A program of your own, with or
without a language model, can write them: for example, from the export of a
document management system.

1. Write one Markdown file per topic in the folder `wiki/concepts/` of the wiki.
   Give each file a title: the field `title` of its front matter, or its first
   heading.
2. Open the tab **Maintain** and click **Rebuild the index**. It calls no model.
3. To search by vectors, click **Compute the vectors** when the rebuild ends.
4. Ask a question in the tab **Read**, and open **Sources** to see the texts the
   model received.

**The titles decide which questions the chat accepts.** In the pre-retrieval mode
with the search by keywords, the code refuses a question that names no topic of
the wiki. A wiki with documents in `sources/` and no pages refuses questions that
the documents answer.

**A program that writes straight into `index.db`** needs the step of the vectors
too: the application does not detect the fragments that another program wrote.
**Rebuild the index** discards those fragments, because it starts again from the
files of `sources/` and `wiki/`.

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
