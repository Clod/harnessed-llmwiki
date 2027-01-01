# 10. Settings

A user installs the application and wants to ask a first question. The chat
needs a model, and the installer sets none. Later, the user wants a cheaper model
for the chat and a stronger one for writing pages, or wants the verifier to
mark fewer sentences. Without the tab **Settings**, each change means editing
`.env` or `wiki_config.toml` by hand and restarting the application. The tab
**Settings** edits both files, tests a model before saving it, and applies each
change from the next question.

![The tab Settings: the block «Models .env», saved in /tmp/llmwiki-manual/.env,
with the reading model (Endpoint URL, API key and Model, then the buttons Test,
? and Save) and the ingestion model below it.](images/10_1-settings.png)

## The models

The block «Models» edits three models. The three are the same for every wiki,
and the block saves them in `.env`.

- **Reading model**: the model of the chat.
- **Ingestion model**: the model that writes the pages of the wiki. An empty
  field uses the value of the reading model.
- **Vision model**: the model that describes the images of the documents, and
  reads the scanned PDFs when the OCR engine is the vision model. It must accept
  images. An empty field uses the value of the ingestion model. The selector
  **OCR engine** belongs to this group.

Each model has three fields: **Endpoint URL**, the address of an
OpenAI-compatible service; **API key**; and **Model**, the name of the model at
that service.

A model that runs on this computer, such as the ones of Ollama or LM Studio, does
not need an API key: leave the field empty. The application knows it by the
address, `localhost` or `127.0.0.1`. A model on another computer of the network
needs some text in the field, even when its server ignores the key.

## Set a model

1. Open the tab **Settings**.
2. Fill in **Endpoint URL**, **API key** and **Model** of the group.
3. Click **Test**. The test runs a few real tasks with the values of the
   fields, and writes nothing. **?** explains what the test checks.
4. Click **Save**. When the values were not tested, or their last test failed,
   the tab asks first, and **Save anyway** saves them.

The page never shows a saved key. An empty key field keeps the saved key.

The test of the reading model asks three questions on a small wiki of two
pages. The model must answer from a page and cite it, and decline when no page
has the answer. The model must also search the wiki with the tools. The test of
the ingestion model ingests a short document and checks the pages it writes.
The test of the vision model sends one scanned page: the model must read its
data and describe it as an image. Passing a test is necessary, not sufficient:
a model gives different results in two runs.

## The settings of the wiki

Below the models, the tab shows the settings of the open wiki, from its file
`wiki_config.toml`. Each setting shows its value, its default and a line of
help.

| Section | Setting | What it changes | Default |
|---|---|---|---|
| `[wiki]` | Content language | the language of the pages. Read only: the search index keeps the words reduced to their stems in that language | the language chosen when the wiki was created |
| `[assistant]` | System prompt | the instructions the chat model receives. **Restore the default** fills the field with the default text | a general prompt |
| `[assistant]` | Suggested prompts | the example questions of an empty conversation, one per line. The chat shows the first four | four general questions |
| `[pre_retrieval]` | Minimum coverage | from 0 to 1: the fraction of the words of an answer that must appear in the passage it came from | 0.2 |
| `[pre_retrieval]` | Condense the question | a follow-up that names no topic, such as «and for women?», is rewritten by the model into a question that stands alone | yes |
| `[pre_retrieval]` | Fragments of the pages, Fragments of the documents | how many fragments the model receives, at most, in the Pre-retrieval mode: from 1 to 20. More fragments take more tokens. In the agent mode, the model chooses the number | 6 and 4 |
| `[vectors]` | Compute the vectors | whether each operation that writes pages or documents ends by computing the vectors of the new fragments ([chapter 7](07_maintaining.md#the-vector-search)) | no |
| `[vectors]` | Initial search | the search the chat starts with, and the one of the MCP server | By keywords |
| `[verify]` | Threshold | from 0 to 1: how sure the verifier must be that a passage supports a sentence. A higher threshold marks more sentences. The default is a starting value, not a measured one. No one has compared the marks of the verifier with the marks of a person on the same sentences | 0.5 |
| `[verify]` | Candidates | how many passages the verifier compares with each sentence of a page | 5 |
| `[verify]` | Figure tolerance | from 0 to 1: how far a rounded figure of an answer may be from the figure of the data before it is marked | 0.05 |
| `[images]` | Ignore the images | whether the ingestion leaves out the images of the documents | yes |
| `[images]` | Describe the images | whether the vision model describes the images kept | no |
| `[images]` | Minimum side | an image with a side of fewer pixels is not described | 64 |
| `[images]` | Minimum size | an image of fewer bytes is not described | 5,000 |
| `[images]` | Maximum per source | how many images of one document the model describes, at most | 40 |
| `[conversations]` | Record the conversations of the answers API | whether the answers API saves in the folder of the wiki each question and its answer, which can hold personal data ([chapter 9](09_history.md#api-conversations)). The answers API reads it when it starts: restart it after a change | no |
| `[conversations]` | Days to keep a conversation | from 1 to 36,500: the days after its last message that a recorded conversation is kept. The answers API deletes the expired ones when it starts and once a day. With the record disabled it deletes none. Also read at the start of the answers API | 90 |

A setting that is on or off shows the box **Enabled**. The settings Minimum side
and Minimum size do not apply to an image file that is itself a document of
`sources/`.

One setting is not on the screen: the citation numbers of the answers ([chapter
2](02_asking_questions.md#read-the-answer)). They are on by default. To turn
them off, add to the file `wiki_config.toml` of the wiki:

```toml
[pre_retrieval]
citation_marks = false
```

## Change a setting of the wiki

1. Change the field.
2. Click **Save** at the end of the form. An invalid value writes nothing, and
   the form shows the error next to the field.

A save writes only the settings that changed, keeps the comments of the file,
and makes one commit of the wiki. The earlier answers do not change.

## Example

The wiki `nutrition` sets its own system prompt in `wiki_config.toml`. That
prompt tells the model how to cite a page, a data table and a document. It also
asks for a closing sentence in an answer about the amount of a nutrient: «This
information does not replace the advice of a health professional.» The answer
of [chapter 2](02_asking_questions.md) ends with that sentence.

## What the settings do not do

- **Change the language of a wiki.** The language is read only. Changing it in
  `wiki_config.toml` also needs a rebuild of the index.
- **Choose the model that computes the vectors.** It is `multilingual-e5-small` in
  every wiki.
- **Hold one model per wiki.** The models of `.env` are the same for every wiki.
- **Enable a domain package.** The tab **Tools** does that
  ([chapter 6](06_domain_packages.md)).
- **Keep the models in the history.** A save of the settings of the wiki is a
  point of the tab **History**. A save of the models writes `.env`, which is
  outside the wiki, and makes no point ([chapter 9](09_history.md)).
