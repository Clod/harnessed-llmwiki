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

1. Click **Open** in the row of a wiki. The tag «last opened» marks the wiki
   opened most recently.
2. To try an example, click **Open a copy** in the table «Example wikis». The
   application copies the example into the wikis folder and opens the copy. The
   original example does not change. Once the copy exists, the button says
   **Open** and opens that copy.
3. To open a wiki that is not in the list, click **Open another folder…** and
   choose its folder. Write the path of the folder in the field, or click the
   subfolders, and then click **Open this folder**. **Create folder** makes a new
   folder inside the one shown.

A wiki opened from another folder stays in the list. **Remove from the list**
takes it out, and its folder stays on the disk.

A folder with no wiki yet shows **Create a wiki here…** in that dialog. The
dialog asks for the **Language of the wiki**. **Create the wiki** creates the
folders `wiki/`, `sources/` and `.llmwiki/` and the file `wiki_config.toml`.

The first time a wiki opens, the application also creates a git repository in
its folder, for the tab **History** ([chapter 9](09_history.md)). A wiki that
has its own repository keeps it.

## The screen of a wiki

A wiki opens on the tab **Read**, at its Home screen. The Home screen shows the
name of the wiki and the conversation. A question asked there is about the whole
wiki: the chat sends no open page with it. **Home**, in the toolbar of a page,
returns to that screen. A wiki with no pages opens on the tab **Ingest**.

The screenshot shows the same tab with a page open.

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
  show or hide the index of pages and the conversation. Only the tab **Read**
  shows the name and the two buttons.
- **Help**: opens the chapter of this manual about the current screen, in a new
  tab of the browser. The list of wikis has this link too.
- **EN | ES**: the language of the interface. The language of the interface does
  not change the language of the wiki.

The line between two panels changes their width: drag it, or select it and use
the arrow keys. A double click restores the width.

## Find a page

The index lists the pages by title. A user who wants to read about the
absorption of iron types «absorption» in the index field and finds no page: no
title of the wiki `nutrition` has that word. The switch **Text** makes the same
field search the text of the pages.

![The tab Read with the index open: the field holds «absorption», the switch Text
is on, and a list replaces the index. The first entry is Heme Iron, section
Definition, with a fragment where «absorption» is highlighted.](images/01_3-search.png)

1. If the index is hidden, click **Index** in the header.
2. Type a word in the field «Search titles…». The index keeps the pages whose
   title contains it. Accents and case do not count.
3. To search the text of the pages, tick **Text**. The field becomes «Search the
   text…», and a list of pages replaces the index.
4. Click an entry of the list to open its page. The page opened shows the same
   search, so the other entries stay one click away.
5. Untick **Text** to see the index again.

Each entry of the list gives the title of the page, its section and a fragment
of its text with the words highlighted. «absorption» lists 9 pages. The first
one is Heme Iron: «Vitamin C improves the absorption of plant iron».

- **Accents and case** do not count, and a word matches in any form. In the
  wiki `nutricion`, «absorcion» lists the same 7 pages as «absorción».
- **A phrase between double quotes** must appear as written, accents included.
  `"vitamin D"` lists the 12 pages that hold those two words together.
- **No page with every word**: the list shows the pages that hold some of the
  words, under the note «No page contains every word. These pages contain some
  of them.» «absorption iron zinc» lists 14 pages with that note.

## Example

The wiki `nutrition` holds eight documents about nutrients and 34 pages. The
page Calcium, in the screenshot above, says «The recommended amount is 1,000 mg
per day for most adults…» and ends the sentence with `ods-calcium.md`. That name
is a link to the document the sentence came from.

## What this chapter does not cover

- **The pages index, overview and log.** The switch **Text** does not search
  them.
- **Users.** The application has no accounts and no password. It listens on
  `localhost` only, for one user on one machine. It refuses a change that a
  page of another website requests.
- **The language of a wiki.** The language is chosen when the wiki is created.
  The tab **Settings** shows it and does not change it.
