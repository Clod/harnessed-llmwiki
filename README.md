# Harnessed LLM Wiki

**Karpathy's LLM Wiki as a local application, and a workbench for RAG systems with guardrails and verification.**

[![CI](https://github.com/Clod/harnessed-llmwiki/actions/workflows/test.yml/badge.svg)](https://github.com/Clod/harnessed-llmwiki/actions/workflows/test.yml)
![License](https://img.shields.io/badge/license-Apache%202.0-blue.svg)
![Python](https://img.shields.io/badge/python-3.12%2B-blue.svg)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![Version](https://img.shields.io/github/v/tag/Clod/harnessed-llmwiki?label=version&sort=semver&color=blue)](https://github.com/Clod/harnessed-llmwiki/releases)
[![Changelog](https://img.shields.io/badge/changelog-md-orange)](CHANGELOG.md)

**English** · [Español](README_ES.md)

🌐 **[Visual presentation](https://clod.github.io/harnessed-llmwiki/)**: what the project does and how it checks each answer. Also [in Spanish](https://clod.github.io/harnessed-llmwiki/es/).

📖 **[User manual](docs/user_manual/README.md)**: what to do on each tab of the interface, step by step, with screenshots. Also [in Spanish](docs/manual_usuario/README.md).

▶ **[1-minute demo](https://youtu.be/8OdnzZdUU-U)** (0:57) · ▶ **[Full tour](https://youtu.be/S2Uvw5mbvxg)** (3:40)

🧩 **[Add your own guardrail with one request](skills/README.md)**: you describe the rule in plain language, and an agent adds it to the workflow by following a skill, until the tests pass. Example: refuse every question that carries a credit card number.

![The reading screen of the web interface on the nutrition example wiki: the page index on the left, the page "Calcium" in the middle with citations of its source documents, and on the right a conversation that asks what calcium is for and which foods provide it, answered with citation numbers that link to the wiki pages and with a list of dairy foods](docs/assets/web_read_chat_en.png)

[What it is](#what-it-is) · [Two ways to use it](#two-ways-to-use-it) · [Quick start](#quick-start) · [Usage](#basic-usage) · [How it works](#how-it-works) · [Limitations](#limitations--non-goals) · [Docs](#documentation) · [Contributing](#contributing) · [Author](#author)

---

## What it is

In retrieval-augmented generation (RAG), a large language model (LLM) answers from passages retrieved from a knowledge base. A guardrail is a check, written in code, that runs before or after the LLM.

Harnessed LLM Wiki, called LLM Wiki in the rest of this page, is a wiki written by an LLM that runs inside a harness. The harness is code that filters the texts the LLM receives, and checks each answer before you read it. The guardrails are the checks of the harness.

The system works in two separate phases:

- **Ingestion** writes linked wiki pages for a person to read, and fills a database with text fragments of the pages and of the source documents.
- **Query** searches that database by keywords, by vectors or with both searches (hybrid), and the LLM answers from the fragments found.

LLM Wiki serves two purposes, and each purpose has its own reader:

- **An implementation of Karpathy's LLM Wiki.** An LLM turns your documents into a wiki of interlinked Markdown pages. You read the wiki and ask it questions, on your own machine. The application has its own agent and needs no external one. MCP (Model Context Protocol) is the protocol through which an assistant such as Claude Desktop calls the tools of another application. If you already use Claude Desktop, Claude Code or another MCP client, an optional [MCP server](docs/mcp_server.md) lets that client query the wiki.
- **A workbench for RAG systems.** Before you build one, try models, guardrails, verification and token costs on a sample of your own documents.

The project implements [Karpathy's LLM Wiki idea](https://x.com/karpathy/status/2039805659525644595). The PDF extraction and a few low-level ingestion pieces are adapted from [Lucas Astorian's LLM Wiki](https://github.com/lucasastorian/llmwiki) (Apache-2.0). See [`NOTICE`](NOTICE).

---

## Two ways to use it

### 1. An implementation of Karpathy's LLM Wiki

You give the application your documents. The LLM reads each document and writes a wiki. The wiki is a set of interlinked Markdown pages that summarise the documents and record their concepts, cross-references and contradictions. The LLM keeps the wiki up to date as you add documents. You read the wiki and ask questions about it in a chat. Compared with Karpathy's original idea, this implementation adds:

| Addition | What it gives you |
| --- | --- |
| **A fully local option** | The application, the documents and the wiki stay on your machine. With a local model server (Ollama or LM Studio), the model calls stay there too. |
| **An embedded agent** | Ingestion, retrieval, maintenance and the web interface are one application. It needs no external agent. |
| **Web pages as a source** | You give the address of a public web page in the Ingest tab. The application extracts its text, you review and edit the text, and only then is it ingested like any other document. |
| **Figures as well as prose** | A wiki can hold dated datasets (rates, prices, statistics). The chat agent queries them with tools, and Python code, not the LLM, computes over the figures. |
| **An automatic history, with the index** | Karpathy's idea already keeps the wiki in git. Here every operation that changes the wiki is a commit. The History tab returns the pages and the search index together to an earlier point, without calling the LLM. |
| **A graph of the wiki** | The Relations tab draws the pages and the sources with the links and citations between them. A search field finds a page, and the local graph of a page shows its neighbours. |
| **Self-maintenance** | Sixteen lint checks (automatic checks of the pages) find contradictions, stale pages, orphan pages and sentences that no source supports. The repair step fixes the safe ones automatically. |

The limitations of this implementation are in [Limitations & non-goals](#limitations--non-goals), below.

**The wiki writes in its own language.** A Spanish wiki that ingests an English PDF writes Spanish pages. You choose the language when you create the wiki, in the folder browser of the start page. The wiki stores the language as `language` in the `[wiki]` section of `wiki_config.toml`. More in [Wiki content language](docs/reference.md#wiki-content-language).

### 2. A workbench for RAG systems

**Prototype a RAG system before you build it.** Ingest a sample of your documents, choose a model and ask the questions your users would ask. In hours, not weeks, you see which model is good enough and which questions the guardrails refuse. You also see where the answers lose their citations and what a conversation costs in tokens. The guardrails are declared as workflows: each check of the prototype is a named function you can carry into the final product. The generated diagrams document the flow you are porting. More about the workflows in [How it works](#how-it-works), below.

**You can replace the ingestion and keep the query.** Query does not depend on the process that filled the database. That process can be the ingestion of this project or another one, with or without an LLM: a database export, a document management system or manual curation. The guardrails and the measurements stay the same. The database must include pages with a title (see [Limitations](#limitations--non-goals)). The steps are in [chapter 7](docs/user_manual/07_maintaining.md#load-content-from-another-process) of the manual. To use the vector or the hybrid search, first compute the vectors with **Compute the vectors** in the Maintain tab: the application does not detect the fragments that another process wrote.

You also compare three searches on your own documents: by keywords, by vectors, and hybrid. A vector is a list of numbers that a model computes from a text, so that texts with similar meanings get similar vectors. Each answer shows the fragments the model received and the search that found each one. The vector search is optional and off by default. It is made for a wiki on one computer, not for production scale: see [chapter 7](docs/user_manual/07_maintaining.md#the-vector-search) of the manual.

The retrieval and answering side of this project follows the RAG pattern (see [How it works](#how-it-works), below). The project therefore lets you try out and observe the parts that surround a RAG system:

| Part | What you can try or observe |
| --- | --- |
| **Input guardrail** | An input guardrail runs before the LLM: it decides whether the question reaches the LLM. In this project, in Pre-retrieval mode (the code searches the wiki before it calls the model; [terms](docs/reference.md#terms-of-this-project-and-of-the-literature)), the code refuses a question before the LLM writes an answer in three cases. The question names a blacklisted term, names nothing the wiki covers, or names a topic for which the search finds no text. What the wiki covers is the list of names of the Vocabulary tab, with their aliases. |
| **Output guardrails** | An output guardrail runs after the LLM: it compares the answer with the texts that should support the answer. In this project, the figure check marks in red each figure of the answer that no passage, table or question supports. In the Pre-retrieval mode, the model writes the number of the fragment it used, a numbered piece of the text it received, and the code checks that the fragment exists and that it holds the figures. The Verify the sentences box marks each sentence that no passage supports. In the Pre-retrieval mode it marks a sentence in yellow, *not confirmed*, when the sentence has a possible origin, and in orange, *no support*, when it also has no valid citation. A notice of the model that the code cannot check is shown in gray. The box marks a sentence when the probability of support is below 0.5, a starting value, not a measured one. A valid citation does not prove that the fragment says the same, and *no support* does not prove that the sentence is false. To turn the citation numbers off: `[pre_retrieval] citation_marks = false`. |
| **Calculation tools** | The LLM does not do arithmetic: it calls tools whose calculation functions are Python code. The Tools tab lists each tool and the source code of its functions. |
| **An audit of every answer** | The **audit page**, one button away from each answer, shows the path of the question on the flow diagram of the system. The audit page also shows the passages the wiki gave the LLM and the text of the LLM before the code replaced it. For developers, `WIKI_TRACE=1` writes an OpenTelemetry span for each step to `spans.jsonl`. |
| **Token accounting** | Under each answer, one line gives the tokens of the turn and of the whole conversation. The application does not convert tokens into money: multiply the counts by your provider's prices to estimate the cost. |
| **Model evaluation** | **Switching models is a setting, not a code change.** The Settings tab sets the chat, ingestion and vision models separately. Each model can use any OpenAI-compatible endpoint, local or hosted, and the next question uses the new model without a restart. Ask the same questions with two models and compare the answers, their audit and their tokens. The Test buttons of the Settings tab, or one command, check whether a model can answer from a page and cite it. Both also check whether the model can decline a question the page does not answer, search with the tools and ingest a text. |
| **LLM-as-judge evaluation** | One command generates an eval packet: the questions, the answers, the cited pages and a fixed 1–5 rubric. You paste it into the judge models you choose, and they score the answers. A second command, `scripts/verify_battery.py`, evaluates without a judge model. It asks a list of questions several times (three by default) and checks each answer with the same verification as the Verify the sentences box. Per question, it lists the sentences that no passage given to the LLM supports. It also reports the input and output tokens, per question and in total. |
| **A test knowledge base in one step** | Ingestion turns a folder of documents into a knowledge base, without manual chunking or tagging. The `examples/` folder ships ready-made wikis. |

**A starting point, adaptable to your case.** The guardrails run on a workflow engine, [pydantic-graph](https://ai.pydantic.dev/graph/). Each check is a named step of a graph, written as a Python function. The checks shipped here fit the example wikis, and they have limits. When your requirements are stricter, you rewrite a step, remove one or add your own. To add a filter, a check that refuses a question, you can ask for it in plain language: the [skill `add-preretrieval-filter`](skills/README.md) guides a coding agent through the change. The steps by hand are in [Adding a check to a workflow](docs/adding_a_check.md).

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

1. **Open a wiki.** The first page lists your wikis and the examples. The **Open a copy** button puts a fresh copy of an example beside your wikis.
2. **Read.** The **Read** tab shows the page index on the left and the open page in the middle. Each sentence of a page cites the document it came from.
3. **Ask.** Type a question in the chat on the right. The answer ends with a reference line that names the pages it cites.
4. **Audit.** Under the answer, **Criterion**, **Sources** and **Model answer** open the audit page of that answer.
5. **Add documents.** In the **Ingest** tab, upload a file. You can also copy the file to the `sources/` folder of the wiki and click **Scan sources/ for changes**.
6. **Save.** **Save** turns the conversation into a wiki page, after you review the draft.
7. **Maintain.** The **Maintain** tab runs lint and repair. The **History** tab returns the wiki to an earlier point.

The **Mode** selector under the question field chooses who searches the wiki:

| Mode | Who searches | What happens to an off-topic question |
| --- | --- | --- |
| **Pre-retrieval** (default) | The code, before the model is called | Refused without calling the model |
| **Agent with evidence check** | The model, with search tools | The answer carries a warning when no tool returned evidence |
| **No verification** | The model, with search tools | The code does not check the answer |

![The History tab of the web interface: a list of five wiki points, each with its date, message, short git identifier, number of changed pages and a button to return to that point; the newest point is marked as current](docs/assets/web_history_en.png)

The **History** tab after four pages of the nutrition example were edited. Each point is one operation that changed the wiki, and **Go back to this point** returns the wiki to that point.

---

## How it works

![Diagram in three columns. On the left, ingestion: the LLM writes pages from the documents, the data tables go in unchanged, and 16 checks maintain the wiki. In the middle, the query: the code checks the question before the LLM, the LLM calls calculation tools written in Python, and the code checks the citations, the figures and the sentences of the answer. On the right, the use: the answer with its marks and its audit, the web application, the MCP server and the workbench](docs/assets/overview_en.svg)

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

**Difference from classic RAG.** A classic RAG system indexes the raw chunks of each document. The two systems differ in three points:

- **What ingestion prepares.** The LLM of LLM Wiki first writes pages from the documents. The database (`.llmwiki/index.db`) stores the chunks of those pages and the raw chunks of the documents. The search takes the chunks of the pages first.
- **When information from several documents is combined.** A classic RAG system combines it on every question. LLM Wiki combines it during ingestion, in one page per concept, and later questions use that work.
- **What the code checks.** A classic RAG system checks nothing unless you add the checks. In LLM Wiki the code checks the question, the chunks the LLM receives and the answer the LLM writes.

The search is full-text (SQLite FTS5) by default. An optional vector search (the SQLite extension `sqlite-vec` and a local embedding model) replaces it or alternates with it, per question.

**Stack.** Python 3.12, FastAPI, Jinja2 and HTMX for a server-rendered interface with no JavaScript build step, Server-Sent Events for streaming, Pydantic AI and pydantic-graph for the agent and the workflows, SQLite FTS5 for search, with `sqlite-vec` for the optional vector search, opendataloader-pdf and LibreOffice for extraction, `uv` for dependencies, and Playwright for the interface tests.

The [reference](docs/reference.md) covers the architecture and the engineering practices in detail.

---

## Limitations & non-goals

- **No web search.** The chat answers only from the documents you ingest. You can ingest a web page by its address, after you review its text: a web page is untrusted text.
- **Ingestion runs in one pass.** The LLM does not discuss a source with you before it writes the pages. You steer the wiki afterwards, by chat, edits and saved conversations.
- **Your own ingestion needs titles.** In Pre-retrieval mode with the keyword search, a database filled by another process must include pages with a title. The code uses the titles to decide which questions the database covers.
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
| [Answers API](docs/api_server.md) ([Spanish](docs/servidor_api.md)) | The programmer who connects a chatbot or another program to a wiki over HTTP |
| [Reference](docs/reference.md) | Models, settings, document formats, files on disk, tests |
| [Search evaluation](docs/search_evaluation.md) ([Spanish](docs/evaluacion_busqueda.md)) | The reader who wants the measurement behind the keyword, vector and hybrid searches |
| [Programmer manual](docs/manual/programmer_manual.md) | The person who changes the code |
| [Adding a check to a workflow](docs/adding_a_check.md) | The programmer who adapts the guardrails to a case: one check added, step by step |
| [Skills](skills/README.md) | The programmer who adds a filter with a request in plain language, through a coding agent |
| [Technical report](docs/technical_report.md) | The academic reader: the problem, related work, the system, the measurement of the search and the limits |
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

## Author

**Claudio Grasso** designs, builds and evaluates RAG systems as a consultant, for organizations that need answers from their own documents.

[LinkedIn](https://www.linkedin.com/in/claudio-grasso-a211116/) · [grasso.net.ar](https://grasso.net.ar)

---

## License

Apache 2.0. See [`NOTICE`](NOTICE) for the attribution.
