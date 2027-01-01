"""The in-memory state of one application: open wikis, conversations, turns and
running operations.

One `AppState` belongs to one application (`web.app.create_app`), so a test
builds an application with an empty state. The state is lost on restart; the
wikis on disk are not affected.
"""

from __future__ import annotations

import asyncio
import contextvars
import logging
import queue
import tempfile
import threading
import uuid
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from domain.chat.citations import CitationReport
from domain.datasets.source import datasets_fingerprint
from domain.tools.git_ops import ensure_history
from domain.tools.retrieval import Report
from domain.vectors import install as vectors_install
from domain.vectors.embedder import Embedder, LocalEmbedder
from domain.vectors.store import python_loads_extensions
from domain.verify import install as verifier_install
from domain.verify import nli
from domain.verify.figures import FigureReport
from domain.verify.models import ContextPassage
from domain.verify.verifier import Verifier
from domain.wiki_registry import discover_wikis, is_wiki_dir, load_recent, merge_options
from services import chat as chat_service
from services import vectors as vectors_service
from services.wiki import Wiki, open_wiki
from web.i18n import _, translate_message
from web.settings import WebSettings

log = logging.getLogger(__name__)

AgentsFactory = Callable[[Wiki], chat_service.ChatAgents]



@dataclass(frozen=True)
class Verification:
    """The sentence verification of an answer, kept so that a reload of the thread
    marks the answer as the streamed answer did. The offsets are in the stored text."""

    # (start, end, css class, title) of each unsupported sentence
    marks: tuple = ()
    # (start, end, support) of each sentence supported by an image description
    described: tuple = ()
    # the line under the answer: the summary, or the note of a failed verification
    note: str = ""
    failed: bool = False


@dataclass
class Message:
    role: str
    content: str
    mode: str = ""   # of an assistant message: the chat mode that produced it
    # of an assistant message: the passages the model read to write it, kept so that a
    # page drafted from the conversation can be verified against them
    context: tuple[ContextPassage, ...] = ()
    # of an assistant message: what the model wrote when the code replaced it (None when the
    # answer shows it), and the nodes the turn went through; the audit page shows both
    raw_answer: str | None = None
    path: tuple[dict[str, Any], ...] = ()
    # of an assistant message: the tokens of the turn, summed over its model calls
    input_tokens: int = 0
    output_tokens: int = 0
    # of an assistant message: the figure check of its prose (`FigureReport`), or None; the
    # thread marks the unsupported figures again from it when the page is reloaded
    figures: FigureReport | None = None
    # of an assistant message: the sentence verification, or None when it did not run
    verification: Verification | None = None
    # of an assistant message: what the searches of the turn gave the model, or None
    retrieved: Report | None = None
    # of an assistant message: the state of each sentence by its citation marks, or None
    # without marks; the thread shows the citation numbers again from it
    citations: CitationReport | None = None

    @property
    def tokens(self) -> int:
        return self.input_tokens + self.output_tokens


@dataclass
class OpenWiki:
    """A wiki opened by the application, with its agents and its lock.

    `busy` serializes the operations that write to the wiki: one runs at a time
    per wiki.
    """

    wiki: Wiki
    agents: chat_service.ChatAgents | None = None
    busy: threading.Lock = field(default_factory=threading.Lock)
    # The files of `datasets/` when the agents were built (`datasets_fingerprint`).
    datasets: tuple = ()
    # The files of `sources/` without ingestion when the user chose the wiki
    # (`services.ingest.unprocessed_sources`). Every screen of the wiki warns about
    # them until the user dismisses the warning or a scan or an upload ends.
    unprocessed: tuple[str, ...] = ()
    # The files of the subfolders of `sources/`, which the wiki does not read
    # (`services.ingest.nested_sources`): looked up when the user chooses the wiki and
    # after a scan. Every screen of the wiki warns about them until the user dismisses.
    nested: tuple[str, ...] = ()
    # The sources removed from `sources/` by hand and deleted from the wiki when the
    # user chose it (`services.ingest.remove_missing_sources`), one `SourceDeletion`
    # each. Every screen of the wiki reports them until the user dismisses the notice.
    removed: tuple = ()


