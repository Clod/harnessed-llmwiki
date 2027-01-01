"""Help: the chapters of the user manual inside the application."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates

from web import manual
from web.deps import get_templates
from web.i18n import _, get_language

router = APIRouter()


def _help(request: Request, templates: Jinja2Templates, number: int) -> HTMLResponse:
    lang = get_language()
    chapters = manual.chapters(lang)
    # With no manual, the page says so and links to the one on GitHub, whatever the number.
    context = {"section": "help", "chapters": chapters, "number": number, "chapter": None,
               "online": f"{manual.GITHUB}docs/{manual.FOLDERS[lang][0]}/README.md"}
    if chapters:
        rendered = manual.render_chapter(lang, number)
        if rendered is None:
            raise HTTPException(status_code=404, detail=_("That chapter does not exist."))
        body, sections = rendered
        context.update(chapter=next(c for c in chapters if c.number == number), body=body, sections=sections)
    return templates.TemplateResponse(request, "help.html", context)


@router.get("/help")
def first_chapter(request: Request, templates: Jinja2Templates = Depends(get_templates)) -> Response:
    if not manual.chapters(get_language()):
        return _help(request, templates, 1)
    return RedirectResponse("/help/1", status_code=303)


@router.get("/help/{number:int}", response_class=HTMLResponse)
def chapter(request: Request, number: int, templates: Jinja2Templates = Depends(get_templates)):
    return _help(request, templates, number)


@router.get("/help/images/{lang}/{file}")
def image(lang: str, file: str):
    path = manual.image_path(lang, file)
    if path is None:
        raise HTTPException(status_code=404, detail=_("The image does not exist."))
    return FileResponse(path)
