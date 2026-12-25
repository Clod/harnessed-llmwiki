"""The ingestion of a web page by its address: read it, edit its text, ingest it.

The three routes answer only to htmx (`_from_the_application`): the application does not
check the origin of a request, and `read` makes the server download an address. A form of
another site cannot add the `HX-Request` header."""

from __future__ import annotations

import html

from fastapi import APIRouter, Depends, Form, Header, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from domain.ingestion.web_fetch import WebPageError
from services import ingest as ingest_service
from services import web_page as web_page_service
from web.deps import BUSY, get_state, get_templates
from web.i18n import _, translate_message
from web.render import render_source_markdown
from web.routes.ingest import ingestion_options, summary_line
from web.state import AppState, LLMNotConfigured


def _from_the_application(hx_request: str = Header("")) -> None:
    if hx_request != "true":
        raise HTTPException(status_code=403, detail=_("This request must come from the application."))


router = APIRouter(dependencies=[Depends(_from_the_application)])

# Where the dialog shows an error: the text the user edited stays in the editor.
_IN_THE_DIALOG = {"HX-Retarget": "#web-page-message", "HX-Reswap": "innerHTML"}


def _warning(text: str, headers: dict | None = None) -> HTMLResponse:
    return HTMLResponse(f'<p class="warn" role="alert">{html.escape(text)}</p>', headers=headers)


@router.post("/w/{wiki_id}/web-page/read", response_class=HTMLResponse)
def read(request: Request, wiki_id: str, address: str = Form(""), state: AppState = Depends(get_state),
         templates: Jinja2Templates = Depends(get_templates)):
    """Download the page and return the dialog that edits its text. Nothing is written."""
    entry = state.get_wiki(wiki_id)
    if not address.strip():
        return _warning(_("Enter the address of a web page."))
    try:
        state.ingest_llm()      # without a model, the user would edit the text for nothing
        draft = web_page_service.read_page(entry.wiki, address)
    except LLMNotConfigured as exc:
        return _warning(str(exc))
    except WebPageError as exc:
        return _warning(translate_message(exc.args[0]))
    return templates.TemplateResponse(request, "_web_page_dialog.html", {
        "wiki_id": wiki_id, "draft": draft, "page": draft.page,
        "preview": render_source_markdown(draft.page.markdown, images=False),
        "verifier_available": state.verifier_available()})


@router.post("/w/{wiki_id}/web-page/preview", response_class=HTMLResponse)
def preview(text: str = Form("")):
    """The text as the source view will show it, without its images: loading one would tell
    another site that the user is reading the page."""
    return render_source_markdown(text, images=False)


@router.post("/w/{wiki_id}/web-page/ingest", response_class=HTMLResponse)
def ingest(request: Request, wiki_id: str, url: str = Form(...), title: str = Form(""), text: str = Form(""),
           original: str = Form(""), full_repair: bool = Form(False), verify: bool = Form(False),
           state: AppState = Depends(get_state), templates: Jinja2Templates = Depends(get_templates)):
    """Write the edited text as a source and start its ingestion. On an error the dialog
    stays open, with the text of the user."""
    entry = state.get_wiki(wiki_id)
    if not text.strip():
        return _warning(_("The text is empty."), _IN_THE_DIALOG)
    try:
        client, model, _url = state.ingest_llm()
    except LLMNotConfigured as exc:
        return _warning(str(exc), _IN_THE_DIALOG)
    options = ingestion_options(state, verify)

    def work(progress):
        upload = web_page_service.save_page(entry.wiki, url=url, title=title, text=text, original=original)
        results = ingest_service.ingest_uploads(entry.wiki, [upload], client, model,
                                                full_repair=full_repair, progress=progress, **options)
        state.reset_agents(wiki_id)
        return summary_line(_("Ingestion"), results)

    op_id = state.start_operation(entry, work)
    if op_id is None:
        return _warning(_(BUSY), _IN_THE_DIALOG)
    return templates.TemplateResponse(request, "operation.html", {"wiki_id": wiki_id, "op_id": op_id},
                                      headers={"HX-Trigger": "web-page-started"})
