# Answers API: connect a chatbot to a wiki

*[Versión en castellano](servidor_api.md)*

A company has a chatbot and wants it to answer with the content of a wiki. The web interface
gives the checked answer as HTML for its own screen, so the chatbot cannot ask for it. With
this server, the chatbot sends a question over HTTP and receives the answer as JSON, with its
sources.

The answer is the one of the chat mode **Pre-retrieval**: the code searches the wiki before
the model answers, and it can refuse the question.

- **A separate process.** The server has two routes and none of the web interface. The web
  interface has no sign-in, and publishing its port would expose the editing of the wiki.
- **A key is required**, also on the same machine.
- **One wiki per server.** A second wiki needs a second server on another port.
- **No route writes pages, sources or datasets.**

> **The connection is not encrypted.** The server speaks HTTP. To reach it from another
> machine, put a proxy with HTTPS in front of it, or use a private network such as a VPN.

## Setup

You need LLM Wiki installed, a wiki with at least one ingested document, and the model of
the chat (`LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`, in `.env` or in the environment).

```bash
export LLMWIKI_API_KEY=$(openssl rand -hex 32)
echo $LLMWIKI_API_KEY
uv run --group web python scripts/api_server.py --wiki /path/to/my-wiki
```

The server keeps running until you press Ctrl+C.

| Setting | What it does | Default |
| --- | --- | --- |
| `--wiki` | The wiki folder | Required |
| `--host` | The address where the server listens | `127.0.0.1`, only this machine |
| `--port` | The port | `8767` |
| `--log-level` | `DEBUG`, `INFO`, `WARNING` or `ERROR` | `INFO` |
| `LLMWIKI_API_KEY` | The key that each request carries | Required: without it the server does not start |
| `LLMWIKI_API_RATE` | Questions accepted per minute, an integer greater than 0 | `60` |

`LLMWIKI_API_KEY` and `LLMWIKI_API_RATE` are read from the environment of the process, and
not from `.env`.

## Ask a question

```bash
curl http://127.0.0.1:8767/v1/answers \
  -H "Authorization: Bearer $LLMWIKI_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"question": "What is a fixed-term deposit?"}'
```

An example of the response:

```json
{
  "conversation_id": "3f1c9a0e5b7d4c2a9e8f6d5c4b3a2910",
  "answer": "A fixed-term deposit is …",
  "refusal": null,
  "sources": {"determined": true, "pages": [{"id": "concepts/fixed-term-deposit", "title": "Fixed-term deposit"}]},
  "unsupported_figures": [],
  "tokens": {"input": 2140, "output": 96}
}
```

For a follow-up question, send the `conversation_id` of the response:

```bash
-d '{"question": "And its risk?", "conversation_id": "3f1c9a0e5b7d4c2a9e8f6d5c4b3a2910"}'
```

`GET /v1/health` asks for no key, and answers `{"status": "ok"}` when the server runs. It
does not call the model.

## What the chatbot does with the answer

1. It sends the question of the user to the API, without changes.
2. If `refusal` is `null`, it shows `answer`. It must not rewrite that text with another model:
   the checks do not cover the new text.
3. If `refusal` has a cause, it shows its own message or `answer`, and it can hand the question
   to a person.
4. If `unsupported_figures` has a figure, it adds a warning or hands the question to a person.
5. It keeps `conversation_id` for the next question of the same user.

## Fields of the request

| Field | Type | Meaning |
| --- | --- | --- |
| `question` | string | Required. Not blank, and at most 4,000 characters |
| `conversation_id` | string or null | The conversation to continue. Without it, the server creates one |

Any other field is rejected.

## Fields of the response

