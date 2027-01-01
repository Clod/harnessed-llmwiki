"""The record of the conversations of the answers API: `<wiki>/.llmwiki/conversations.db`.

A company needs to know what its chatbot answered to a user, and with which texts. The
answers API (`web/api.py`) writes each answered question here, and the History screen of the
web interface reads and deletes (`web/routes/conversations.py`). No other module runs SQL on
this file.

The file is apart from the index: the index is rebuilt from the files of the wiki and is
replaced when the wiki goes back to a point, and a conversation cannot be rebuilt.

Two processes use the file at the same time, so each operation opens its own connection,
and each write is one `BEGIN IMMEDIATE` transaction. Reading and deleting never create the
file; only `add_turn` does.

A wiki can come from another person, and so can this file: everything read from it is data.
A stored message with sentence verification (which holds HTML), with a format this code
does not know, or with invalid JSON is reported as unreadable and is never rewritten.
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import re
import sqlite3
import time
from collections.abc import Collection, Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from pydantic import TypeAdapter

from web.state import Message

logger = logging.getLogger(__name__)

RELATIVE_PATH = Path(".llmwiki") / "conversations.db"
SCHEMA_VERSION = 1
MESSAGE_VERSION = 1
BUSY_TIMEOUT = 10.0   # seconds that a connection waits for the lock of another one

# Why a stored message cannot be read (`StoredTurn.problem`).
UNKNOWN_VERSION = "unknown_version"
INVALID = "invalid"
HAS_VERIFICATION = "verification"

_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS conversations (
        id TEXT PRIMARY KEY,
        user_code TEXT,
        started_at TEXT NOT NULL,
        last_at TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS turns (
        conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
        n INTEGER NOT NULL,
        created_at TEXT NOT NULL,
        question TEXT NOT NULL,
        answer TEXT NOT NULL,
        refusal_cause TEXT,
        sources TEXT NOT NULL,
        unsupported_figures TEXT NOT NULL,
        unsupported_count INTEGER NOT NULL,
        input_tokens INTEGER NOT NULL,
        output_tokens INTEGER NOT NULL,
        model TEXT NOT NULL,
        llmwiki_version TEXT NOT NULL,
        wiki_commit TEXT,
        topics TEXT,
        message_version INTEGER NOT NULL,
        message TEXT NOT NULL,
        PRIMARY KEY (conversation_id, n))""",
    "CREATE INDEX IF NOT EXISTS idx_conversations_last_at ON conversations(last_at, id)",
    "CREATE INDEX IF NOT EXISTS idx_conversations_user_code ON conversations(user_code)",
)

_MESSAGE = TypeAdapter(Message)
_NODE_ID = re.compile(r"[A-Za-z]\w*")


class LogError(Exception):
    """The record cannot be used. The text names no question, answer or user code."""


class UnreadableTurn(LogError):
    """A conversation has a stored message that cannot be read."""


def timestamp(moment: datetime) -> str:
    """`moment` as the file stores it: UTC, ISO 8601, with a fixed width, so that the text
    order is the time order."""
    return moment.astimezone(UTC).isoformat(timespec="microseconds")


@dataclass(frozen=True)
class TurnRecord:
    """An answered question, as it is written."""

    question: str
    answer: str                          # the text that the client of the API received
    message: Message                     # the answer as the chat wrote it, with what it read
    refusal_cause: str | None
    sources: dict[str, Any]
    unsupported_figures: list[str]
    model: str
    version: str
    wiki_commit: str | None
    topics: list[str] | None = None      # the roster, when the question named no topic of it


@dataclass(frozen=True)
class StoredTurn:
    n: int
    created_at: str
    question: str
    answer: str
    refusal_cause: str | None
    sources: dict[str, Any]
    unsupported_figures: list[str]
    input_tokens: int
    output_tokens: int
    model: str
    version: str
    wiki_commit: str | None
    topics: list[str] | None
    message: Message | None              # None when it cannot be read
    problem: str = ""                    # why: UNKNOWN_VERSION, INVALID or HAS_VERIFICATION


