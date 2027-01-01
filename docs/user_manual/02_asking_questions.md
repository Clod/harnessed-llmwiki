# 2. Asking questions

A user asks a chat model «How much calcium do adults need each day?» and gets a
figure with no source. The user cannot tell whether the figure comes from a
document or from the model. The chat of a wiki answers from the pages of the
wiki and cites the document of each statement. The chat also marks the sentences
and the figures that no document supports.

## Ask a question

The conversation is the panel at the right of the tab **Read**.

1. Open a page of the wiki in the tab **Read**. The question can be about that
   page or about the whole wiki. To ask about the whole wiki with no page open,
   use the Home screen ([chapter 1](01_getting_started.md#the-screen-of-a-wiki)).
2. Type the question in the field «Ask something…». Enter sends it, and
   Shift+Enter adds a line. An empty conversation also lists up to four example
   questions: a click sends one.
3. Choose the **Mode** before sending (the next section compares the three
   modes).
4. Choose the **Search**, if the wiki has vectors. The section [The three
   searches](#the-three-searches) compares them.
5. To check each sentence of the answer, tick **Verify the sentences**.
6. Click **Send**.

The conversation keeps the earlier questions, so a second question can say «and
for women over 50?». **Clear** forgets the conversation. A new browser tab
starts a new conversation.

## The three modes

| Mode | Who searches the wiki | What the code checks |
|---|---|---|
| **Pre-retrieval** | the code searches the database of the wiki before it calls the model, and hands the texts it found to the model | the answer comes from the texts handed over, and the citation of each sentence |
| **Agent with evidence check** | the model searches the wiki with tools, and decides what to read | at least one tool returned evidence; otherwise the model is asked once more, and then the answer carries a warning |
| **No verification** | the model searches the wiki with tools | nothing: the answer appears as the model writes it |

Pre-retrieval is the recommended mode for questions about the pages. The agent
mode suits questions that need a calculation tool ([chapter
6](06_domain_packages.md)).

In the pre-retrieval mode, the group «Check that the pages answer the question»
adds one check of the answer:

- **No check**: the answer is shown as the model wrote it.
- **Evidence quote**: the model copies the sentence of the pages that answers
  the question, and the code looks for that sentence in the pages. The answer
  opens with the sentence, in a line «Evidence: …». The line says «Evidence:
  none» when the model found no sentence.
- **Judge**: a separate call to the model says whether the pages answer the
  question.

A failed check keeps the answer and shows it with a warning that names the
check. **Jev — not implemented** is disabled: it names an alternative that is not
built.

## The three searches

A user asks «What reptiles became servants?» in the wiki `fairy-tales`. Cinderella
says that six lizards became footmen, and does not use «reptiles» or «servants».
The search by keywords does not hand that fragment to the model. The vector
search does, because it compares meanings.

| Search | Which fragments the model receives |
|---|---|
| **By keywords** | the ones that hold the words of the question, or their stems |
| **Vector** | the ones with the nearest meaning, also when they share no word with the question |
| **Hybrid** | one of the vector list, one of the keyword list, and so on until the number is complete |

The application joins the two lists of the hybrid search, not the database
([chapter 7](07_maintaining.md#a-pocket-rag)).

The vector search compares vectors. A vector is a list of numbers that a model
computes from a text. Two texts with a similar meaning have near vectors.

The options **Vector** and **Hybrid** are disabled until the vector search is
installed and the vectors of the wiki are computed ([chapter
7](07_maintaining.md#the-vector-search)). The tooltip of the selector says what
is missing. The chat starts with the search that the wiki sets ([chapter
10](10_settings.md)).

**The risk of the vector search: it always finds fragments.** The question «How
do I fix a dripping tap?», asked in the wiki of fairy tales, has no answer there.
The search by keywords finds nothing. The vector search brings the nearest
fragments, about tales. The model decides whether they answer. The code discards
none by its distance, because the distances of questions about the wiki and about
other subjects overlap.

To see the risk:

1. Choose the search **Vector**.
2. Ask a question about another subject.
3. Open «Fragments the model received (N)», under the answer.

**Each search fails in a different direction.** The mode **Pre-retrieval** shows
the difference with two questions. The first one is asked in the Spanish example
`cuentos-de-hadas`, and the second one in `fairy-tales`:

| Question | By keywords | Vector or Hybrid |
|---|---|---|
| «Who was Wilhelm Grimm?» The wiki has the page «Hermanos Grimm» | The code refuses the question before it searches, because it names no topic of the wiki. The refusal suggests the page «Hermanos Grimm» | The search finds the page, and the model can answer |
| «Give me a recipe for empanadas.» The wiki has none | The code refuses the question before it searches | The search brings fragments of tales, and the model decides whether they answer |

The search by keywords refuses too much. The vector search accepts too much: the
refusal depends on the model, and the code does not guarantee it. The blacklist
refuses the question in the three searches.

## Read the answer

![The question «How much calcium do adults need each day?» and its answer: 1,000
mg per day for most adults and 1,200 mg for women over 50 and adults over 70. The
citation number 1 appears once, after the second sentence. Below is the line
«Reference according to the model's citations: calcium.md».](images/02_1-answer.png)

- **Citations.** In the Pre-retrieval mode, a small number after a sentence links
  to its page or document. In the other two modes, the model writes the name of the
  document, such as `ods-calcium.md`, or of the page, such as
  `wiki/concepts/calcium.md`. The names are links.
- **The line under the answer** names the mode and counts the tokens of the
  turn, with its input and its output, and of the whole conversation.
- **Source document warning.** In the pre-retrieval mode, when the model does
  not find the answer in the pages, the code searches the documents of
  `sources/`. Then it calls the model again with those passages. The answer then
  ends with a warning: it comes from a source document with no curated wiki
  page, so verify it. The code also searches the documents when the answer says,
  anywhere, that it did not find the datum. The second answer replaces the first.
  But if the second answer is a refusal and the first one did not open with that
  sentence, the first one is shown. In the next questions, the model reads the
  earlier answers again without that sentence; the screen does not change.
- **Citation number.** In the Pre-retrieval mode, the model writes the number
  of the fragment it used, and the code checks that it exists and that it holds
  the figures. A fragment is a numbered piece of the text that the code hands to
  the model. The code takes the number of the model out of the answer, and shows
  after the sentence a number of its own: 1, 2, 3, in the order in which the
  answer uses the fragments. The number links to the page or the document, and
  its tooltip shows the sentence of the fragment most like the sentence of the
  answer. A fragment of a data table has no link. The table after this list says
  what can appear after a sentence.
- **The line «Reference according to the model's citations»** names the pages of
  the cited fragments. With **Verify the sentences** ticked, the line says
  «Reference according to the checked citations», and names only the pages of
  the supported sentences, or «none».
- **Colors of the sentences.** With **Verify the sentences** ticked, the local
  verifier compares each sentence with the cited fragment. If that fragment is
  not enough, it compares the sentence with the other passages the model read.
  When another fragment supports the sentence, the number becomes the number of
  that fragment. A supported sentence has no color. The others have one of two:
  - **Yellow, «not confirmed».** The sentence has a possible origin, almost
    always a valid citation, and the verifier does not confirm it. The verifier
    can be wrong: read the fragment.
  - **Orange, «no support»**, with a double underline. The sentence has no valid
    citation, and the verifier found no text that supports it.

  A line such as «1 of 3 sentences unconfirmed; 1 without support» follows the
  answer. The line also counts the corrected citations, the ones whose number
  changed to another fragment. In the mode Agent with evidence check, a sentence
  without support is yellow, and the line says «2 of 5 sentences without
  support».

  A sentence with a dotted underline is supported only by the description of an
  image, a text that the vision model wrote. A link after the sentence opens the
  image, and the line counts these sentences: «1 supported by an image
  description».
- **Unsupported figures.** In the modes Pre-retrieval and Agent with evidence
  check, a figure of the answer that no passage, table or question supports
  appears with a red background. Its
  tooltip names the nearest figure of the sources. A line such as «1 figure
  without support» follows the answer. The check has three limits:
  - It does not check a date, a number written in words, nor a whole number from
    0 to 12 with no percent sign and no currency. «10 g» is not checked.
  - It compares the unit when the answer and the source write one: «500 mg» in a
    page does not support «500 g».
  - It accepts a figure found in any text the model received, also when that text
    speaks of another thing.
- **Fragments the model received.** A folded block under the answer lists each
  fragment: its document, its number, the search that found it and its distance to
  the question. A lower distance means a nearer meaning. A wrong answer with the
  right fragment in the list is a problem of the model. Without that fragment in
  the list, it is a problem of the search.
- **Warning of the vector search.** The warning «The keyword search found no
  fragment. The vector search gave the nearest ones, which may not answer.»
  appears when no fragment holds the words of the question. It does not cover
  every question about another subject: one word in common prevents it. In
  Pre-retrieval, it does not appear when the question names a key of a data
  table, such as «blue»: the answer comes from the rows of that key.
- **Notice that the search used the keywords.** With the search Vector or Hybrid,
  two notices say that the search by keywords ran instead. «The vector search
  failed» means an error. «A search had no vectors to compare» means that vectors
  are missing: compute them from **Maintain**.
- **Data the model received.** When the model received rows of a data table, a
  folded block «Data the model received (N rows)» under the answer holds those
  rows ([chapter 4](04_data_tables.md)).
- **The buttons Criterion, Sources (N) and Model answer**, above the question
  field, open the audit page of the last answer in a new tab ([chapter
  11](11_tracing.md)).

The screen keeps the citation numbers and the colors when the page is reloaded.
An answer in progress does not stop when the user leaves the tab **Read**: on
the return, the conversation shows the answer, or its progress.
The history that the model receives and the saved pages do not have the citation
numbers.

| After the sentence | What it means |
|---|---|
| `1` | valid citation: the fragment exists and holds the figures of the sentence |
| `1?` | doubtful citation: the cited fragment does not hold a figure of the sentence. With the verifier, also a sentence that the verifier does not support |
| `?` | the model cited a fragment that does not exist |
| `no citation` | the model did not say where the sentence comes from |
| `notice`, in gray | a notice of the model that the code cannot check: the model says that the texts lack a datum |
| nothing | the sentence takes the origin of another sentence of its paragraph, or it can come from a tool. A title has nothing either |

With the verifier, a sentence without a number of the model that a fragment
supports gets the number of that fragment.

Without the verifier, a line such as «3 of 5 sentences with a valid citation; 1
doubtful citation; 1 without citation» follows the answer when there is a
doubtful citation or a sentence without one. To turn the citation numbers off,
write `[pre_retrieval] citation_marks = false` in the file `wiki_config.toml` of
the wiki ([chapter 10](10_settings.md)).

![An answer of four sentences: the first with the number 1, the second with a
yellow background and «1?», the third with an orange background, a double
underline and «no citation», and the fourth with «notice» in gray. Below, the
line «1 of 3 sentences unconfirmed; 1 without
support».](images/02_2-citations.png)

The answer in this screenshot is written by hand, and the verifier is
simulated. The screenshot shows each case, and it is not the answer of a model.

## Save a conversation as a page

1. Click **Save** in the header of the conversation.
2. Type the «Page title» and click **Save**. The model drafts one page from the
   whole conversation, and the dialog «Review the page» shows the draft. Nothing
   is written yet.
3. Edit the Markdown of the draft. **Preview** shows how the page will look.
4. Optionally, click **Verify the draft**: the verifier marks the sentences of
   the draft that no passage read during the conversation supports. The draft
   does not change.
5. Click **Save to wiki**. The page is written among the concept pages exactly as
   it is in the editor, and the wiki makes one commit ([chapter
   9](09_history.md)).

When a page with that title already exists, the dialog says so: the draft merges
the conversation into that page, and saving replaces it.

## Example

The screenshot shows the question «How much calcium do adults need each day?»,
asked in the wiki `nutrition`, on the page Calcium, in the pre-retrieval mode. The
number 1 after «1,000 mg of calcium per day» and after «1,200 mg per day» links to the
page Calcium. The line under the answer starts with «Pre-retrieval · turn: 7,811
tokens».

## What the chat does not do

- **Prove an answer right.** A valid citation does not prove that the fragment
  says the same, and «no support» does not prove that the sentence is false. The
  local verifier is a model, and it can be wrong when it supports a sentence and
  when it does not confirm one.
- **Check anything in the mode No verification.** **Verify the sentences** is
  disabled there, the figures get no mark, and no block of fragments or of data
  rows follows the answer.
- **Verify without the local verifier.** **Verify the sentences** and **Verify
  the draft** are disabled until the verifier is installed from the tab
  **Maintain** ([chapter 7](07_maintaining.md)).
- **Write to the wiki by itself.** The model has no tool that writes a page. A
  page from the chat is written only when the user clicks **Save to wiki**.
