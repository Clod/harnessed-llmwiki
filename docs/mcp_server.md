# MCP server: query a wiki from Claude

*[Versión en castellano](servidor_mcp.md)* · *[Developer tutorial](mcp_tutorial.md)*

You write a report in Claude Desktop and need a figure from your wiki. Without this server
you open the web interface, ask the question and copy the answer. With this server, Claude
queries the wiki and cites the page.

MCP (Model Context Protocol) is the protocol with which an assistant such as Claude Desktop
or Claude Code calls external tools. The server is optional: LLM Wiki works in full without it.

- **Read-only.** No tool writes pages, sources or datasets.
- **No model key.** The server calls no model and needs no `LLM_*` setting. The model is the
  one of your assistant.
- **One wiki per server.** To query two wikis, add two entries to the configuration.

> **Privacy.** The server runs on your machine, but the text that Claude reads from the wiki
> reaches the provider of that model. Do not connect a wiki whose content must not leave your
> machine.

## Setup

You need LLM Wiki installed and a wiki with at least one ingested document. Use absolute
paths. On Windows, the Python of the installation is `.venv\Scripts\python.exe`.

### Claude Code

```bash
claude mcp add my-wiki -- /path/to/llmwiki/.venv/bin/python /path/to/llmwiki/scripts/mcp_server.py --wiki /path/to/my-wiki
```

### Claude Desktop

1. Open **Settings → Developer → Edit Config**. Claude Desktop opens the folder of
   `claude_desktop_config.json`.
2. Add the server to that file:

   ```json
   {
     "mcpServers": {
       "my-wiki": {
         "command": "/path/to/llmwiki/.venv/bin/python",
         "args": ["/path/to/llmwiki/scripts/mcp_server.py", "--wiki", "/path/to/my-wiki"]
       }
     }
   }
   ```
3. Quit Claude Desktop and open it again.

Then ask a question that names the wiki: «According to my wiki, what is a fixed-term deposit?».

## What the server publishes

| Tool | What it returns | When it appears |
| --- | --- | --- |
| `search_wiki_fts` | Fragments of the wiki pages that match the words | Always |
| `read_wiki_page` | A whole page | Always |
| `search_source_chunks` | Fragments of the original documents | Always |
| `query_dataset` | Rows of a data table, with their date and source | The wiki has [datasets](contracts/datasets-format.md), and no domain replaces this tool |
| Domain tools, such as `meal_totals` or `estimar_alternativas` | Results that Python code computes | `wiki_config.toml` enables the domain and its data passes the check |
| `verify_text` | Each sentence of a text, with the page that supports it or without support | The optional NLI verifier is installed |

The server also publishes each page as a resource (`wiki:///concepts/example`) and the prompt
`answer_from_wiki`, which answers a question only with the wiki and cites the pages.

## Limits

- **The instructions do not guarantee the answer.** The server asks the model to cite and to
  say when the wiki does not have the fact. Nothing checks that the model does so. The checks
  of the LLM Wiki chat do not run on the answers of an external assistant.
- **`verify_text` compares with the wiki pages only.** A sentence taken from a source document
  or from a data table can appear without support. The first call loads the verifier: it took
  8 seconds in a test with 25 pages, and the second took 3.
- **Local only.** The server talks to an assistant on the same machine. It has no remote
  access and no authentication.

## The log

When an answer is wrong, the log shows which tools the assistant called and what the server
returned. The server writes it to its error output, and the client stores it:

| Client | Log on macOS |
| --- | --- |
| Claude Code | `~/Library/Caches/claude-cli-nodejs/<project folder>/mcp-logs-my-wiki/` |
| Claude Desktop | `~/Library/Logs/Claude/mcp-server-my-wiki.log` |

```
INFO services.mcp_server: request 3: tools/call "cotizacion_dolar"
INFO services.mcp_server: request 3: ok in 3 ms, 271 characters
INFO services.mcp_server: request 4: tools/call "cotizacion_dolar"
WARNING services.mcp_server: request 4: tool error in 2 ms: "tipo must be one of Oficial, Blue, MEP, CCL, Tarjeta"
```

To see also the arguments and the first 300 characters of each result, add `--log-level DEBUG`
after the path of the wiki. `--log-level WARNING` leaves only the errors.

> **Privacy.** With `DEBUG`, the log keeps text of your wiki and of your questions. At any
> level, the message of an error can quote the rejected argument.

## Troubleshooting

`✗ … is not a wiki: it needs the folder wiki/ and the index .llmwiki/index.db`: the path of
`--wiki` is wrong, or the wiki was never opened. Open the wiki once in the web interface.