@dataclass(frozen=True)
class StoredConversation:
    id: str
    user: str | None
    started_at: str
    last_at: str
    turns: tuple[StoredTurn, ...]


@dataclass(frozen=True)
class Filters:
    """What the list and the downloads show. An empty value filters nothing."""

    user: str = ""                       # the exact user code
    text: str = ""                       # in a question or in an answer
    date_from: date | None = None        # days of the time zone of the server, both included
    date_to: date | None = None


@dataclass(frozen=True)
class Summary:
    """A conversation as the list shows it."""

    id: str
    user: str | None
    started_at: str
    last_at: str
    question: str                        # the first one
    answers: int
    refusals: int
    unsupported_figures: int


def _day_start(day: date, days_later: int = 0) -> str | None:
    """The first instant of a day of the time zone of the server; None out of range."""
    try:
        start = datetime.combine(day + timedelta(days=days_later), datetime.min.time())
        return timestamp(start.astimezone())
    except (OverflowError, ValueError, OSError):
        return None


def _where(filters: Filters) -> tuple[str, list[Any]]:
    """The condition on `conversations c` of the filters. The text and the dates apply to one
    same question and answer."""
    conditions, values = [], []
    if filters.user:
        conditions.append("c.user_code = ?")
        values.append(filters.user)
    turn, turn_values = [], []
    if filters.text:
        # `instr` takes `%` and `_` as letters, and `fold` ignores the case also of "É".
        turn.append("(instr(fold(t.question), ?) > 0 OR instr(fold(t.answer), ?) > 0)")
        turn_values += [filters.text.casefold()] * 2
    if filters.date_from and (start := _day_start(filters.date_from)):
        turn.append("t.created_at >= ?")
        turn_values.append(start)
    if filters.date_to and (end := _day_start(filters.date_to, 1)):
        turn.append("t.created_at < ?")
        turn_values.append(end)
    if turn:
        conditions.append("EXISTS (SELECT 1 FROM turns t WHERE t.conversation_id = c.id AND "
                          + " AND ".join(turn) + ")")
        values += turn_values
    return (" WHERE " + " AND ".join(conditions)) if conditions else "", values


def _json(text: Any, default: Any) -> Any:
    try:
        value = json.loads(text)
    except (TypeError, ValueError, RecursionError):
        return default
    return value if isinstance(value, type(default)) else default


def _strings(text: Any) -> list[str]:
    return [str(item) for item in _json(text, [])]


def _number(value: Any) -> int:
    return value if isinstance(value, int) else 0


def read_message(version: Any, text: Any) -> tuple[Message | None, str]:
    """The stored message of an answer, or None and why it cannot be read."""
    if version != MESSAGE_VERSION:
        return None, UNKNOWN_VERSION
    try:
        raw = json.loads(text)
        if not isinstance(raw, dict):
            return None, INVALID
        if raw.get("verification") is not None:
            return None, HAS_VERIFICATION
        message = _MESSAGE.validate_python(raw)
    except (TypeError, ValueError, ArithmeticError, RecursionError):
        # Not chained and not logged: a validation error quotes the text of the file.
        return None, INVALID
    # The audit page reads these keys, and writes the node ids into its diagrams.
    well_formed = message.role == "assistant" and all(
        isinstance(step.get("node"), str) and _NODE_ID.fullmatch(step["node"])
        and isinstance(step.get("attributes"), dict) for step in message.path)
    return (message, "") if well_formed else (None, INVALID)


