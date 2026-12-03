# 1. Getting started

A user has a folder of PDFs about nutrition and wants to ask questions about
them. Searching each PDF by hand gives a list of passages, not an answer. A wiki
holds pages that a model wrote from those documents, and each sentence of a page
names the document it came from. This chapter installs the application, opens a
wiki and shows the tabs of its screen.

## Install and start

1. Download the project from GitHub (**Code → Download ZIP**) and extract it, or
   clone it with git.
2. Run the installer: `install.cmd` on Windows, `bash install.sh` on macOS and
   Linux.
3. Accept the folder the installer proposes for the wikis, or type another one.
   The installer copies the example wikis into that folder.
4. Start the application: `open_web.cmd` on Windows, `bash open_web.sh` on macOS
   and Linux. The browser opens <http://localhost:8765>.
5. Open a wiki, then the **Settings** tab, and set the chat model
   ([chapter 10](10_settings.md)).

The pages of a wiki can be read without a model. The chat and the ingestion of
documents need one. [`INSTALLER.md`](../../INSTALLER.md) explains each step of
the installer, and the project [`README.md`](../../README.md) gives the setup by
hand.

## Choose a wiki

The first screen, «Choose a wiki», lists the wikis of the wikis folder, with
their language and their counts of sources and pages.

![The screen «Choose a wiki»: a table with the wikis nutrition and nutricion,
and below it the table «Example wikis» with five examples and the links «Open»
and «Open a copy».](images/01_1-picker.png)

1. Click **Open** in the row of a wiki.
2. To try an example, click **Open a copy** in the table «Example wikis». The
   application copies the example into the wikis folder and opens the copy. The
   original example does not change.
3. To open a wiki that is not in the list, click **Open another folder…** and
   choose its folder.

A folder with no wiki yet shows **Create a wiki here…** in that dialog. The
dialog asks the language of the wiki, and **Create the wiki** creates the
folders `wiki/`, `sources/` and `.llmwiki/` and a git repository.

## The screen of a wiki

A wiki opens on the tab **Read**, at its page `overview`.

![The tab Read of the wiki nutrition: the header with the wiki selector and nine
tabs, the page Calcium in the middle, with citations such as
ods-calcium.md after each sentence, and the conversation panel at the
right.](images/01_2-read.png)

The header holds, from left to right:

- **llmwiki**: returns to the screen «Choose a wiki».
- **The wiki selector**: switches to another wiki without returning to the list.
- **The nine tabs**, each with its chapter:

  | Tab | What the user does there | Chapter |
  |---|---|---|
  | Read | reads the pages and asks questions | [2](02_asking_questions.md) |
  | Ingest | adds documents | [3](03_adding_documents.md) |
  | Maintain | checks and repairs the wiki | [7](07_maintaining.md) |
  | Relations | sees the graph of pages and documents | [8](08_relations.md) |
  | Vocabulary | edits the other names of each term | [5](05_vocabulary.md) |
  | Data | reads the data tables | [4](04_data_tables.md) |
  | Tools | sees and enables the calculation tools | [6](06_domain_packages.md) |
  | History | goes back to an earlier point | [9](09_history.md) |
  | Settings | sets the models and the options of the wiki | [10](10_settings.md) |

- **The name of the chat model**, then the buttons **Index** and **Chat**, which
  show or hide the index of pages and the conversation.
- **EN | ES**: the language of the interface. The language of the interface does
  not change the language of the wiki.

## Example

The wiki `nutrition` holds eight documents about nutrients and 34 pages. The
page Calcium, in the screenshot above, says «The recommended amount is 1,000 mg
per day for most adults…» and ends the sentence with `ods-calcium.md`. That name
is a link to the document the sentence came from.

## What this chapter does not cover

- **Users.** The application has no accounts and no password. It listens on
  `localhost` only, for one user on one machine.
- **The language of a wiki.** The language is chosen when the wiki is created.
  The tab **Settings** shows it and does not change it.
