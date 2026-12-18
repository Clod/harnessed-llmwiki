# Contributing to LLM Wiki

Thanks for your interest in improving LLM Wiki. This is a proof-of-concept
implementation of the LLM-Wiki pattern — contributions that sharpen the core
loop (ingest → maintain → read → chat → lint → repair) are especially welcome.

## Getting set up

```bash
git clone https://github.com/Clod/harnessed-llmwiki.git
cd harnessed-llmwiki
uv sync --group dev --group web
cp .env.example .env   # then fill in WIKI_PATH and your LLM_* values
```

Prerequisites: **Python 3.12+**, **[uv](https://docs.astral.sh/uv/)**, and an
OpenAI-compatible LLM endpoint (OpenRouter, Ollama, LM Studio, …). Java is needed to ingest PDF and
office files, and LibreOffice only for office files (DOCX, DOC, ODT, RTF). See [LLM providers](docs/reference.md#llm-providers) for provider config.

### The local sentence verifier (optional)

The web interface can mark the sentences of a chat answer that no page the model
read supports. It needs the `verify` dependency group (`transformers`, `torch`)
and a multilingual NLI model in the Hugging Face cache:

```bash
uv sync --group web --group verify    # on Linux this pulls the CUDA build of torch (about 2 GB)
uv run python -c "import sys; sys.path.insert(0, 'base'); from domain.verify.nli import download_model; download_model()"
```

Name every group you use: `uv sync` removes the packages of the groups it is not given,
so `uv sync --group verify` alone removes the web interface. `download_model` takes only
the files the verifier loads (`nli.MODEL_FILES`, about 550 MB, of 2.4 GB in the model
repository).

`python3 quickstart.py --with-verifier` does both for an installed copy and, on
Linux, installs the CPU build of `torch` from `https://download.pytorch.org/whl/cpu`.
The web interface does the same from the Maintain screen, in the line "NLI verifier",
without stopping the server.
Without the group and the model the checkbox "Verify the sentences" is
disabled, and the tests of the local model skip.

Regenerating `requirements-verify.txt` after a change of the group (the export
drops the CUDA libraries, which `quickstart.py` replaces with the CPU `torch`):

```bash
uv lock
uv export --only-group verify --no-emit-project \
  $(uv export --only-group verify --no-emit-project --no-header | grep -E '^(cuda-|nvidia-|triton)' | cut -d= -f1 | sed 's/^/--no-emit-package /') \
  -o requirements-verify.txt
uv export --no-dev --group web --no-emit-project -o requirements.txt
```

### The vector search (optional)

The chat can search by meaning with `sqlite-vec` and a local embedding model. It needs the
`vector` dependency group, which includes `verify`, and the model in the Hugging Face cache:

```bash
uv sync --group web --group vector
uv run python -c "import sys; sys.path.insert(0, 'base'); from domain.vectors.embedder import download_model; download_model()"
```

The Maintain screen and `python3 quickstart.py --with-vectors` do the same. The `dev` group has
`sqlite-vec` without the model: the tests use a simulated one (`tests/helpers/embedding.py`).
The Python of the environment must load SQLite extensions. The one of `uv` and the one of
Homebrew do; the installer of python.org on macOS does not.

`requirements-vector.txt` is exported as `requirements-verify.txt`, above, with `vector` in place
of `verify`. A change of the `verify` group changes both files.

## Running the web interface

```bash
uv run --group web uvicorn web.app:app --port 8765   # then open http://localhost:8765
```

## Tests

Unit tests use a `FakeLLM` and make **no network calls**; the regression suite replays a frozen golden corpus, also offline — run both before every PR:

```bash
uv run pytest tests/unit tests/regression -q
uv run playwright install chromium            # once, for the web tests
uv run --group web pytest -q tests/web
uv run ruff check .
```

The web tests simulate the model and need no network. The exception is
`tests/web/e2e/test_lint_live.py`, which calls the model of `.env` and runs only with
`E2E_FULL=1 uv run --group web pytest -q tests/web/e2e/test_lint_live.py`.

CI runs two jobs on every push and PR to `master`: `unit` (the unit and regression suites and
`ruff`) and `web` (`tests/web`, with Chromium).

## Conventions

- **Many small files over few large ones.** Target 200–400 lines, ~800 as a
  soft ceiling for library/domain modules.
- **Immutability.** Return new objects; don't mutate in place.
- **Handle errors explicitly** and validate input at system boundaries.
- Keep the developer reference in [`docs/manual/programmer_manual.md`](docs/manual/programmer_manual.md)
  in sync when you change a workflow.

## Pull requests

1. Branch off `master`.
2. Keep changes focused; describe the *why*, not just the *what*.
3. Ensure `uv run pytest tests/unit tests/regression`, `uv run --group web pytest -q tests/web`
   and `uv run ruff check .` pass.
4. Update docs/tests alongside code.

## Commit messages

Conventional-commit style: `feat:`, `fix:`, `refactor:`, `docs:`, `test:`,
`chore:`, `perf:`, `ci:`.
