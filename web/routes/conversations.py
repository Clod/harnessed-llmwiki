"""The conversations of the answers API, as the History screen shows them: the list with its
filters, the audit of a conversation, the deletions and the downloads.

The record is `web/conversation_log.py`; the answers API writes it. Reading here never
creates its file.

A user code or a searched text never travels in a URL: the web server writes each URL to its
log. The filters, the downloads and the deletion by code are therefore POST requests.
"""

from __future__ import annotations

import csv
import io
import json
import logging
import sqlite3
from collections.abc import Iterator, Mapping
from datetime import date, datetime

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse
from fastapi.templating import Jinja2Templates

from domain.chat.config import load_config
from domain.wiki_settings import read_conversations_config
from services.wiki import list_pages
from web.conversation_log import (
    HAS_VERIFICATION,
    INVALID,
    UNKNOWN_VERSION,
    ConversationLog,
    Filters,
    LogError,
    StoredConversation,
    StoredTurn,
)
from web.deps import MODE_LABELS, get_state, get_templates, page_context
from web.i18n import N_, _, format_number
from web.notices import notice_query
from web.routes.audit import turn_diagrams, turn_view
from web.state import AppState

logger = logging.getLogger(__name__)
router = APIRouter()

PAGE_SIZE = 50
UNUSABLE = (LogError, sqlite3.Error, OSError)

_PROBLEMS = {
    UNKNOWN_VERSION: N_("This answer was recorded in a format that this version does not know. It is not shown, "
                        "and it is not deleted."),
    INVALID: N_("The recorded data of this answer cannot be read. It is not shown, and it is not deleted."),
    HAS_VERIFICATION: N_("The recorded data of this answer holds HTML that llmwiki does not write. It is not "
                         "shown, and it is not deleted."),
}

# The columns of the downloads, in order: the name in the file and the key of `ConversationLog.export`.
COLUMNS = (("conversation_id", "conversation_id"), ("turn", "n"), ("date", "created_at"), ("user", "user_code"),
           ("question", "question"), ("answer", "answer"), ("refusal_cause", "refusal_cause"),
           ("unsupported_figures", "unsupported_figures"), ("sources", "sources"),
           ("input_tokens", "input_tokens"), ("output_tokens", "output_tokens"), ("model", "model"),
           ("llmwiki_version", "llmwiki_version"), ("wiki_commit", "wiki_commit"))
# A spreadsheet runs a cell that starts with one of these as a formula.
_FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r", "\n")


def _log(state: AppState, wiki_id: str) -> ConversationLog:
    return ConversationLog(state.get_wiki(wiki_id).wiki.path)


def _day(text: str) -> date | None:
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def filters_from(form: Mapping[str, str]) -> Filters:
    """The filters of a form. The user code is compared as written."""
    return Filters(user=form.get("user", ""), text=form.get("text", "").strip(),
                   date_from=_day(form.get("from", "")), date_to=_day(form.get("to", "")))


def local_time(stamp: str) -> str:
    """A stored date in the time zone of the server, as the screen shows it."""
    try:
        return datetime.fromisoformat(stamp).astimezone().strftime("%Y-%m-%d %H:%M")
    except (ValueError, OverflowError, OSError):
        return stamp


