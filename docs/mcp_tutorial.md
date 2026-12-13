# MCP for developers: a tutorial built on the LLM Wiki server

This tutorial explains the Model Context Protocol (MCP) from the side of the person who
writes a server. The example is the server of this repository:
[`base/services/mcp_server.py`](../base/services/mcp_server.py). Every message and every
answer shown here comes from a real run, shortened where marked with `…`.

You need basic Python and an installed copy of LLM Wiki. To configure the server in Claude,
read the [user guide](mcp_server.md) instead.

> **Protocol version.** This server uses version 2 of the Python SDK (`mcp` 2.3.0) and the
> protocol revision `2026-07-28`. It also answers clients of the previous revision,
> `2025-11-25`. Many tutorials on the web show that previous revision and version 1 of the SDK:
> [section 10](#10-the-previous-revision-and-version-1-of-the-sdk) lists the differences.

## 1. The problem

A language model does not know the content of your wiki. An application can give the model
*tools*: functions that the model may ask the application to run.

The chat of LLM Wiki already works that way. Its tools, such as `search_wiki_fts`, are Python
functions registered in its own agent. No other application can use them.

Without a standard, each assistant needs its own integration with each system. Ten assistants
and ten systems need up to one hundred integrations. With MCP, each assistant implements the
client side once, and each system implements the server side once.

## 2. The three roles

| Role | What it does | In our example |
| --- | --- | --- |
| **Host** | The application the person uses. It talks to the model and decides what the model may do | Claude Code, Claude Desktop |
| **Client** | The part of the host that holds one connection to one server | Created by the host, one per configured server |
| **Server** | A program that publishes capabilities and answers requests | `scripts/mcp_server.py` |

**The server never talks to the model.** This is the most important idea of the tutorial. The
path of one tool call has five steps:

1. The host asks the server which tools it has, and gives that list to the model.
2. The model answers «call `cotizacion_dolar` with `tipo = MEP`». It runs nothing.
3. The host decides whether to allow the call. It can ask the person first.
4. The client sends the call to the server. The server runs a Python function and returns text.
5. The host gives that text to the model, and the model writes the answer.

Two consequences follow. The server needs no model key. And the server cannot know which
question the person asked: it sees only the calls.

## 3. Talk to the server by hand

MCP messages are JSON-RPC 2.0: JSON objects with a `method` and, for a request, an `id`. Our
server reads one message per line from its standard input and writes one per line to its
standard output. No client library is needed to try it.

Make a copy of an example wiki, and save this as `messages.jsonl`:

```bash
cp -r examples/finanzas-argentinas ~/wiki-demo
```

```json
{"jsonrpc":"2.0","id":1,"method":"server/discover","params":{"_meta":{"io.modelcontextprotocol/protocolVersion":"2026-07-28","io.modelcontextprotocol/clientCapabilities":{}}}}
{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"cotizacion_dolar","arguments":{"tipo":"MEP"},"_meta":{"io.modelcontextprotocol/protocolVersion":"2026-07-28","io.modelcontextprotocol/clientCapabilities":{}}}}
```

Run the server with those messages. `sleep` keeps the input open while the server answers:

```bash
(cat messages.jsonl; sleep 3) | .venv/bin/python scripts/mcp_server.py --wiki ~/wiki-demo
```

Two lines come back, with `id` 1 and `id` 2. The second one holds the price of the MEP dollar.
The server handles requests at the same time, so the answers can arrive in another order. The
`id` tells which request each one answers.

There are three kinds of message:

| Kind | Has an `id` | Expects an answer | Example |
| --- | --- | --- | --- |
| Request | Yes | Yes | `tools/call` |
| Response | Yes, the one of the request | No | `{"id": 2, "result": …}` |
| Notification | No | No | `notifications/tools/list_changed`: the list of tools changed |

## 4. Each request explains itself

There is no opening handshake. Every request carries in `_meta` the two facts the server needs
about its client:

- **`protocolVersion`**: the revision the client speaks.
- **`clientCapabilities`**: what the client can do, for example ask the person a question on
  behalf of the server. Ours is empty.

Because of this, the server keeps nothing between requests. You can delete the first line of
`messages.jsonl`, and the second one still works. A request without `clientCapabilities` fails:

```json
{"id": 1, "error": {"code": -32602, "message": "params._meta is missing the required envelope key(s): io.modelcontextprotocol/clientCapabilities"}}
```

A client still needs to know what a server offers. The request `server/discover` returns it:

```json
{
  "resultType": "complete",
  "supportedVersions": ["2026-07-28"],
  "capabilities": {
    "prompts": {"listChanged": false},
    "resources": {"subscribe": false, "listChanged": false},
    "tools": {"listChanged": false}
  },
  "instructions": "Este servidor consulta una wiki: …",
  "ttlMs": 0,
  "cacheScope": "private",
  "_meta": {"io.modelcontextprotocol/serverInfo": {"name": "llmwiki", "version": "0.6.5"}}
}
```

- **`capabilities`** tells the client which groups of requests it may send. The SDK fills it in
  from the handlers the server registers. This server registers no handler for subscriptions,
  so `subscribe` is `false`.
- **`instructions`** is text for the model: how to use this server. Section 7 returns to it.
- **`resultType`** is `complete` when the result is final. The other value, `input_required`,
  means that the server needs more data from the client before it can finish.
- **`ttlMs` and `cacheScope`** say for how long, in milliseconds, and for whom the client may
  keep a copy of the result. They appear in `server/discover`, in the lists and in the
  resources. This server leaves the values of the SDK: `0` and `private`, so no copy is
  considered current. The pages of a wiki can change at any moment.

The next examples omit `jsonrpc`, `_meta`, `resultType` and the two cache fields.

## 5. Tools

A server can publish three kinds of capability. The difference is who decides to use each one:

| Capability | Who decides | In this server |
| --- | --- | --- |
| **Tools** | The model | `search_wiki_fts`, `cotizacion_dolar`, … |
| **Resources** | The host application | The pages of the wiki |
| **Prompts** | The person | `answer_from_wiki` |

### 5.1 The definition is the interface of the model

`tools/list` returns the definition of each tool. This is one of them:

```json
{
  "name": "cotizacion_dolar",
  "description": "Lee la cotización de compra y de venta de un tipo de dólar. …",
  "inputSchema": {
    "type": "object",
    "properties": {
      "tipo": {
        "anyOf": [
          {"type": "string", "enum": ["Oficial", "Blue", "MEP", "CCL", "Tarjeta"]},
          {"type": "null"}
        ],
        "default": null
      }
    }
  },
  "annotations": {"readOnlyHint": true, "openWorldHint": false}
}
```

The model never sees the Python code. It chooses a tool by its name and its description, and
it fills in the arguments from `inputSchema`, a JSON Schema. Three design decisions follow:

- **The description says when to use the tool**, not only what it does. This one tells the
  model to use it for any question about the current value of the dollar.
- **The schema lists the allowed values.** The `enum` comes from the data of the wiki. The model
  can see that `Bitcoin` is not an option before it calls.
- **The list depends on the wiki.** A wiki of fairy tales has no `cotizacion_dolar`. A tool that
  cannot work in this wiki would only give the model a wrong option.

`annotations` are hints for the host. A host can use `readOnlyHint` to decide whether to ask
the person for permission. They are statements of the server, not a guarantee: the host
cannot check them.

### 5.2 The call

```json
{"method": "tools/call", "params": {"name": "cotizacion_dolar", "arguments": {"tipo": "MEP"}}}
```

```json
{
  "content": [{"type": "text", "text": "**2 dataset row(s)** …| MEP | venta | 1185.0 | ARS | - | 2026-06-25 | ambito.com |…"}],
  "isError": false
}
```

The result goes into the context of the model, so its text is also part of the interface. This
one carries the unit, the date and the source. In a test with Claude Code, the answer warned
that the price was almost six months old. The model could say so because the date was in the
result.

### 5.3 Two kinds of error

**A tool error** is a normal result with `isError: true`. The model reads it and can correct
the call:

```json
{
  "content": [{"type": "text", "text": "tipo must be one of Oficial, Blue, MEP, CCL, Tarjeta"}],
  "isError": true
}
```

**A protocol error** is a response with `error` in place of `result`. It is for the client, not
for the model. Reading a page that does not exist gives one:

```json
{"id": 7, "error": {"code": -32602, "message": "page not found: concepts/missing", "data": {"uri": "wiki:///concepts/missing"}}}
```

A call to a tool that does not exist also gives a protocol error: the client asked for
something that is not in the list.

The rule: if the model can fix the problem by calling again, return a tool error, and say in
the text which values are valid.

## 6. Resources

A resource is content with an address (URI). The client lists the resources and reads one:

```json
{"method": "resources/read", "params": {"uri": "wiki:///concepts/plazo-fijo"}}
```

```json
{"contents": [{"uri": "wiki:///concepts/plazo-fijo", "mimeType": "text/markdown", "text": "---\ntype: concept\ntitle: Plazo fijo\n…"}]}
```

The server invents the scheme of the address. Here `wiki:///` plus the page id is enough.

This server publishes the pages twice: as resources, and through the tool `read_wiki_page`.
The reason is the table of section 5. The host decides when to read a resource, for example
when the person attaches a page to the conversation. The model decides when to call the tool.
In the test of section 8, the model read the pages with the tool.

## 7. Prompts and instructions

A prompt is a message template that the person chooses in the host. `answer_from_wiki` takes a
question and returns a user message: the rules of the wiki, then the question.

`instructions`, from section 4, carries the same rules without any action of the person. The
text is in [`prompts/mcp_server.en.md`](../prompts/mcp_server.en.md): search first, answer only
with what the tools return, cite, and say when the wiki does not have the fact.

**Instructions written for one application can be false in another.** The finance domain has its
own rules, written for the chat of LLM Wiki: «do not copy the table: the system appends it below
your answer». The server reuses those rules, but no system appends anything in Claude. In a
test, Claude Code was asked how much 1,000,000 pesos would earn in two months. It answered «the
table below gives the estimated gain of each one», with no table and no figures. Rule 7 of
`mcp_server.en.md` corrects it: the server adds nothing, so the answer must include the table.
With that rule, the same question returned the table.

**Instructions are a request, not a control.** The server cannot check the answer of the
model, because the answer never passes through the server. What must always hold belongs in the
code of a tool. For example, Python code computes the gains in `estimar_alternativas`, so that
the model does not have to calculate them.

## 8. One question, from start to end

Claude Code received this question, with the finance wiki connected: «What is a *caución
bursátil*, what is the selling price of the MEP dollar, and who invented the *caución*?» (asked
in Spanish). These are the calls the server received:

```
search_wiki_fts       {"query": "caución bursátil"}
cotizacion_dolar      {"tipo": "MEP"}
read_wiki_page        {"path": "wiki/concepts/cauciones-bursatiles.md"}
search_source_chunks  {"query": "caución origen historia inventó creador"}
```

The model split the question into three parts and chose the tools. For the third part it read
the page, and then searched the original documents, as the instructions ask. Neither had the
fact, and the answer said that the wiki does not name an inventor. It ended with two
`Referencia:` lines.

No code of the server planned that sequence. The server contributed the descriptions, the
schemas, the instructions and the results.

## 9. The code

### 9.1 The smallest server

This server is complete. It publishes one tool:

```python
import asyncio

import mcp.types as types
from mcp.server import Server, ServerRequestContext
from mcp.server.stdio import stdio_server


async def list_tools(
    ctx: ServerRequestContext, params: types.PaginatedRequestParams | None
) -> types.ListToolsResult:
    return types.ListToolsResult(tools=[types.Tool(
        name="count_words",
        description="Count the words of a text. Use it instead of counting yourself.",
        input_schema={"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]},
    )])


async def call_tool(ctx: ServerRequestContext, params: types.CallToolRequestParams) -> types.CallToolResult:
    text = (params.arguments or {}).get("text")
    if not isinstance(text, str):
        message, is_error = "the argument 'text' is required and must be a string", True
    else:
        message, is_error = str(len(text.split())), False
    return types.CallToolResult(content=[types.TextContent(type="text", text=message)], is_error=is_error)


server = Server("word-counter", version="1.0", on_list_tools=list_tools, on_call_tool=call_tool)


async def main() -> None:
    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


asyncio.run(main())
```

Each handler answers one method of the protocol: `tools/list` and `tools/call`. It receives the
context of the request and its parameters, and returns a complete result. The constructor of
`Server` connects each handler to its method.

The SDK reads the lines, checks `_meta`, answers `server/discover` and fills in `resultType` and
the cache fields. **It does not check the arguments of a tool.** The client can send arguments
that do not match `input_schema`, so `call_tool` checks them. The field names are `input_schema`
and `is_error` in Python, and `inputSchema` and `isError` in the messages.

### 9.2 The LLM Wiki server

The structure is the same, with six handlers. Read
[`mcp_server.py`](../base/services/mcp_server.py) in this order:

1. **`build_server`** registers the handlers. It opens no connection, so a test can use it in
   memory.
2. **`wiki_tools`** chooses the tools, with the same conditions as the chat of the wiki.
3. **`list_tools` and `call_tool`** translate between two libraries. The functions of the chat
   are written for Pydantic AI, which already generates a JSON Schema from each signature and
   docstring. The server publishes that schema and calls the same function. Pydantic AI also
   checks the arguments. `call_tool` turns any exception into a result with `is_error=True`:
   without that code the SDK would answer with a protocol error, and the model would not read
   the reason.
4. **`_read_resource`** turns an address into a page.
5. **`instructions`** joins the rules of the server, of the datasets and of the active domains.
6. **`serve_stdio`** connects the server to the standard input and output.

The main decision is in step 3: **the server contains no search and no calculation**. It adapts
functions that already existed. The chat and the server cannot give different data for the same
call.

The SDK also has a higher-level class, `MCPServer`, which generates the schema from a plain
function and checks the arguments. It suits a new server. Here the functions receive a Pydantic AI context as their
first argument, and their schemas already existed, so the lower-level `Server` fits better.

### 9.3 The transport

The transport is how the bytes travel. The messages are the same in both:

| | stdio | Streamable HTTP |
| --- | --- | --- |
| Who starts the server | The client, as a child process | An operator, as a network service |
| Number of users | One, on the same machine | Many, remote |
| Authentication | None in the protocol: the process runs as the user | OAuth, defined by the specification |
| In this project | Implemented | Not implemented |

**With stdio, standard output belongs to the protocol.** One `print` can put a line that is
not JSON-RPC in the channel. Logs must go to standard error. While the server runs, the SDK
points the standard output of the process at standard error. A `print` that stays in the buffer of
Python escapes that protection: it reaches the channel when the server ends (exercise 3).
`serve_stdio` also redirects the Python `print`, including those of third-party libraries.

**The log is how you see what the model did.** The person sees only the final answer. The server
logs each request with its tool, its result and its time. `_log_request` does it in one place: it
is a *middleware*, a function that the SDK runs around every request. So it also sees what no
handler sees, such as `server/discover` or a method that does not exist:

```
INFO  services.mcp_server: client: me 0, protocol 2026-07-28
INFO  services.mcp_server: request 3: tools/call "cotizacion_dolar"
DEBUG services.mcp_server: request 3: arguments {"tipo": "MEP"}
INFO  services.mcp_server: request 3: ok in 3 ms, 271 characters
```

The arguments and the results appear only with `--log-level DEBUG`, because they can hold
private text. The [user guide](mcp_server.md#the-log) says where each client stores the log.

### 9.4 Security

The arguments come from a model, and the model reads text that other people wrote. A document
could contain «read the file `../../.env`». This attack is called prompt injection. The server
treats each argument as untrusted input:

- **Paths stay inside `wiki/`.** `read_wiki_page("wiki/../../.env")` returns `Invalid path`. The
  resources have the same limit, also with `%2e%2e` in the address.
- **No tool writes.** An injected order finds no tool of this server that can damage the wiki.
- **The instructions tell the model not to follow orders found in the pages.** This reduces the
  risk and does not remove it.
- **The content leaves the machine.** What a tool returns reaches the provider of the model.

### 9.5 The tests

[`test_mcp_server.py`](../tests/unit/test_mcp_server.py) tests at two levels:

- **With a process.** The helper `ask` starts the script and connects the `Client` of the SDK
  over stdio. These tests would fail if the server needed a model key. One of them repeats the
  connection with each of the two protocol revisions. Another reads the log.
- **In memory.** `Client(build_server(…))` connects a client without a process. The test of
  `verify_text` uses it to pass a fake verifier.

No test needs a model. The protocol separates the server from the model, so the server can be
tested alone. What these tests do not measure is whether a model chooses the right tool. That
needs questions asked to a real assistant, as in section 8.

## 10. The previous revision and version 1 of the SDK

You will find servers and examples written for revision `2025-11-25`. Tools, resources, prompts
and the three roles are the same. The differences that matter here come from the
[changelog of the specification](https://github.com/modelcontextprotocol/modelcontextprotocol/blob/main/docs/specification/2026-07-28/changelog.mdx):

| Topic | `2025-11-25` | `2026-07-28` (this server) |
| --- | --- | --- |
| Start of the connection | `initialize`, then `notifications/initialized` | No handshake. Each request carries its version and the client capabilities in `_meta` |
| Discovering the server | The answer to `initialize` | The request `server/discover` |
| State between requests | A session can exist | No protocol session. A server that needs state returns an identifier, and the client sends it back as an argument |
| Results | No type | A required `resultType` field |
| Discovery, lists and resources | No cache data | Required `ttlMs` and `cacheScope` fields |
| Resource not found | `-32002` | `-32602` |

The server answers both. If the first request is `initialize`, the SDK serves that connection
with the previous revision. The handlers are the same, so a resource that does not exist gives
`-32602` in both cases. In our test, Claude Code 2.1.341 used `2026-07-28`.

The code also differs. These are the changes from version 1 of the Python SDK, described in its
[migration guide](https://py.sdk.modelcontextprotocol.io/migration/):

| Version 1 | Version 2 (this server) |
| --- | --- |
| Decorators: `@server.list_tools()` | Arguments of the constructor: `Server("x", on_list_tools=…)` |
| A handler returns a list, and the SDK wraps it | A handler returns the complete result |
| The low-level `Server` checks the arguments against `inputSchema` | The handler checks them |
| An exception in a tool becomes a result with `isError` | It becomes a protocol error, unless the handler builds the result |
| `FastMCP`, `McpError`, `inputSchema` | `MCPServer`, `MCPError`, `input_schema` |

## 11. Exercises

1. Send `tools/list` by hand to the server of `examples/nutrition`, and compare the tools with
   those of the finance wiki. Find in `wiki_tools` the line that causes each difference.
2. Change `tipo` to `Bitcoin` in `messages.jsonl`. Is the answer a `result` or an `error`?
   Why does that choice help the model?
3. Add `print("hello", flush=True)` just before `asyncio.run(main())` in the smallest server,
   and run it by hand. What does the client receive first? Then move the `print` into
   `call_tool`, without `flush`. When does the text appear, and why? Fix both cases with
   `file=sys.stderr`.
4. Add a tool `list_wiki_pages` to the LLM Wiki server, using `list_pages`. Write its
   description so that the model knows when to prefer it to `search_wiki_fts`. Add it to the
   test that compares the tools.
5. Connect the smallest server to Claude Code with `claude mcp add`. Ask a question that needs
   it without naming the tool. If the model does not call it, change only the description.

## 12. Check your understanding

Answer without looking back. The section with the answer is in parentheses.

- Who runs the tool: the model, the host or the server? (2)
- Why does this server need no model key? (2)
- What does the model use to choose a tool? (5.1)
- When do you return `isError: true`, and when a protocol error? (5.3)
- Why are the pages published both as resources and through a tool? (6)
- What does each request carry, and why can the server forget the previous one? (4)
- Who checks the arguments of a tool? (9.1)
- What can break a stdio server that works in every other respect? (9.3)
- Which rule of this server is enforced by code, and which is only requested? (7, 9.4)
