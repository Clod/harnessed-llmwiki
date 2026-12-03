# 2. Asking questions

A user asks a chat model «How much calcium do adults need each day?» and gets a
figure with no source. The user cannot tell whether the figure comes from a
document or from the model. The chat of a wiki answers from the pages of the
wiki and cites the document of each statement. The chat also marks the sentences
and the figures that no document supports.

## Ask a question

The conversation is the panel at the right of the tab **Read**.

1. Open a page of the wiki in the tab **Read**. The question can be about that
   page or about the whole wiki.
2. Type the question in the field «Ask something…». Enter sends it, and
   Shift+Enter adds a line. An empty conversation also lists example questions:
   a click sends one.
3. Choose the **Mode** before sending (the next section compares the three
   modes).
4. To check each sentence of the answer, tick **Verify the sentences**.
5. Click **Send**.

The conversation keeps the earlier questions, so a second question can say «and
for women over 50?». **Clear** forgets the conversation. A new browser tab
starts a new conversation.

## The three modes

| Mode | Who searches the wiki | What the code checks |
|---|---|---|
| **Pre-retrieval** | the code searches the pages before it calls the model, and hands the pages it found to the model | the answer comes from the pages handed over |
| **Agent with evidence check** | the model searches the wiki with tools, and decides what to read | at least one tool returned evidence; otherwise the model is asked once more, and then the answer carries a warning |
| **No verification** | the model searches the wiki with tools | nothing: the answer appears as the model writes it |

Pre-retrieval is the recommended mode for questions about the pages. The agent
mode suits questions that need a calculation tool ([chapter
6](06_domain_packages.md)).

In the pre-retrieval mode, the group «Check that the pages answer the question»
adds one check of the answer:

- **No check**: the answer is shown as the model wrote it.
- **Evidence quote**: the model copies the sentence of the pages that answers
  the question, and the code looks for that sentence in the pages.
- **Judge**: a separate call to the model says whether the pages answer the
  question.

A failed check keeps the answer and shows it with a warning that names the
check. **Jev — not implemented** is disabled: it names an alternative that is not
built.

## Read the answer

![The question «How much calcium do adults need each day?» and its answer: 1,000
mg per day for most adults and 1,200 mg for women over 50 and adults over 70,
each statement followed by ods-calcium.md and
wiki/concepts/calcium.md.](images/02_1-answer.png)

- **Citations.** Each statement ends with the name of its document, such as
  `ods-calcium.md`, and the page that summarizes it, such as
  `wiki/concepts/calcium.md`. Both names are links.
- **The line under the answer** names the mode and counts the tokens of the
  turn and of the whole conversation.
- **Unsupported sentences.** With **Verify the sentences** ticked, the local
  verifier compares each sentence of the answer with the passages the model
  read. A sentence that no passage supports appears with a yellow background.
  A line such as «2 of 5 sentences without support» follows the answer.
- **Unsupported figures.** In the modes Pre-retrieval and Agent with evidence
  check, a figure of the answer that no passage, table or question supports
  appears with a red background. Its
  tooltip names the nearest figure of the sources. A line such as «1 figure
  without support» follows the answer.
- **Data the model received.** When the model received rows of a data table, a
  folded block «Data the model received (N rows)» under the answer holds those
  rows ([chapter 4](04_data_tables.md)).
- **The buttons Criterion, Sources (N) and Model answer**, above the question
  field, open the audit page of the last answer in a new tab ([chapter
  11](11_tracing.md)).

The marks do not change the stored answer: reloading the page shows the answer
without them.

## Save a conversation as a page

1. Click **Save** in the header of the conversation.
2. Type the «Page title» and click **Save**. The model drafts one page from the
   whole conversation, and the dialog «Review the page» shows the draft. Nothing
   is written yet.
3. Edit the Markdown of the draft. **Preview** shows how the page will look.
4. Optionally, click **Verify the draft**: the verifier marks the sentences of
   the draft that no passage read during the conversation supports. The draft
   does not change.
5. Click **Save to wiki**. The page is written exactly as it is in the editor,
   and the wiki makes one commit ([chapter 9](09_history.md)).

When a page with that title already exists, the dialog says so: the draft merges
the conversation into that page, and saving replaces it.

## Example

The screenshot shows the question «How much calcium do adults need each day?»,
asked in the wiki `nutrition`, on the page Calcium, in the pre-retrieval mode. «1,000 mg of calcium per day» and «1,200 mg per day» cite
`ods-calcium.md`, the fact sheet the page Calcium summarizes. The line under the
answer reads «Pre-retrieval · turn: 7,121 tokens».

## What the chat does not do

- **Prove an answer right.** For the local verifier, a sentence without a mark
  is supported by a passage. The verifier is a model, and it can be wrong. A
  sentence with a mark can still be true.
- **Check anything in the mode No verification.** **Verify the sentences** is
  disabled there, the figures get no mark, and no block of data rows follows the
  answer.
- **Verify without the local verifier.** **Verify the sentences** and **Verify
  the draft** are disabled until the verifier is installed from the tab
  **Maintain** ([chapter 7](07_maintaining.md)).
- **Write to the wiki by itself.** The model has no tool that writes a page. A
  page from the chat is written only when the user clicks **Save to wiki**.