def _turn(row: sqlite3.Row) -> StoredTurn:
    message, problem = read_message(row["message_version"], row["message"])
    return StoredTurn(
        n=_number(row["n"]), created_at=str(row["created_at"]), question=str(row["question"]),
        answer=str(row["answer"]),
        refusal_cause=None if row["refusal_cause"] is None else str(row["refusal_cause"]),
        sources=_json(row["sources"], {}), unsupported_figures=_strings(row["unsupported_figures"]),
        input_tokens=_number(row["input_tokens"]), output_tokens=_number(row["output_tokens"]),
        model=str(row["model"]), version=str(row["llmwiki_version"]),
        wiki_commit=None if row["wiki_commit"] is None else str(row["wiki_commit"]),
        topics=None if row["topics"] is None else _strings(row["topics"]),
        message=message, problem=problem)


class ConversationLog:
    """The record of one wiki. Every method is synchronous: the API calls it from a thread.

    Every method raises `LogError` or `sqlite3.Error` when the file cannot be used.
    """

    def __init__(self, wiki_path: Path) -> None:
        self.path = Path(wiki_path) / RELATIVE_PATH

    # ── Connections ──────────────────────────────────────────────────────────

    def _connect(self) -> sqlite3.Connection:
        """A connection to the existing file; it does not create one."""
        conn = sqlite3.connect(f"{self.path.resolve().as_uri()}?mode=rw", uri=True, timeout=BUSY_TIMEOUT,
                               isolation_level=None)
        conn.row_factory = sqlite3.Row
        return conn

    @contextlib.contextmanager
    def _open(self) -> Iterator[sqlite3.Connection | None]:
        """A connection to a record with its tables, or None when there is no record."""
        if not self.path.is_file():
            yield None
            return
        conn = self._connect()
        try:
            version = self._version(conn)
            if version == 0:       # an empty file: another process is creating it
                yield None
                return
            conn.execute("PRAGMA foreign_keys=ON")
            conn.execute("PRAGMA secure_delete=ON")   # a deleted text is overwritten in the file
            conn.execute("PRAGMA trusted_schema=OFF")
            conn.create_function("fold", 1, lambda value: str(value).casefold(), deterministic=True)
            yield conn
        finally:
            conn.close()

    def _version(self, conn: sqlite3.Connection) -> int:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        if version > SCHEMA_VERSION:
            raise LogError(f"{self.path} has the format {version}, and this version of llmwiki knows "
                           f"{SCHEMA_VERSION}: it was written by a newer one")
        return version

    def _create(self) -> None:
        """Create the file and its tables when they are missing; only its owner reads it."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with contextlib.suppress(FileExistsError):
            os.close(os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        conn = self._connect()
        try:
            if self._version(conn) == SCHEMA_VERSION:
                return
            # The change of journal mode does not wait for the lock of another connection.
            for attempt in range(50):
                try:
                    conn.execute("PRAGMA journal_mode=WAL")
                    break
                except sqlite3.OperationalError:
                    if attempt == 49:
                        raise
                    time.sleep(0.05)
            conn.execute("BEGIN IMMEDIATE")
            for statement in _SCHEMA:
                conn.execute(statement)
            conn.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
            conn.execute("COMMIT")
        finally:
            conn.close()

    @staticmethod
    def _truncate_wal(conn: sqlite3.Connection) -> None:
        """Move the write-ahead log into the file and empty it: a deleted text must not stay
        in `conversations.db-wal`."""
        if conn.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0]:
            logger.warning("the write-ahead log of the conversations could not be emptied: another "
                           "connection is using it")

    # ── Writing ──────────────────────────────────────────────────────────────

    def add_turn(self, conversation_id: str, user: str | None, record: TurnRecord, *, new: bool,
                 now: datetime) -> bool:
        """Write one answered question, and its conversation when it is `new`, in one
        transaction. False, and nothing written, when the conversation is not new and is no
        longer in the record: it was deleted."""
        message = record.message
        text = _MESSAGE.dump_json(message).decode("utf-8")
        at = timestamp(now)
        self._create()
        with self._open() as conn:
            if conn is None:
                raise LogError(f"{self.path} has no tables")
            conn.execute("BEGIN IMMEDIATE")
            try:
                if new:
                    conn.execute("INSERT INTO conversations (id, user_code, started_at, last_at) VALUES (?, ?, ?, ?)",
                                 (conversation_id, user, at, at))
                elif not conn.execute("UPDATE conversations SET last_at = ? WHERE id = ? AND user_code IS ?",
                                      (at, conversation_id, user)).rowcount:
                    conn.execute("ROLLBACK")
                    return False
                n = conn.execute("SELECT COALESCE(MAX(n), 0) + 1 FROM turns WHERE conversation_id = ?",
                                 (conversation_id,)).fetchone()[0]
                conn.execute(
                    "INSERT INTO turns (conversation_id, n, created_at, question, answer, refusal_cause, sources, "
                    "unsupported_figures, unsupported_count, input_tokens, output_tokens, model, llmwiki_version, "
                    "wiki_commit, topics, message_version, message) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (conversation_id, n, at, record.question, record.answer, record.refusal_cause,
                     json.dumps(record.sources, ensure_ascii=False),
                     json.dumps(record.unsupported_figures, ensure_ascii=False), len(record.unsupported_figures),
                     message.input_tokens, message.output_tokens, record.model, record.version, record.wiki_commit,
                     None if record.topics is None else json.dumps(record.topics, ensure_ascii=False),
                     MESSAGE_VERSION, text))
                conn.execute("COMMIT")
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
        return True

    def _delete(self, condition: str, values: tuple) -> int:
        """Delete the conversations of `condition`, with their turns, and return how many."""
        with self._open() as conn:
            if conn is None:
                return 0
            conn.execute("BEGIN IMMEDIATE")
            count = conn.execute(f"DELETE FROM conversations WHERE {condition}", values).rowcount
            conn.execute("COMMIT")
            self._truncate_wal(conn)
            return count

    def delete(self, conversation_id: str) -> int:
        return self._delete("id = ?", (conversation_id,))

    def delete_user(self, user: str) -> int:
        """Delete every conversation of the exact user code `user`."""
        return self._delete("user_code = ?", (user,))

    def purge(self, cutoff: datetime, keep: Collection[str] = ()) -> int:
        """Delete the conversations whose last message is before `cutoff`, except `keep`."""
        marks = ", ".join("?" * len(keep))
        condition = "last_at < ?" + (f" AND id NOT IN ({marks})" if keep else "")
        return self._delete(condition, (timestamp(cutoff), *keep))

    # ── Reading ──────────────────────────────────────────────────────────────

    def check(self) -> None:
        """Raise when the existing file cannot be used; do nothing when there is none."""
        with self._open() as conn:
            if conn is not None:
                conn.execute("SELECT COUNT(*) FROM conversations")

    def owner(self, conversation_id: str, cutoff: datetime) -> tuple[str | None] | None:
        """The user code of a conversation, in a tuple of one; None when the record has no
        conversation with that id, or its last message is before `cutoff`."""
        if not conversation_id.isascii():
            return None   # no id of the API, and SQLite cannot take a lone surrogate
        with self._open() as conn:
            if conn is None:
                return None
            row = conn.execute("SELECT user_code FROM conversations WHERE id = ? AND last_at >= ?",
                               (conversation_id, timestamp(cutoff))).fetchone()
            return None if row is None else (row["user_code"],)

    def count(self, filters: Filters | None = None) -> int:
        where, values = _where(filters or Filters())
        with self._open() as conn:
            if conn is None:
                return 0
            return conn.execute(f"SELECT COUNT(*) FROM conversations c{where}", values).fetchone()[0]

    def summaries(self, filters: Filters, *, limit: int, offset: int = 0) -> list[Summary]:
        """The conversations of the filters, from the most recent one."""
        where, values = _where(filters)
        with self._open() as conn:
            if conn is None:
                return []
            rows = conn.execute(
                "SELECT c.id, c.user_code, c.started_at, c.last_at, "
                "(SELECT question FROM turns WHERE conversation_id = c.id ORDER BY n LIMIT 1) AS question, "
                "(SELECT COUNT(*) FROM turns WHERE conversation_id = c.id) AS answers, "
                "(SELECT COUNT(refusal_cause) FROM turns WHERE conversation_id = c.id) AS refusals, "
                "(SELECT TOTAL(unsupported_count) FROM turns WHERE conversation_id = c.id) AS figures "
                f"FROM conversations c{where} ORDER BY c.last_at DESC, c.id LIMIT ? OFFSET ?",
                (*values, limit, offset)).fetchall()
        return [Summary(id=str(r["id"]), user=None if r["user_code"] is None else str(r["user_code"]),
                        started_at=str(r["started_at"]), last_at=str(r["last_at"]), question=str(r["question"] or ""),
                        answers=r["answers"], refusals=r["refusals"], unsupported_figures=int(r["figures"]))
                for r in rows]

    def conversation(self, conversation_id: str) -> StoredConversation | None:
        with self._open() as conn:
            if conn is None:
                return None
            head = conn.execute("SELECT id, user_code, started_at, last_at FROM conversations WHERE id = ?",
                                (conversation_id,)).fetchone()
            if head is None:
                return None
            rows = conn.execute(
                "SELECT n, created_at, question, answer, refusal_cause, sources, unsupported_figures, input_tokens, "
                "output_tokens, model, llmwiki_version, wiki_commit, topics, message_version, message "
                "FROM turns WHERE conversation_id = ? ORDER BY n", (conversation_id,)).fetchall()
        return StoredConversation(
            id=str(head["id"]), user=None if head["user_code"] is None else str(head["user_code"]),
            started_at=str(head["started_at"]), last_at=str(head["last_at"]), turns=tuple(_turn(r) for r in rows))

    def history(self, conversation_id: str) -> list[Message] | None:
        """The messages of a conversation, as the chat takes them; None when there is none.

        Raises:
            UnreadableTurn: a conversation is not continued without its whole history.
        """
        stored = self.conversation(conversation_id)
        if stored is None:
            return None
        messages: list[Message] = []
        for turn in stored.turns:
            if turn.message is None:
                raise UnreadableTurn(f"turn {turn.n} of a conversation cannot be read: {turn.problem}")
            messages += [Message("user", turn.question), turn.message]
        return messages

    def export(self, filters: Filters, *, batch: int = 200) -> Iterator[dict[str, Any]]:
        """Every question and answer of the conversations of the filters, from the oldest
        conversation, as the columns of the file. It reads `batch` rows at a time, each batch
        with its own connection: a download runs in several threads."""
        where, values = _where(filters)
        after: tuple[str, str, int] = ("", "", 0)
        while True:
            with self._open() as conn:
                if conn is None:
                    return
                rows = conn.execute(
                    "SELECT c.id AS conversation_id, c.user_code, c.started_at, t.n, t.created_at, t.question, "
                    "t.answer, t.refusal_cause, t.sources, t.unsupported_figures, t.input_tokens, t.output_tokens, "
                    "t.model, t.llmwiki_version, t.wiki_commit, t.topics, t.message_version, t.message "
                    "FROM conversations c JOIN turns t ON t.conversation_id = c.id"
                    f"{where}{' AND' if where else ' WHERE'} (c.started_at, c.id, t.n) > (?, ?, ?) "
                    "ORDER BY c.started_at, c.id, t.n LIMIT ?", (*values, *after, batch)).fetchall()
            if not rows:
                return
            after = (rows[-1]["started_at"], rows[-1]["conversation_id"], rows[-1]["n"])
            for row in rows:
                yield {**dict(row), "sources": _json(row["sources"], {}),
                       "unsupported_figures": _strings(row["unsupported_figures"]),
                       "topics": None if row["topics"] is None else _strings(row["topics"])}
