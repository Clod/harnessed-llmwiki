# LLM Wiki

**Karpathy's LLM Wiki as a local application, and a test bench for RAG systems with guardrails and verification.**

[![CI](https://github.com/Clod/harnessed-llmwiki/actions/workflows/test.yml/badge.svg)](https://github.com/Clod/harnessed-llmwiki/actions/workflows/test.yml)
![License](https://img.shields.io/badge/license-Apache%202.0-blue.svg)
![Python](https://img.shields.io/badge/python-3.12%2B-blue.svg)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![Version](https://img.shields.io/github/v/tag/Clod/harnessed-llmwiki?label=version&sort=semver&color=blue)](https://github.com/Clod/harnessed-llmwiki/releases)
[![Changelog](https://img.shields.io/badge/changelog-md-orange)](CHANGELOG.md)

**English** · [Español](README_ES.md)

📖 **[User manual](docs/user_manual/README.md)**: what to do on each tab of the interface, step by step, with screenshots. Also [in Spanish](docs/manual_usuario/README.md).

▶ **[1-minute demo](https://youtu.be/8OdnzZdUU-U)** (0:57) · ▶ **[Full tour](https://youtu.be/S2Uvw5mbvxg)** (3:40)

![The reading screen of the web interface on the nutrition example wiki: the page index on the left, the page "Calcium" in the middle with a citation after each sentence, and on the right a conversation that asks what calcium is for and which foods provide it, answered with citations to the wiki pages and to a data table of dairy foods](docs/assets/web_read_chat_en.png)

[What it is](#what-it-is) · [Two ways to use it](#two-ways-to-use-it) · [Quick start](#quick-start) · [Usage](#basic-usage) · [How it works](#how-it-works) · [Limitations](#limitations--non-goals) · [Docs](#documentation) · [Contributing](#contributing)

---

## What it is

LLM Wiki serves two purposes, and each purpose has its own reader:

- **An implementation of Karpathy's LLM Wiki.** A large language model (LLM) turns your documents into a wiki of interlinked Markdown pages. You read the wiki and ask it questions, on your own machine. The application has its own agent and needs no external one. If you already use Claude Desktop, Claude Code or another MCP client, an optional [MCP server](docs/mcp_server.md) lets it query the wiki.
- **A test bench for RAG systems.** Before you build a retrieval system, try models, guardrails, verification and token costs on a sample of your own documents.

The project implements [Karpathy's LLM Wiki idea](https://x.com/karpathy/status/2039805659525644595). The PDF extraction and a few low-level ingestion pieces are adapted from [Lucas Astorian's LLM Wiki](https://github.com/lucasastorian/llmwiki) (Apache-2.0). See [`NOTICE`](NOTICE).

---

## Two ways to use it

### 1. An implementation of Karpathy's LLM Wiki

You give the application your documents. The LLM reads each document and writes a wiki: a set of interlinked Markdown pages that summarise the documents and record their concepts, cross-references and contradictions. The LLM keeps the wiki up to date as you add documents. You read the wiki and ask questions about it in a chat. Compared with [Karpathy's original idea](https://x.com/karpathy/status/2039805659525644595), this implementation adds:

| Addition | What it gives you |
| --- | --- |
| **A fully local option** | The application, the documents and the wiki stay on your machine preserving confidentiality if required. With a local model server (Ollama or LM Studio), the model calls stay there too. |
| **An embedded agent** | Ingestion, retrieval, maintenance and the web interface are one application. It needs no external agent. If you already use one (Claude Desktop, Cursor), an optional [MCP server](docs/mcp_server.md) lets it query the wiki. |
| **Figures as well as prose** | A wiki can hold dated datasets (rates, prices, statistics). The chat agent queries them with tools, and Python code, not the LLM, computes over the figures. |
| **An automatic history, with the index** | Karpathy's idea already keeps the wiki in git. Here every operation that changes the wiki is a commit, and the History tab returns the pages and the search index together to an earlier point, without calling the LLM. |
| **A graph of the wiki** | The Relations tab draws the pages and the sources with the links and citations between them. A search field finds a page, and the local graph of a page shows its neighbours. |
| **Self-maintenance** | Sixteen lint checks find contradictions, stale pages, orphan pages and sentences that no source supports. The repair step fixes the safe ones automatically. |

The main limitations: ingestion runs in one pass, so the LLM does not discuss a source with you before it writes the pages, as in Karpathy's ingest flow (the conversation comes afterwards: you chat about the wiki and save the conversation as a page, which you review and edit before it is written); the wiki is Markdown pages only; and deleting a source does not remove its text from pages that also cite other sources. The chat agent does not search the web, by design: a web page is untrusted text, and the wiki takes in only the documents you choose to ingest. The full list is in [Limitations & non-goals](#limitations--non-goals), below.

**The wiki writes its pages in the language of the wiki, whatever the language of the source documents.** A Spanish wiki that ingests an English PDF writes Spanish pages. The language of the wiki is chosen when the wiki is created, in the folder browser of the start page, and the wiki stores it as `language` in the `[wiki]` section of `wiki_config.toml`. More in [Wiki content language](docs/reference.md#wiki-content-language).

### 2. A test bench for RAG systems

**Prototype before you build.** Before starting the development of a RAG system, ingest a sample of your own documents, choose a model and ask the questions your users would ask. In hours, not weeks, you see which model is good enough, which questions the guardrails refuse, where the answers lose their citations and what a conversation costs in tokens. You also compare three searches on your own documents: by keywords, by vectors, and hybrid. A vector is a list of numbers that a model computes from a text, so that texts with similar meanings get similar vectors. Each answer shows the fragments the model received and the search that found each one. The vector search is optional and off by default. It is made for a wiki on one computer, not for production scale: see [chapter 7](docs/user_manual/07_maintaining.md#the-vector-search) of the manual. The guardrails are declared as workflows: each check of the prototype is a named function you can carry into the final product, and the generated diagrams document the flow you are porting. More about the workflows in [How it works](#how-it-works), below.

Retrieval-augmented generation (RAG) is the pattern in which a system retrieves passages from a knowledge base and passes them to an LLM, and the LLM answers from those passages. The retrieval and answering side of this project follows the RAG pattern (see [How it works](#how-it-works), below). The project therefore lets you try out and observe the parts that surround a RAG system:

| Part | What you can try or observe |
| --- | --- |
| **Input guardrail** | A guardrail is a check, written in code, that runs before or after the LLM. An input guardrail runs before the LLM: it decides whether the question reaches the LLM. In this project, in Pre-retrieval mode, the code refuses a question before the LLM writes an answer in three cases. The question names a blacklisted term, names nothing the wiki covers, or names a topic for which the search finds no text. What the wiki covers is the list of names of the Vocabulary tab, with their aliases. Each criterion is a step of the retrieval workflow, written as a Python function: you can change the code of a step, and add steps with new criteria. |
| **Output guardrails** | An output guardrail runs after the LLM: it compares the answer with the texts that should support the answer. In this project, the figure check marks in red each figure of the answer that no passage, table or question supports. The Verify the sentences box marks each sentence that no page supports. |
| **Calculation tools** | The LLM does not do arithmetic: it calls tools whose calculation functions are Python code. The Tools tab lists each tool and the source code of its functions. |
| **An audit of every answer** | The **audit page**, one button away from each answer, shows the path of the question on the flow diagram of the system, the passages the wiki gave the LLM, and the text of the LLM before the code replaced it. For developers, `WIKI_TRACE=1` writes an OpenTelemetry span for each step to `spans.jsonl`. |
| **Token accounting** | Under each answer, one line gives the tokens of the turn and of the whole conversation. The application does not convert tokens into money: multiply the counts by your provider's prices to estimate the cost. |
| **Model evaluation** | **Switching models is a setting, not a code change**: the Settings tab sets the chat, ingestion and vision models separately, any OpenAI-compatible endpoint, local or hosted, and the next question uses the new model without a restart. Ask the same questions with two models and compare the answers, their audit and their tokens. The Test buttons of the Settings tab, or one command, check whether a model can answer from a page and cite it, decline a question the page does not answer, search with the tools, and ingest a text. |
| **LLM-as-judge evaluation** | One command generates an eval packet: the questions, the answers, the cited pages and a fixed 1–5 rubric. You paste it into the judge models you choose, and they score the answers. A second command, `scripts/verify_battery.py`, evaluates without a judge model. It asks a list of questions several times (three by default) and checks each answer with the same verification as the Verify the sentences box. Per question, it lists the sentences that no passage given to the LLM supports. |
| **A test knowledge base in one step** | Ingestion turns a folder of documents into a knowledge base, without manual chunking or tagging. The `examples/` folder ships ready-made wikis. |

---

## Quick start

The installer needs only an internet connection. It brings `uv` and Python 3.12, without administrator rights.

| Step | Windows | macOS and Linux |
| --- | --- | --- |
| 1. Download | On GitHub, **Code → Download ZIP**, and extract it | The same, or `git clone` |
| 2. Install | Double-click `install.cmd` | `bash install.sh` in that folder |
| 3. Choose the wikis folder | Enter accepts `Documents\LLM Wiki` | Enter accepts `~/Documents/LLM Wiki` |
| 4. Start | Double-click `open_web.cmd` | `bash open_web.sh` |
| 5. Configure the model | Open a wiki, then the **Settings** tab: set the chat model and press **Test** | The same |

The browser opens <http://localhost:8765>. The installer copies five example wikis, already ingested: you can read them before you configure a model. [`INSTALLER.md`](INSTALLER.md) explains each step, the Windows SmartScreen warning and the uninstall.

### Prerequisites

| Requirement | Needed for | How to install |
| --- | --- | --- |
| **Python 3.12+** and **[uv](https://docs.astral.sh/uv/)** | Everything | The installer installs both |
| An **OpenAI-compatible LLM API** | Chat and ingestion | OpenRouter, Ollama, LM Studio, etc. |
| **A Java runtime** | Ingesting PDF and office files. Not needed to read a wiki already built | macOS: `brew install --cask temurin` · Debian/Ubuntu: `sudo apt install default-jre` (Fedora: `sudo dnf install java-21-openjdk`) · Windows: `winget install EclipseAdoptium.Temurin.21.JRE` |
| **LibreOffice** | Office files only (`.docx`, `.doc`, `.odt`, `.rtf`) | macOS: `brew install --cask libreoffice` · Debian/Ubuntu: `sudo apt install libreoffice` (Fedora: `sudo dnf install libreoffice`) · Windows: `winget install TheDocumentFoundation.LibreOffice` |
| **git** | Cloning the repository, and the version history of each wiki (optional: set `WIKI_AUTOCOMMIT=0` to turn it off) | Most systems already have it |

### Manual setup

```bash
git clone https://github.com/Clod/harnessed-llmwiki.git
cd harnessed-llmwiki
uv sync --group web
cp .env.example .env        # then set WIKI_PATH and the LLM_* values
uv run --group web uvicorn web.app:app --port 8765
```

A minimal `.env` for a local Ollama model:

```env
WIKI_PATH=/path/to/your/wiki
LLM_BASE_URL=http://localhost:11434/v1
LLM_API_KEY=ollama
LLM_MODEL=llama3.2
```

The server listens on `localhost` and has no authentication: it is for one user on one machine. Other providers, and a stronger model for ingestion than for chat, are in [LLM providers](docs/reference.md#llm-providers). `quickstart.py` installs from the console for scripted installs (`python3 quickstart.py --help`).

---

## Basic usage

1. **Open a wiki.** The first page lists your wikis and the examples. **Open a copy** puts a fresh copy of an example beside your wikis.
2. **Read.** The **Read** tab shows the page index on the left and the open page in the middle. Each sentence of a page cites the document it came from.
3. **Ask.** Type a question in the chat on the right. The answer ends with a reference line that names the pages it cites.
4. **Audit.** Under the answer, **Criterion**, **Sources** and **Model answer** open the audit page of that answer.
5. **Add documents.** In the **Ingest** tab, upload a file, or copy it to the `sources/` folder of the wiki and click **Scan sources/ for changes**.
6. **Save.** **Save** turns the conversation into a wiki page, after you review the draft.
7. **Maintain.** The **Maintain** tab runs lint and repair. The **History** tab returns the wiki to an earlier point.

The **Mode** selector under the question field chooses who searches the wiki:

| Mode | Who searches | What happens to an off-topic question |
| --- | --- | --- |
| **Pre-retrieval** (default) | The code, before the model is called | Refused without calling the model |
| **Agent with evidence check** | The model, with search tools | The answer carries a warning when no tool returned evidence |
| **No verification** | The model, with search tools | The code does not check the answer |

![The History tab of the web interface: a list of four wiki points, each with its date, message, short git identifier, number of changed pages and a button to return to that point; the newest point is marked as current](docs/assets/web_history_en.png)

The **History** tab after four pages of the nutrition example were edited. Each point is one operation that changed the wiki, and **Go back to this point** returns the wiki to that point.

---

## How it works

Each chat turn runs as three declared workflows. The model runs between the checks of the question and the checks of the answer, so the model cannot skip a check.

```mermaid
flowchart LR
    Q[Question] --> IN["Input workflow<br/>history, blacklist,<br/>coverage, retrieval"]
    IN -->|refused| R1["Refusal<br/>no model call"]
    IN --> M["Model<br/>pre-retrieval: model workflow<br/>agent mode: the agent and its tools"]
    M --> OUT["Output workflow<br/>evidence, figure check,<br/>table, citations"]
    OUT --> A[Answer]
    OUT -->|refused| R2[Refusal]
```

- **Each guardrail is a named node** of a graph ([pydantic-graph](https://ai.pydantic.dev/graph/)). Adding or moving a check changes one node and one edge.
- **The diagram is the code.** The audit page draws each turn on the diagram generated from the same graphs.
- **Each node is an OpenTelemetry span.** Start the server with the environment variable `WIKI_TRACE=1`: `WIKI_TRACE=1 uv run --group web uvicorn web.app:app --port 8765`. Each chat turn and each ingestion then appends one span per node to `.llmwiki/traces/spans.jsonl`, inside the wiki folder. A trace therefore records the path of the turn, node by node, and `scripts/render_trace.py` renders it.

**Difference from classic RAG.** In retrieval-augmented generation (RAG), a system retrieves passages from a knowledge base and the LLM answers from them. A classic RAG system indexes the raw chunks of each document. LLM Wiki has the LLM write the documents into curated pages first, and searches those pages before the raw chunks. The search is full-text (SQLite FTS5) by default. An optional vector search (the SQLite extension `sqlite-vec` and a local embedding model) replaces it or alternates with it, per question.

**Stack.** Python 3.12, FastAPI, Jinja2 and HTMX for a server-rendered interface with no JavaScript build step, Server-Sent Events for streaming, Pydantic AI and pydantic-graph for the agent and the workflows, SQLite FTS5 for search, with `sqlite-vec` for the optional vector search, opendataloader-pdf and LibreOffice for extraction, `uv` for dependencies, and Playwright for the interface tests.

The [reference](docs/reference.md) covers the architecture and the engineering practices in detail.

---

## Limitations & non-goals

- **No web search.** The chat answers only from the documents you ingest. A web page is untrusted text.
- **Ingestion runs in one pass.** The LLM does not discuss a source with you before it writes the pages. You steer the wiki afterwards, by chat, edits and saved conversations.
- **The vector search is pocket-size.** The embedding model is fixed, every question is compared with every vector, and no model reorders the results. The code of this project, not the database, joins the two lists of the hybrid search. Its findings about search quality orient a decision. They do not replace a measurement on the architecture of the final system.
- **Deleting a source can leave its text** in pages that also cite other sources.
- **Images and OCR are off by default.** A scanned PDF needs an OCR engine set in **Settings**.

The full list, with the reason for each cut, is in the [reference](docs/reference.md#limitations--non-goals) and in [`ROADMAP.md`](ROADMAP.md).

---

## Documentation

| Document | For whom |
| --- | --- |
| [User manual](docs/user_manual/README.md) ([Spanish](docs/manual_usuario/README.md)) | The person who reads a wiki, asks questions and adds documents |
| [MCP server](docs/mcp_server.md) ([Spanish](docs/servidor_mcp.md)) | The person who queries a wiki from Claude Desktop, Claude Code or another MCP client |
| [Reference](docs/reference.md) | Models, settings, document formats, files on disk, tests |
| [Programmer manual](docs/manual/programmer_manual.md) | The person who changes the code |
| [From Idea to Product](docs/from_idea_to_product.md) | Why a generic agent pointed at a folder of notes is not enough: seventeen cases |
| [Ingestion walkthrough](docs/ingestion_walkthrough.md) | One corpus followed through its whole lifecycle, from a real run |

---

## Contributing

Run the two test suites that CI runs. Neither one calls a model.

```bash
uv run pytest tests/unit tests/regression -q     # engine: unit and golden-corpus regression
uv run --group web pytest -q tests/web           # web interface, with Playwright flows
```

- **Setup, test workflow and conventions:** [`CONTRIBUTING.md`](CONTRIBUTING.md)
- **Security model and how to report an issue:** [`SECURITY.md`](SECURITY.md)
- **Changes per version:** [`CHANGELOG.md`](CHANGELOG.md)

---

## License

Apache 2.0. See [`NOTICE`](NOTICE) for the attribution.
