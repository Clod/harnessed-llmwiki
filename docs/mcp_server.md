# MCP server: query a wiki from Claude

*[Versión en castellano](servidor_mcp.md)*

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

## Use it from another machine

The wiki is on your desktop computer, and you work on a notebook. With `--http`, the server runs
where the wiki is, and Claude Code connects to it. The server keeps running until you press
Ctrl+C.

1. On the machine of the wiki, choose a token and start the server:

   ```bash
   export LLMWIKI_MCP_TOKEN=$(openssl rand -hex 16)
   echo $LLMWIKI_MCP_TOKEN
   /path/to/llmwiki/.venv/bin/python /path/to/llmwiki/scripts/mcp_server.py --wiki /path/to/my-wiki --http
   ```
2. On the notebook, open an SSH tunnel, which encrypts the traffic:

   ```bash
   ssh -N -L 8766:127.0.0.1:8766 user@desktop
   ```
3. On the notebook, in another terminal, add the server with the token of step 1:

   ```bash
   claude mcp add --transport http my-wiki http://127.0.0.1:8766/mcp --header "Authorization: Bearer <token>"
   ```

| Option | What it does | Default |
| --- | --- | --- |
| `--http` | Serves over HTTP, in the path `/mcp` | stdio |
| `--host` | The address where the server listens | `127.0.0.1`, only this machine |
| `--port` | The port | `8766` |
| `--auth-server` | The authorization server that the rejection of a request announces | None |

- **The token is the only access control.** Whoever has it reads the whole wiki and its source
  documents. Without `LLMWIKI_MCP_TOKEN`, the server only listens on its own machine.
- **HTTP does not encrypt.** With `--host`, the server can listen on the address of a private
  network, such as a VPN. On another network, the token and the pages can be read in transit.
- **`--auth-server` announces, and does not validate.** It exists to show the authorization
  step of the protocol. The server accepts only the fixed token, and not the ones that the
  announced server issues.

## What the server publishes

| Tool | What it returns | When it appears |
| --- | --- | --- |
| `search_wiki_fts` | Fragments of the wiki pages that match the words, or the nearest by meaning when the wiki sets `[vectors] search` | Always |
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
- **No sign-in.** Over HTTP, the server checks a fixed token. It has no users, and no
  permissions per page. It does not work behind a proxy on the same machine that keeps the
  original `Host` header: the answer is `421`.

## The log

When an answer is wrong, the log shows which tools the assistant called and what the server
returned. The server writes it to its error output. Over HTTP it appears in the terminal of the
server. Over stdio the client stores it:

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

`ModuleNotFoundError: No module named 'domain'`: the code was updated, for example with
`git pull`, and the virtual environment `.venv` was not. The client runs the Python of `.venv`
directly, and that does not update it. In the folder of LLM Wiki, run this command once, and
then restart the client:

```bash
uv run --group web python --version
```

If you installed with `quickstart.py`, run `quickstart.py` again instead. Do not use `uv sync`
for this: it removes the optional packages, such as the ones of the verifier.

`✗ … is not a wiki: it needs the folder wiki/ and the index .llmwiki/index.db`: the path of
`--wiki` is wrong, or the wiki was never opened. Open the wiki once in the web interface.

`✗ the address … is open to the network and needs a token: set LLMWIKI_MCP_TOKEN`: set that
variable in the terminal that starts the server, or remove `--host`.

`rejected a request with a wrong token`, in the log of the server: the token of the client is
not the one of `LLMWIKI_MCP_TOKEN`.