def section(state: AppState, wiki_id: str, filters: Filters | None = None, page: int = 1) -> dict | None:
    """The context of the section of History, or None when the screen has no section: the
    record is disabled and holds nothing."""
    filters = filters or Filters()
    wiki = state.get_wiki(wiki_id).wiki
    enabled = load_config(wiki.path).conversations.enabled
    try:
        read_conversations_config(wiki.path)
        config_error = ""
    except ValueError as exc:
        config_error = str(exc)
    log = ConversationLog(wiki.path)
    context = {"enabled": enabled, "config_error": config_error, "filters": filters, "error": False,
               "rows": [], "total": 0, "page": 1, "pages": 1, "code_total": 0, "local_time": local_time}
    try:
        stored = log.count()
        if not stored and not enabled and not config_error:
            return None
        total = log.count(filters)
        pages = max(1, -(-total // PAGE_SIZE))
        page = min(max(1, page), pages)
        context.update(stored=stored, total=total, page=page, pages=pages,
                       rows=log.summaries(filters, limit=PAGE_SIZE, offset=(page - 1) * PAGE_SIZE),
                       code_total=log.count(Filters(user=filters.user)) if filters.user else 0)
    except UNUSABLE as exc:
        logger.error("the record of the conversations cannot be read: %s: %s", type(exc).__name__, exc)
        context["error"] = True
    return context


def _back(wiki_id: str, key: str, **values) -> RedirectResponse:
    return RedirectResponse(f"/w/{wiki_id}/history?{notice_query(key, **values)}#conversations", status_code=303)


# ── Downloads ────────────────────────────────────────────────────────────────

def _cell(value) -> str:
    if isinstance(value, list):
        value = ", ".join(value)
    elif isinstance(value, dict):   # the sources: the ids of the pages
        pages = value.get("pages")
        value = ", ".join(str(p.get("id", "")) for p in pages if isinstance(p, dict)) if isinstance(pages, list) else ""
    text = "" if value is None else str(value)
    return "'" + text if text.startswith(_FORMULA_STARTS) else text


def _csv_lines(log: ConversationLog, filters: Filters) -> Iterator[bytes]:
    out = io.StringIO()
    writer = csv.writer(out)

    def line(cells) -> bytes:
        out.seek(0)
        out.truncate()
        writer.writerow(cells)
        return out.getvalue().encode("utf-8", "replace")

    # The byte order mark tells a spreadsheet that the file is UTF-8.
    yield "﻿".encode() + line(name for name, _key in COLUMNS)
    for row in log.export(filters):
        yield line(_cell(row[key]) for _name, key in COLUMNS)


def _json_lines(log: ConversationLog, filters: Filters) -> Iterator[bytes]:
    for row in log.export(filters):
        try:
            message = json.loads(row["message"])
        except (TypeError, ValueError, RecursionError):
            message = str(row["message"])
        record = {name: row[key] for name, key in COLUMNS}
        record.update(topics=row["topics"], message_version=row["message_version"], message=message)
        yield (json.dumps(record, ensure_ascii=False, default=str) + "\n").encode("utf-8", "replace")


def _download(state: AppState, wiki_id: str, form: Mapping[str, str], lines, name: str, media: str):
    log = _log(state, wiki_id)
    try:
        log.check()   # an error in the middle of the download could not be told
    except UNUSABLE:
        return _back(wiki_id, "conversations-unusable")
    return StreamingResponse(lines(log, filters_from(form)), media_type=media, headers={
        "Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"})


async def _form(request: Request) -> dict[str, str]:
    return {key: str(value) for key, value in (await request.form()).items()}


@router.post("/w/{wiki_id}/conversations.csv")
def download_csv(wiki_id: str, form: dict = Depends(_form), state: AppState = Depends(get_state)):
    """One row per answer of the conversations of the filters."""
    return _download(state, wiki_id, form, _csv_lines, "conversations.csv", "text/csv; charset=utf-8")


@router.post("/w/{wiki_id}/conversations.jsonl")
def download_json_lines(wiki_id: str, form: dict = Depends(_form), state: AppState = Depends(get_state)):
    """One line per answer, with the whole record."""
    return _download(state, wiki_id, form, _json_lines, "conversations.jsonl", "application/jsonl; charset=utf-8")


# ── Deletions ────────────────────────────────────────────────────────────────

def _confirm(request: Request, templates: Jinja2Templates, wiki_id: str, **context):
    return templates.TemplateResponse(request, "_conversations_confirm.html", {"wiki_id": wiki_id, **context})


@router.post("/w/{wiki_id}/conversations/by-code/confirm", response_class=HTMLResponse)
def delete_code_confirm(request: Request, wiki_id: str, user: str = Form(""), state: AppState = Depends(get_state),
                        templates: Jinja2Templates = Depends(get_templates)):
    try:
        count = _log(state, wiki_id).count(Filters(user=user)) if user else 0
    except UNUSABLE:
        count = 0
    return _confirm(request, templates, wiki_id, count=count, user=user, conversation_id="")


def _deleted(wiki_id: str, delete) -> RedirectResponse:
    try:
        count = delete()
    except UNUSABLE as exc:
        logger.error("the conversations could not be deleted: %s: %s", type(exc).__name__, exc)
        return _back(wiki_id, "conversations-unusable")
    return _back(wiki_id, "conversations-deleted", n=count)


@router.post("/w/{wiki_id}/conversations/by-code/delete")
def delete_code(wiki_id: str, user: str = Form(""), state: AppState = Depends(get_state)):
    """Delete every conversation of the exact user code."""
    log = _log(state, wiki_id)
    return _deleted(wiki_id, lambda: log.delete_user(user) if user else 0)


@router.get("/w/{wiki_id}/conversations/{conversation_id}/confirm", response_class=HTMLResponse)
def delete_confirm(request: Request, wiki_id: str, conversation_id: str, state: AppState = Depends(get_state),
                   templates: Jinja2Templates = Depends(get_templates)):
    state.get_wiki(wiki_id)
    return _confirm(request, templates, wiki_id, count=1, user="", conversation_id=conversation_id)


@router.post("/w/{wiki_id}/conversations/{conversation_id}/delete")
def delete_one(wiki_id: str, conversation_id: str, state: AppState = Depends(get_state)):
    log = _log(state, wiki_id)
    return _deleted(wiki_id, lambda: log.delete(conversation_id))


# ── The audit of a recorded conversation ─────────────────────────────────────

def _conversation(state: AppState, wiki_id: str, conversation_id: str) -> StoredConversation:
    try:
        found = _log(state, wiki_id).conversation(conversation_id)
    except UNUSABLE as exc:
        logger.error("the record of the conversations cannot be read: %s: %s", type(exc).__name__, exc)
        raise HTTPException(status_code=500, detail=_("The conversations could not be read. The log of the "
                                                      "server has the reason.")) from exc
    if found is None or not found.turns:
        raise HTTPException(status_code=404, detail=_("That conversation does not exist."))
    return found


def _record(turn: StoredTurn) -> dict:
    """What the record adds to the audit of an answer."""
    pages = turn.sources.get("pages")
    return {"date": local_time(turn.created_at), "model": turn.model, "version": turn.version,
            "commit": turn.wiki_commit or "", "sent": turn.answer, "refusal": turn.refusal_cause or "",
            "sources": [str(p.get("id", "")) for p in pages if isinstance(p, dict)] if isinstance(pages, list) else [],
            "figures": turn.unsupported_figures}


@router.get("/w/{wiki_id}/conversations/{conversation_id}", response_class=HTMLResponse)
def conversation_audit(request: Request, wiki_id: str, conversation_id: str, state: AppState = Depends(get_state),
                       templates: Jinja2Templates = Depends(get_templates)):
    """The audit page of a recorded conversation. It does not change the conversation that
    the reading screen shows."""
    wiki = state.get_wiki(wiki_id).wiki
    found = _conversation(state, wiki_id, conversation_id)
    pages = set(list_pages(wiki))
    turns = []
    for number, stored in enumerate(found.turns, start=1):
        if stored.message is None:
            view = {"n": number, "question": stored.question, "passages": [], "problem": _(_PROBLEMS[stored.problem]),
                    "tokens": {k: format_number(v) for k, v in
                               (("input", stored.input_tokens), ("output", stored.output_tokens))}}
        else:
            view = turn_view(wiki, wiki_id, number, stored.question, stored.message,
                             topics=lambda topics=stored.topics: topics, pages=pages)
        view["record"] = _record(stored)
        turns.append(view)
    readable = [(number, t.message) for number, t in enumerate(found.turns, start=1) if t.message is not None]
    selected, last = readable[-1] if readable else (0, None)
    context = page_context(state, wiki_id, "", section="history")
    context.update(
        help_section="audit",   # the tab is History, and the chapter is the one of the audit page
        turns=turns, selected=selected, n=selected, diagrams=turn_diagrams(last) if last else [],
        mode_labels=list(dict.fromkeys(MODE_LABELS[m.mode] for _n, m in readable if m.mode in MODE_LABELS)),
        conversation_id=conversation_id, audit_base=f"/w/{wiki_id}/conversations/{conversation_id}",
        recorded={"user": found.user, "started": local_time(found.started_at)})
    return templates.TemplateResponse(request, "audit.html", context)


@router.get("/w/{wiki_id}/conversations/{conversation_id}/diagram/{n}", response_class=HTMLResponse)
def conversation_diagram(request: Request, wiki_id: str, conversation_id: str, n: int,
                         state: AppState = Depends(get_state), templates: Jinja2Templates = Depends(get_templates)):
    turns = _conversation(state, wiki_id, conversation_id).turns
    message = turns[n - 1].message if 1 <= n <= len(turns) else None
    if message is None:
        raise HTTPException(status_code=404, detail=_("That answer does not exist."))
    return templates.TemplateResponse(request, "_audit_diagrams.html", {"n": n, "diagrams": turn_diagrams(message)})
