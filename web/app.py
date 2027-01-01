"""The application factory and the module uvicorn loads.

    uv run --group web uvicorn web.app:app --port 8765
"""

from __future__ import annotations

import html
import urllib.parse
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.datastructures import Headers, MutableHeaders

from domain.tools.db import SchemaMismatchError
from domain.vectors.embedder import Embedder
from domain.verify.verifier import Verifier
from web import i18n
from web.deps import status_label
from web.i18n import _
from web.manual import chapter_of
from web.routes import (
    audit,
    chat,
    conversations,
    datasets,
    history,
    ingest,
    lang,
    pages,
    picker,
    relations,
    tools,
    vocabulary,
    web_page,
)
from web.routes import help as help_screen
from web.routes import settings as wiki_settings
from web.settings import WebSettings
from web.state import AgentsFactory, AppState, UnknownWiki

_HERE = Path(__file__).parent


class InterfaceLanguage:
    """Set the interface language of each request before the route runs, in the context the route, its
    thread-pool call and its templates inherit, and mark the response as varying with what chose it."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request = Request(scope)
        i18n.set_language(i18n.negotiate(request.cookies.get(i18n.COOKIE), request.headers.get("accept-language")))

        async def send_with_vary(message) -> None:
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message).append("Vary", "Cookie, Accept-Language")
            await send(message)

        await self.app(scope, receive, send_with_vary)


# The methods that change nothing: a request with one of them is served whoever sent it.
_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def _from_another_site(headers: Headers) -> bool:
    """Whether a browser says that a page of another origin sent the request.

    `Sec-Fetch-Site` decides when it is present. A browser omits it over plain HTTP to an address
    that is not `localhost`; there the host of `Origin` is compared with `Host`. The scheme is not
    compared, because a proxy can terminate TLS. A request with neither header does not come from
    a page of a current browser (curl, a script)."""
    site = headers.get("sec-fetch-site")
    if site is not None:
        return site not in ("same-origin", "none")
    origin = headers.get("origin")
    if origin is None:
        return False
    return urllib.parse.urlsplit(origin).netloc.lower() != headers.get("host", "").lower()


class SameOrigin:
    """Answer 403 to a request that changes something and that a page of another site sent.

    The application has no authentication: without this check, a form in any page that the user
    visits can delete or change a wiki. It does not cover DNS rebinding (a foreign domain that
    resolves to 127.0.0.1) nor the effects of a GET."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] == "http" and scope["method"] not in _SAFE_METHODS and _from_another_site(Headers(scope=scope)):
            response = PlainTextResponse(_("The request comes from another site and the application refused it."),
                                         status_code=403)
            await response(scope, receive, send)
            return
        await self.app(scope, receive, send)


def current_url(request: Request) -> str:
    """The URL of the page being shown, for the language switch to return to. A
    one-time `notice` is left out: it was written in the language of the action."""
    query = urllib.parse.urlencode([(k, v) for k, v in request.query_params.multi_items() if k != "notice"])
    return request.url.path + (f"?{query}" if query else "")


def unprocessed_sources(request: Request, wiki_id: str) -> tuple[str, ...]:
    """The files of sources/ the warning of the wiki names (`AppState.unprocessed`)."""
    return request.app.state.web.unprocessed(wiki_id)


def nested_sources(request: Request, wiki_id: str) -> tuple[str, ...]:
    """The files of the subfolders of sources/ the warning names (`AppState.nested`)."""
    return request.app.state.web.nested(wiki_id)


def removed_sources(request: Request, wiki_id: str) -> tuple:
    """The deletions the notice of the wiki reports (`AppState.removed`)."""
    return request.app.state.web.removed(wiki_id)


def make_templates() -> Jinja2Templates:
    """The Jinja2 templates with the translation callables installed. They read the
    language of the running request (`web.i18n`), so one environment serves every language."""
    templates = Jinja2Templates(directory=str(_HERE / "templates"))
    templates.env.add_extension("jinja2.ext.i18n")
    templates.env.policies["ext.i18n.trimmed"] = True   # a `{% trans %}` block collapses its whitespace, as the extraction does
    templates.env.install_gettext_callables(i18n.raw_gettext, i18n.raw_ngettext, newstyle=True,  # pyright: ignore[reportAttributeAccessIssue]  # the extension jinja2.ext.i18n adds this method
                                            pgettext=i18n.raw_pgettext, npgettext=i18n.raw_npgettext)
    templates.env.globals.update(languages=i18n.LANGUAGES, status_label=status_label, get_language=i18n.get_language, current_url=current_url,
                                 unprocessed_sources=unprocessed_sources,
                                 nested_sources=nested_sources,
                                 removed_sources=removed_sources, help_chapter=chapter_of)
    return templates


class RevalidatedStaticFiles(StaticFiles):
    """The stylesheets and scripts, sent with ``Cache-Control: no-cache``.

    Without that header a browser reuses a cached file without asking, so a changed
    stylesheet is not seen until the cache expires. With it, the browser revalidates
    each file with its ETag and receives ``304 Not Modified`` when nothing changed.
    """

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response


def create_app(settings: WebSettings | None = None, *, agents_factory: AgentsFactory | None = None,
               verifier: Verifier | None = None, embedder: Embedder | None = None) -> FastAPI:
    """Build an application with its own empty state.

    `agents_factory` builds the chat agents of a wiki; the default builds the real
    ones from the LLM settings. A test passes simulated agents. `verifier` is the
    sentence verifier; the default is the local NLI model when it is installed.
    `embedder` is the embedding model of the vector search; the default is the local one,
    when the vector search is installed.
    """
    app = FastAPI(title="llmwiki")
    app.state.web = AppState(settings or WebSettings.from_env(), agents_factory, verifier, embedder)
    app.state.templates = make_templates()
    app.mount("/static", RevalidatedStaticFiles(directory=str(_HERE / "static")), name="static")
    for module in (picker, pages, chat, audit, conversations, ingest, history, relations, wiki_settings, vocabulary, datasets, tools, lang,
                   web_page, help_screen):
        app.include_router(module.router)
    app.include_router(web_page.images_router)

    # The middleware added last runs first: the refusal of `SameOrigin` is written in the
    # language that `InterfaceLanguage` sets.
    app.add_middleware(SameOrigin)
    app.add_middleware(InterfaceLanguage)

    @app.exception_handler(UnknownWiki)
    async def unknown_wiki(request: Request, exc: UnknownWiki) -> HTMLResponse:
        # A wiki that is not listed, or a folder that stopped being a wiki: never recreated.
        text = html.escape(_("That wiki does not exist: %(wiki)s", wiki=exc.args[0]))
        back = html.escape(_("Back to the list of wikis"))
        return HTMLResponse(f'<!doctype html><meta charset="utf-8"><p>{text}</p><p><a href="/">{back}</a></p>',
                            status_code=404)

    @app.exception_handler(SchemaMismatchError)
    async def schema_mismatch(request: Request, exc: SchemaMismatchError) -> PlainTextResponse:
        # The index of a wiki is older than the schema: say so, not a traceback.
        return PlainTextResponse(_("Cannot open the index of this wiki.") + f"\n\n{exc}", status_code=500)

    return app


app = create_app()