@dataclass
class Turn:
    """A chat question recorded and not yet answered."""

    conversation_id: str
    mode: str
    open_page: str | None
    verify: bool = False
    # How the pre-retrieval mode checks that the wiki pages answer the question
    # (`domain/chat/relevance.py`): "none", "evidence" or "judge".
    relevance: str = "none"
    # How the turn searches the wiki (`domain/tools/retrieval.py`): "lexical", "vector" or "hybrid".
    search: str = "lexical"
    # The message of the question, in its conversation: the answer goes right after it.
    question: Message | None = None
    wiki_id: str = ""


class RunningTurn:
    """A chat turn that runs in a task of the server, and the events it has produced.

    The task does not depend on the connection of the browser: the user can leave the
    reading screen, and the turn ends all the same. `follow` gives a connection the events
    from the first one, so a user who comes back sees the turn from its beginning.
    """

    def __init__(self, key: tuple[str, str], question: Message | None) -> None:
        self.key = key   # (wiki id, conversation id)
        self.question = question
        self.answer: Message | None = None   # set when the answer enters the conversation
        self.ended = False
        self.task: asyncio.Task | None = None
        self._events: list[dict] = []
        self._changed = asyncio.Event()

    def _notify(self) -> None:
        changed, self._changed = self._changed, asyncio.Event()
        changed.set()

    def publish(self, event: dict) -> None:
        self._events.append({**event, "id": str(len(self._events))})
        self._notify()

    def end(self) -> None:
        self.publish({"event": "done", "data": ""})
        self.ended = True

    async def follow(self, start: int = 0) -> AsyncIterator[dict]:
        """The events from number `start` on, until the turn ends."""
        while True:
            changed = self._changed
            while start < len(self._events):
                yield self._events[start]
                start += 1
            if self.ended:
                return
            if changed is self._changed:
                await changed.wait()


@dataclass
class Operation:
    """A running operation: the thread pushes its lines, the SSE route pops them.
    `None` closes the stream."""

    lines: queue.Queue[str | None] = field(default_factory=queue.Queue)


class LLMNotConfigured(RuntimeError):
    """A model setting is blank. The text is shown to the user, in the interface language."""


def _require(prefix: str, **fields: str) -> None:
    missing = [name for name, value in fields.items() if not (value or "").strip()]
    if missing:
        raise LLMNotConfigured(
            _("The model is not configured: define %(names)s in the .env file "
              "(for ingestion the WIKI_LLM_* variables also work).",
              names=", ".join(f"{prefix}_{n}" for n in missing)))


class UnknownWiki(KeyError):
    """The URL names a wiki that is not among the picker's options."""