| Field | Meaning |
| --- | --- |
| `conversation_id` | The conversation of the answer |
| `answer` | The text to show to the user, in Markdown, in the language of the wiki. It does not have the file names and the links of the wiki, which the web interface shows: the pages are in `sources`. It keeps the external sources, such as `Source: bcra.gob.ar`, and the warnings. The text of a refusal and of a warning does not name the wiki, and differs from the one that the web interface shows |
| `refusal` | `null` for an answer. For a refusal, `{"cause": …, "suggestions": […]}`: one of the causes below, and the titles of the pages that the wiki suggests, which can be none |
| `sources.determined` | `true`: the pages are the ones that the citation marks of the model name. `false`: they are the pages that the model received, and which of them the answer used is not known. In both cases, the list also has the data files of the tools that the model called |
| `sources.pages` | `id` and `title` of each page. A wiki page has its page id, such as `concepts/example`. A source document has its file name, and a dataset has `datasets/<name>.md`. A refusal has none |
| `unsupported_figures` | The figures of the text of the model that the code found in no passage that the model read in the conversation and in no question of it. The answer is marked and not blocked |
| `tokens` | `input` and `output`, summed over the model calls of the question |

| Cause of a refusal | When |
| --- | --- |
| `blacklist` | The question names a term that the wiki forbids. The model is not called |
| `not_in_roster` | The question names no topic of the wiki |
| `nothing_found` | The question names a topic of the wiki, and the search found no text for it |
| `unsupported` | The answer made from a source document did not share enough words with it |
| `ungrounded` | A question about data, and no data tool returned a result |
| `model` | The model said that the text it received does not have the answer |

## Errors

Every error has this form:

```json
{"error": {"code": "conversation_busy", "message": "That conversation has a question in progress."}}
```

| Status | `code` | When |
| --- | --- | --- |
| 401 | `unauthorized` | The request has no key, or another key |
| 404 | `conversation_not_found` | The server has no conversation with that id |
| 404 | `not_found` | The server has no such route |
| 405 | `method_not_allowed` | The route does not accept that method |
| 409 | `conversation_busy` | The conversation has a question in progress |
| 422 | `invalid_request` | The body is not valid. The message does not repeat the question |
| 429 | `rate_limited` | Over the limit of questions per minute. The header `Retry-After` says the seconds to wait |
| 500 | `internal_error` | The server failed for a reason that is not the model |
| 502 | `model_error` | The call to the model failed |
| 503 | `model_not_configured` | The server has no model setting |

A request with a body of invalid encoding receives 400 with `invalid_request`.

## Limits

- **The conversations are in memory.** A restart loses them. The server keeps 1,000, and drops
  the one unused for the longest time, never one with a question in progress.
- **A question that fails is not kept** in its conversation. When the client disconnects
  before the answer, the server cancels the question and does not keep it.
- **One key, and one limit for all.** The server has no users and no permissions per page.
  Whoever has the key can ask about the whole wiki. Each question with the right key counts
  for the limit, also one that ends in 404, 409 or 422.
- **No sentence verification and no streaming.** The answer arrives whole.
- **The model can name the wiki or its tools.** The API asks it to answer without naming them
  (`prompts/client_answer.en.md`): when a datum is missing, the model writes "I have no
  information about the current rate". No check verifies that it does what the API asks.
- **An answer with calculations can have a table** in Markdown.
- **A change in `wiki_config.toml` needs a restart.** A change in `datasets/` is seen at the
  next question, as in the web interface. The search mode (`[vectors] search`) is read at each
  question. When the vectors cannot be used, the server searches by words.

## The log

The server writes the log to its error output: the route, the status and the time of each
request, and the tokens of each answer. The log at `INFO` has no question, no answer and no
key, with one exception: when a search of the wiki fails, the warning of that search quotes
the question. For a failed question it has the type of the error, and for an
error that is not of the model also the place in the code. `--log-level DEBUG` adds the whole traceback.

The traces are a separate file, and are off by default. With `WIKI_TRACE=1` in the
environment, the server writes each step of each question to `.llmwiki/traces/spans.jsonl`,
in the folder of the wiki. That file holds the text of the question and of the answer.

> **Privacy.** The text of the wiki and the question reach the provider of the model. With
> `DEBUG`, the log can keep text of the wiki and of the questions.

## Troubleshooting

`✗ the API needs a key, also on this machine: set LLMWIKI_API_KEY`: define that variable in
the terminal that starts the server.

`✗ … is not a wiki: it needs the folder wiki/ and the index .llmwiki/index.db`: the path of
`--wiki` is wrong, or the wiki was never opened. Open the wiki once in the web interface.

`502 model_error`: see the log of the server. `ModelConnectionError, caused by
ConnectionRefusedError` means that nothing listens on the address of `LLM_BASE_URL`.
