"""The Tools screen: every tool the chat can use, active or not in the open wiki, and the
calculation functions behind the tools of each domain. Each domain section has one
checkbox that enables the domain in the wiki (`[domains] enabled` of `wiki_config.toml`)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from domain.extensions import describe_all, domains
from domain.extensions.description import (
    CATEGORY_EXCLUDED,
    EVIDENCE,
    NO_CATEGORY,
    NO_DATASETS,
    NOT_ENABLED,
    REPLACED,
    VERBATIM,
    ToolDescription,
)
from services import settings as wiki_settings
from web.deps import BUSY, get_state, get_templates
from web.i18n import N_
from web.i18n import _
from web.state import AppState

router = APIRouter()


def reason_text(tool: ToolDescription) -> str:
    """Why `tool` is inactive in this wiki, worded in the interface language."""
    return {
        NO_DATASETS: _("The wiki has no data files."),
        REPLACED: _("The data tools of a domain replace it."),
        NO_CATEGORY: _("No data category of the domain meets its requirements."),
        CATEGORY_EXCLUDED: _("The data category of the tool does not meet its requirements."),
        NOT_ENABLED: _("The wiki does not enable this domain."),
    }.get(tool.reason, tool.reason)


def role_text(tool: ToolDescription) -> str:
    """What the code does with the result of `tool`."""
    return {
        EVIDENCE: _("Evidence: the code cites its result as a source."),
        VERBATIM: _("Verbatim: the code appends its result to the answer."),
    }.get(tool.role, _("The code does not cite its result."))


ENABLED_SAVED = N_("Saved. The tools of the domains apply from the next question.")


def _context(state: AppState, wiki_id: str, **extra) -> dict:
    generic, described, unknown = describe_all(state.get_wiki(wiki_id).wiki.path)
    return {"wiki_id": wiki_id, "wikis": state.wiki_options(), "section": "tools",
            "generic": generic, "domains": described, "unknown": unknown,
            "reason_text": reason_text, "role_text": role_text, "message": None, "opened": None, **extra}


@router.get("/w/{wiki_id}/tools", response_class=HTMLResponse)
def tools_page(request: Request, wiki_id: str, state: AppState = Depends(get_state),
               templates: Jinja2Templates = Depends(get_templates)):
    """The generic tools, then one closed section per domain."""
    return templates.TemplateResponse(request, "tools.html", _context(state, wiki_id))


@router.post("/w/{wiki_id}/tools/domains/{name}", response_class=HTMLResponse)
async def domain_enabled_save(request: Request, wiki_id: str, name: str, state: AppState = Depends(get_state),
                              templates: Jinja2Templates = Depends(get_templates)):
    """Enable or disable the domain `name` in the wiki, under the wiki's lock; commit the
    change and drop the cached agents, so that the next question has the new tools."""
    if name not in domains():
        raise HTTPException(status_code=404, detail="unknown domain")
    on = "enabled" in await request.form()
    entry = state.get_wiki(wiki_id)
    if not entry.busy.acquire(blocking=False):
        message = {"kind": "warn", "text": _(BUSY)}
    else:
        try:
            wiki_settings.save_domain_enabled(entry.wiki, name, on)
            state.reset_agents(wiki_id)
            message = {"kind": "notice", "text": _(ENABLED_SAVED)}
        finally:
            entry.busy.release()
    return templates.TemplateResponse(request, "tools.html", _context(state, wiki_id, message=message, opened=name))