class AppState:
    def __init__(self, settings: WebSettings, agents_factory: AgentsFactory | None = None,
                 verifier: Verifier | None = None, embedder: Embedder | None = None) -> None:
        self.settings = settings
        self._embedder = embedder
        self._local_vectors_installed: bool | None = None
        self._verifier = verifier
        self._local_verifier_installed: bool | None = None
        self._agents_factory = agents_factory or self._build_agents
        self._open: dict[str, OpenWiki] = {}
        # Keyed by (wiki id, conversation id): a conversation belongs to one wiki.
        self.conversations: dict[tuple[str, str], list[Message]] = {}
        # A question recorded waits in `turns` until its stream opens; then it is in `running`.
        # An ended turn stays there until the conversation starts another one: a browser may
        # open its stream just after the end.
        self.turns: dict[str, Turn] = {}
        self.running: dict[str, RunningTurn] = {}
        self.operations: dict[str, Operation] = {}
        # The installation of the verifier is one per server, not one per wiki.
        self.install_lock = threading.Lock()
        # The model tests of the Settings screen: one runs at a time in the server. The
        # result of the last test of each group of the Models block is kept as
        # (fingerprint of the values tested, passed), so that saving can tell whether
        # those values passed. The results are lost on restart.
        self.model_test_lock = threading.Lock()
        self.model_tests: dict[str, tuple[str, bool]] = {}
        self._web_images_lock = threading.Lock()
        self._web_images: tempfile.TemporaryDirectory | None = None
        # Runs one installation command, sending each output line to `progress`; returns
        # the exit code. A test replaces it.
        self.run_command: Callable[[list[str], Callable[[str], None]], int] = verifier_install.run_command

    def web_images_dir(self) -> Path:
        """The folder of the images of the web pages being edited (`services.web_page`).
        It is deleted when the server stops."""
        with self._web_images_lock:
            if self._web_images is None:
                self._web_images = tempfile.TemporaryDirectory(prefix="llmwiki-web-", ignore_cleanup_errors=True)
            return Path(self._web_images.name)

    # ── Wikis ────────────────────────────────────────────────────────────────

    def wiki_options(self) -> dict[str, str]:
        """URL id → wiki path, for every discovered and recent wiki.

        The id is the folder name, with a numeric suffix when two folders share it.
        A recent folder that is no longer a wiki (`is_wiki_dir`) is left out.
        """
        options: dict[str, str] = {}
        recent = [p for p in load_recent(self.settings.recent_file) if is_wiki_dir(Path(p))]
        for path in merge_options(self.settings.wiki_home, recent, self.settings.wiki_path):
            base = Path(path).name or "wiki"
            wiki_id, n = base, 2
            while wiki_id in options:
                wiki_id, n = f"{base}-{n}", n + 1
            options[wiki_id] = path
        return options

    def unprocessed(self, wiki_id: str) -> tuple[str, ...]:
        """The files of the warning of an open wiki; empty for a wiki not open. The
        wiki is not opened: the warning only exists once the user chose the wiki."""
        entry = self._open.get(wiki_id)
        return entry.unprocessed if entry is not None else ()

    def nested(self, wiki_id: str) -> tuple[str, ...]:
        """The files of the subfolder warning of an open wiki; empty for a wiki not open."""
        entry = self._open.get(wiki_id)
        return entry.nested if entry is not None else ()

    def removed(self, wiki_id: str) -> tuple:
        """The deletions of the notice of an open wiki; empty for a wiki not open."""
        entry = self._open.get(wiki_id)
        return entry.removed if entry is not None else ()

    def recent_only(self) -> set[str]:
        """The listed paths that come only from the recent list: the ones the owner can
        take out of it. Wikis found under WIKI_HOME and the default wiki come back on
        the next listing, so they are not here."""
        fixed = set(discover_wikis(self.settings.wiki_home)) | ({self.settings.wiki_path} if self.settings.wiki_path else set())
        return {p for p in load_recent(self.settings.recent_file) if p not in fixed}

    def get_wiki(self, wiki_id: str) -> OpenWiki:
        """The wiki of a URL id, opened on first use. Raises `UnknownWiki`.

        A folder that stopped being a wiki is refused, not recreated, even when it was
        open; the default wiki of WIKI_PATH is the exception, created on first use."""
        path = self.wiki_options().get(wiki_id)
        if path is None or (path != self.settings.wiki_path and not is_wiki_dir(Path(path))):
            self._open.pop(wiki_id, None)
            raise UnknownWiki(wiki_id)
        # The id of a folder can change while the server runs: when two folders share a
        # name, the recent list decides which one gets the bare name. An open wiki whose
        # folder is no longer the one of its id is opened again, from the folder of the id.
        entry = self._open.get(wiki_id)
        if entry is None or entry.wiki.path != Path(path).expanduser().resolve():
            wiki = open_wiki(path)
            ensure_history(wiki.path)   # before any operation, the removal of missing sources included
            entry = self._open[wiki_id] = OpenWiki(wiki=wiki)
        return entry

    def get_agents(self, entry: OpenWiki) -> chat_service.ChatAgents:
        """The wiki's agents, built on first use and kept until a file of `datasets/`
        changes. A dataset added after the first question activates the extension of
        its domain (`activate_all`, run when the agents are built) on the next question."""
        datasets = datasets_fingerprint(Path(entry.wiki.path) / "datasets")
        if entry.agents is None or datasets != entry.datasets:
            entry.agents = self._agents_factory(entry.wiki)
            entry.datasets = datasets
        return entry.agents

    def reset_agents(self, wiki_id: str) -> None:
        """Drop the agents of a wiki: the next question builds new ones from the files on disk.
        A wiki that is not open has none."""
        entry = self._open.get(wiki_id)
        if entry is not None:
            entry.agents = None

    def set_models(self, values: dict[str, str]) -> None:
        """Use the models of `values` (the `MODEL_KEYS` of `.env`) from the next question and
        the next ingestion: the settings change, and every open wiki drops its agents, which
        were built with the old model. `config.settings` takes the values too: the OCR engine
        and the vision model of the ingestion read it at each call."""
        import config

        self.settings = self.settings.with_models(values)
        config.apply_values(values)
        for entry in self._open.values():
            entry.agents = None

    def _build_agents(self, wiki: Wiki) -> chat_service.ChatAgents:
        s = self.settings
        _require("LLM", BASE_URL=s.llm_base_url, API_KEY=s.llm_api_key, MODEL=s.llm_model)
        return chat_service.build_agents(wiki, s.llm_base_url, s.llm_api_key, s.llm_model)

    def verifier_available(self) -> bool:
        """True if the sentence verification can run: a verifier was given, or the
        local NLI packages and model are installed. The local probe runs once."""
        if self._verifier is not None:
            return True
        if self._local_verifier_installed is None:
            self._local_verifier_installed = nli.is_available()
        return self._local_verifier_installed

    def verifier_status(self) -> verifier_install.Status:
        """`installed`, `packages` (the model is missing) or `missing`, for the Maintenance
        screen. A verifier given to the application counts as installed."""
        if self._verifier is not None:
            return "installed"
        return verifier_install.status()

    def refresh_verifier(self) -> None:
        """Forget the probe of the local verifier: the next `verifier_available` looks again,
        so a verifier installed while the server runs is found without a restart."""
        self._local_verifier_installed = None

    def get_verifier(self) -> Verifier:
        """The verifier, built on first use and kept (the model loads once)."""
        if self._verifier is None:
            self._verifier = nli.LocalNliVerifier()
        return self._verifier

    # ── Vector search ────────────────────────────────────────────────────────

    def vectors_status(self) -> vectors_install.Status:
        """`installed`, `packages` (the model is missing), `missing` or `unsupported` (this
        Python does not load SQLite extensions). An embedding model given to the application
        counts as installed."""
        if self._embedder is not None and self._local_vectors_installed is None:
            return "installed"
        return vectors_install.status()

    def vector_search_problem(self, entry: OpenWiki) -> str:
        """Why the chat cannot search this wiki by vectors: `missing` (not installed),
        `unsupported`, or `no-vectors`; "" when it can."""
        embedder = self.get_embedder()
        if embedder is None:
            return "missing" if python_loads_extensions() else "unsupported"
        return "" if vectors_service.counts(entry.wiki, embedder)[0] else "no-vectors"

    def refresh_vectors(self) -> None:
        """Forget the probe of the vector search, after an installation."""
        self._local_vectors_installed = None

    def get_embedder(self) -> Embedder | None:
        """The embedding model, built on first use and kept (its weights load once); None when
        the vector search is not installed. The local probe runs once."""
        if self._embedder is not None:
            return self._embedder
        if self._local_vectors_installed is None:
            self._local_vectors_installed = vectors_install.status() == "installed"
        if self._local_vectors_installed:
            self._embedder = LocalEmbedder()
        return self._embedder

    def update_vectors(self, entry: OpenWiki, progress: Callable[[str], None] | None = None) -> None:
        """Compute the missing vectors of a wiki that asks for them. The caller holds the
        wiki's lock; an operation of `start_operation` ends with this call."""
        vectors_service.update(entry.wiki, self.get_embedder, progress)

    def update_vectors_if_free(self, entry: OpenWiki) -> None:
        """`update_vectors` for a save that does not hold the lock. When an operation holds it,
        nothing is done: that operation ends by computing the vectors that are missing."""
        if entry.busy.acquire(blocking=False):
            try:
                self.update_vectors(entry)
            finally:
                entry.busy.release()

    def ingest_model(self) -> tuple[str, str]:
        """The model and the base URL ingestion uses; no client is built."""
        return self.settings.ingest_model, self.settings.ingest_base_url

    def ingest_llm(self):
        """The client, the model and the base URL ingestion uses.
        Raises `LLMNotConfigured` when a setting is blank."""
        from openai import OpenAI

        s = self.settings
        _require("LLM", BASE_URL=s.ingest_base_url, API_KEY=s.ingest_api_key, MODEL=s.ingest_model)
        return OpenAI(base_url=s.ingest_base_url, api_key=s.ingest_api_key), s.ingest_model, s.ingest_base_url

    def vision_model(self) -> str:
        """The vision model's name; no client is built."""
        return self.settings.vision_model

    def vision(self):
        """The vision model that describes images (`domain.ingestion.describe.Vision`), or
        None when its settings are blank. No request is made."""
        from openai import OpenAI

        from domain.ingestion.describe import Vision

        s = self.settings
        if not (s.vision_base_url.strip() and s.vision_api_key.strip() and s.vision_model.strip()):
            return None
        return Vision(OpenAI(base_url=s.vision_base_url, api_key=s.vision_api_key), s.vision_model)

    # ── Conversations ────────────────────────────────────────────────────────

    def conversation(self, wiki_id: str, conversation_id: str) -> list[Message]:
        return self.conversations.setdefault((wiki_id, conversation_id), [])

    def start_turn(self, turn_id: str, wiki_id: str, turn: Turn,
                   work: Callable[[RunningTurn], AsyncIterator[dict]]) -> RunningTurn:
        """Run `work` in a task, and keep the events it yields. `work` ends with no `done`
        event: the end of the task adds it."""
        key = (wiki_id, turn.conversation_id)
        for old_id in [i for i, r in list(self.running.items()) if r.key == key and r.ended]:
            del self.running[old_id]
        running = self.running[turn_id] = RunningTurn(key, turn.question)

        async def run() -> None:
            try:
                async for event in work(running):
                    running.publish(event)
            except Exception:
                log.exception("The chat turn %s failed", turn_id)
            finally:
                running.end()

        running.task = asyncio.create_task(run())
        return running

    def open_turns(self, wiki_id: str, conversation_id: str) -> list[tuple[str, Message | None, Message | None]]:
        """(turn id, question, answer or None) of each turn of the conversation that has not
        ended. A route calls it from a thread: it reads a copy of each dictionary."""
        key = (wiki_id, conversation_id)
        waiting = [(i, t.question, None) for i, t in list(self.turns.items())
                   if t.wiki_id == wiki_id and t.conversation_id == conversation_id]
        return waiting + [(i, r.question, r.answer) for i, r in list(self.running.items()) if r.key == key and not r.ended]

    def forget_conversation(self, wiki_id: str, conversation_id: str) -> None:
        """Forget the messages of the conversation, and stop its turns."""
        key = (wiki_id, conversation_id)
        self.conversations.pop(key, None)
        for turn_id in [i for i, t in list(self.turns.items()) if (t.wiki_id, t.conversation_id) == key]:
            del self.turns[turn_id]
        for turn_id in [i for i, r in list(self.running.items()) if r.key == key]:
            running = self.running.pop(turn_id)
            if running.task is not None and not running.ended:
                running.task.get_loop().call_soon_threadsafe(running.task.cancel)

    def new_id(self) -> str:
        return uuid.uuid4().hex

    # ── Operations ───────────────────────────────────────────────────────────

    def start_operation(self, entry: OpenWiki | None, work: Callable[[Callable[[str], None]], str],
                        *, lock: threading.Lock | None = None) -> str | None:
        """Run `work(progress)` in a thread under the wiki's lock, or under `lock` for an
        operation that is not of one wiki; return the operation id whose events stream the
        progress, or None when the lock is taken. `work` returns its closing line. The vectors
        of the fragments that `work` wrote are computed before that line."""
        if lock is not None:
            busy = lock
        else:
            assert entry is not None  # an operation that is not of one wiki passes its own `lock`
            busy = entry.busy
        if not busy.acquire(blocking=False):
            return None
        operation = Operation()
        op_id = self.new_id()
        self.operations[op_id] = operation

        def put(line) -> None:
            # A progress line of `base/` (`domain.messages.Message`) is translated here, in
            # the language of the request that started the operation (the thread runs in a
            # copy of its context); any other line goes as it is.
            operation.lines.put(translate_message(line))

        def run() -> None:
            try:
                closing = work(put)
                if entry is not None:
                    self.update_vectors(entry, put)
                operation.lines.put(translate_message(closing))
            except Exception as exc:  # noqa: BLE001 — reported to the page
                text = translate_message(exc.args[0]) if len(exc.args) == 1 else exc
                operation.lines.put(f"❌ {text}")
            finally:
                operation.lines.put(None)
                busy.release()

        # The thread runs in the context of the request, so `_()` writes the lines in its language.
        threading.Thread(target=contextvars.copy_context().run, args=(run,), daemon=True).start()
        return op_id
