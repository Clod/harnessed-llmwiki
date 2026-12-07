"""Write the screenshots of the user manual (`docs/user_manual/images/`).

    uv run --group web python scripts/capture_user_manual.py            # every shot
    uv run --group web python scripts/capture_user_manual.py --no-model # skip the shots with a chat answer
    uv run --group web python scripts/capture_user_manual.py 06_1       # only the shots whose name starts so
    uv run --group web python scripts/capture_user_manual.py --lang es  # the Spanish manual (docs/manual_usuario/)

The application runs in this process over copies of `examples/nutrition` and
`examples/nutricion` in `/tmp/llmwiki-manual/wikis`, with a copy of `.env` in
`/tmp/llmwiki-manual`: the example wikis do not change, and the screens show
paths with no user name. With `--lang en` (the default) the interface is in
English and the shots show the wiki `nutrition`. With `--lang es` the interface
is in Spanish and the shots show the wiki `nutricion`. The window is 1440 × 900. The shots with a chat answer ask the model of
`.env`, so their answers are real; the other shots call no model. Running the
script again replaces every image, so the manual follows the interface.

Requires `uv run playwright install chromium`.
"""

from __future__ import annotations

import argparse
import shutil
import socket
import sys
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(_PROJECT_ROOT / "base"), str(_PROJECT_ROOT)]

import uvicorn  # noqa: E402
from playwright.sync_api import Page, expect, sync_playwright  # noqa: E402

from web import i18n  # noqa: E402
from web.app import create_app  # noqa: E402
from web.settings import WebSettings  # noqa: E402

# A fixed, neutral folder: the picker and other screens show the path of the wikis.
WORK = Path("/tmp") / "llmwiki-manual"
VIEWPORT = {"width": 1440, "height": 900}
WIKIS = ("nutrition", "nutricion")


@dataclass(frozen=True)
class Language:
    """What changes between the English and the Spanish manual."""
    images: Path                # the folder of the images
    wiki: str                   # the wiki the shots show
    names: dict[str, str]       # the English name of each shot → its file name
    pages: dict[str, str]       # calcium, iron → the slug of the concept page
    questions: dict[str, str]   # the shot → the question it asks
    search: str                 # the words the search shot types with the switch «Text» on
    sentences: tuple[str, str]  # the sentences the history shot adds to calcium and iron


LANGUAGES = {
    "en": Language(
        images=_PROJECT_ROOT / "docs" / "user_manual" / "images",
        wiki="nutrition",
        names={},
        pages={"calcium": "calcium", "iron": "iron"},
        questions={
            "answer": "How much calcium do adults need each day?",
            "figure": "How much protein do lentils have per 100 g?",
            "tool_answer": "How much protein and fibre do 150 g of lentils and 200 g of skim milk give?",
            "audit": "What is heme iron?",
        },
        search="absorption",
        sentences=("Dairy foods are the main source of calcium in the diet.",
                   "Vitamin C helps the body absorb nonheme iron."),
    ),
    "es": Language(
        images=_PROJECT_ROOT / "docs" / "manual_usuario" / "imagenes",
        wiki="nutricion",
        names={
            "01_1-picker": "01_1-selector", "01_2-read": "01_2-leer", "01_3-search": "01_3-buscar", "02_1-answer": "02_1-respuesta",
            "03_1-ingest": "03_1-ingestar", "04_1-data": "04_1-datos", "04_2-figure": "04_2-cifra",
            "05_1-vocabulary": "05_1-vocabulario", "06_1-tools": "06_1-herramientas",
            "06_2-tool-answer": "06_2-respuesta-herramienta", "07_1-maintain": "07_1-mantener",
            "08_1-relations": "08_1-relaciones", "09_1-history": "09_1-historial",
            "10_1-settings": "10_1-configuracion", "11_1-audit": "11_1-auditoria",
        },
        pages={"calcium": "calcio", "iron": "hierro"},
        questions={
            "answer": "¿Cuánto calcio necesita un adulto por día?",
            "figure": "¿Cuánta proteína tienen las lentejas cada 100 g?",
            "tool_answer": "¿Cuánta proteína y cuánta fibra dan 150 g de lentejas y 200 g de leche descremada?",
            "audit": "¿Qué es el hierro hemo?",
        },
        search="absorción",
        sentences=("Los lácteos son la fuente principal de calcio en la dieta.",
                   "La vitamina C ayuda al cuerpo a absorber el hierro no hemo."),
    ),
}
LANG = LANGUAGES["en"]          # main() sets the language chosen


@dataclass(frozen=True)
class Shot:
    name: str                          # the file name, without .png
    model: bool                        # True: the shot asks the model of .env
    take: Callable[[Page, str], None]  # (page, base URL) → the page as the image shows it


# ── the application, in this process ──────────────────────────────────────────


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@contextmanager
def serve(work: Path, wiki: str) -> Iterator[str]:
    """Run the application over copies of the nutrition wikis in `work`; yield its URL."""
    home = work / "wikis"
    for wiki in WIKIS:
        shutil.copytree(_PROJECT_ROOT / "examples" / wiki, home / wiki, ignore=shutil.ignore_patterns(".git"))
    settings = WebSettings.from_env()
    env_file = work / ".env"            # the Settings tab shows this path, not the one of the repository
    if settings.env_file and settings.env_file.is_file():
        shutil.copy(settings.env_file, env_file)
    settings = replace(settings, wiki_path=str(home / wiki), wiki_home=home,
                       recent_file=work / "recent_wikis.json", env_file=env_file)
    app = create_app(settings)
    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 15
    while not server.started and time.time() < deadline:
        time.sleep(0.05)
    if not server.started:
        raise SystemExit("the application did not start")
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(timeout=10)


# ── helpers ───────────────────────────────────────────────────────────────────


def _open(page: Page, url: str) -> None:
    page.goto(url)
    page.wait_for_load_state("networkidle")


def ask(page: Page, question: str, mode: str | None = None) -> None:
    """Send `question` in the chat of the reading screen and wait for the whole answer."""
    if mode:
        page.locator("#mode").select_option(mode)
    box = page.locator("#composer textarea")
    box.fill(question)
    answers = page.locator("#messages .a").count()
    box.press("Enter")
    expect(page.locator("#messages .a")).to_have_count(answers + 1, timeout=30_000)
    page.wait_for_function(
        "() => !document.querySelector('#messages .typing')"
        " && document.querySelector('#messages .meta:last-of-type')?.textContent.trim()",
        timeout=240_000)
    text = page.locator("#messages .a").last.inner_text()
    if any(m in text for m in ("status_code: 4", "status_code: 5", "Traceback", "failed with exception")):
        raise SystemExit("the chat turn failed; an image of an error is not written")
    page.wait_for_timeout(500)


# ── the shots, by chapter ─────────────────────────────────────────────────────


def picker(page: Page, url: str) -> None:
    _open(page, f"{url}/")


def read(page: Page, url: str) -> None:
    _open(page, f"{url}/w/{LANG.wiki}/pages/concepts/{LANG.pages['calcium']}")


def search(page: Page, url: str) -> None:
    """The index open, the switch «Text» on and the list of the pages whose text has the words."""
    _open(page, f"{url}/w/{LANG.wiki}/pages/concepts/{LANG.pages['calcium']}")
    if page.locator("#index-btn").get_attribute("aria-pressed") != "true":
        page.locator("#index-btn").click()
    page.locator("#index-mode").check()
    page.locator("#index-search").fill(LANG.search)
    expect(page.locator("#search-results a").first).to_be_visible()
    page.locator("#index-search").blur()          # the focus shows the help text over the list
    page.wait_for_timeout(500)                     # the help text fades out


def answer(page: Page, url: str) -> None:
    _open(page, f"{url}/w/{LANG.wiki}/pages/concepts/{LANG.pages['calcium']}")
    ask(page, LANG.questions["answer"], "pre-retrieval")
    page.evaluate("document.getElementById('messages').scrollTop = 0")


def ingest(page: Page, url: str) -> None:
    _open(page, f"{url}/w/{LANG.wiki}/ingest")


def data(page: Page, url: str) -> None:
    _open(page, f"{url}/w/{LANG.wiki}/data")


def figure(page: Page, url: str) -> None:
    _open(page, f"{url}/w/{LANG.wiki}/")
    ask(page, LANG.questions["figure"], "pre-retrieval")
    block = page.locator("#messages .a").last.locator("details.data-tables")
    if block.count():
        block.locator("> summary").click()
    page.evaluate("document.getElementById('messages').scrollTop = 0")


def vocabulary(page: Page, url: str) -> None:
    _open(page, f"{url}/w/nutricion/vocabulary")


def tools(page: Page, url: str) -> None:
    _open(page, f"{url}/w/{LANG.wiki}/tools")
    section = page.locator("details.domain", has=page.locator(".domain-name", has_text="nutrition"))
    section.locator("> summary").click()
    section.evaluate("e => e.scrollIntoView({block: 'start'})")


def tool_answer(page: Page, url: str) -> None:
    _open(page, f"{url}/w/{LANG.wiki}/")
    ask(page, LANG.questions["tool_answer"], "agent")
    page.locator("#messages .a").last.locator("table").last.scroll_into_view_if_needed()


def maintain(page: Page, url: str) -> None:
    _open(page, f"{url}/w/{LANG.wiki}/maintain")


def relations(page: Page, url: str) -> None:
    _open(page, f"{url}/w/{LANG.wiki}/relations")
    page.wait_for_timeout(2500)        # the graph settles


def _edit_page(page: Page, url: str, slug: str, sentence: str) -> None:
    _open(page, f"{url}/w/{LANG.wiki}/edit/concepts/{slug}")
    body = page.locator("textarea[name=body]")
    body.fill(body.input_value().rstrip() + "\n\n" + sentence + "\n")
    page.locator(".editor-form button.btn-primary").click()
    page.wait_for_load_state("networkidle")


def history(page: Page, url: str) -> None:
    """Two real points first: two pages edited from the Edit screen."""
    _edit_page(page, url, LANG.pages["calcium"], LANG.sentences[0])
    _edit_page(page, url, LANG.pages["iron"], LANG.sentences[1])
    _open(page, f"{url}/w/{LANG.wiki}/history")


def settings(page: Page, url: str) -> None:
    _open(page, f"{url}/w/{LANG.wiki}/settings")


def audit(page: Page, url: str) -> None:
    _open(page, f"{url}/w/{LANG.wiki}/")
    ask(page, LANG.questions["audit"], "pre-retrieval")
    # The «Criterion» button opens the audit page in a new tab; the shot follows its link here.
    href = page.locator("#audit-buttons a").first.get_attribute("href")
    _open(page, f"{url}{href.split('#', 1)[0]}")


SHOTS = (
    Shot("01_1-picker", False, picker),
    Shot("01_2-read", False, read),
    Shot("01_3-search", False, search),
    Shot("02_1-answer", True, answer),
    Shot("03_1-ingest", False, ingest),
    Shot("04_1-data", False, data),
    Shot("04_2-figure", True, figure),
    Shot("05_1-vocabulary", False, vocabulary),
    Shot("06_1-tools", False, tools),
    Shot("06_2-tool-answer", True, tool_answer),
    Shot("07_1-maintain", False, maintain),
    Shot("08_1-relations", False, relations),
    Shot("09_1-history", False, history),
    Shot("10_1-settings", False, settings),
    Shot("11_1-audit", True, audit),
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    parser.add_argument("only", nargs="*", help="take only the shots whose name starts with one of these")
    parser.add_argument("--no-model", action="store_true", help="skip the shots that ask the model")
    parser.add_argument("--lang", choices=sorted(LANGUAGES), default="en", help="the language of the manual")
    args = parser.parse_args()
    global LANG
    LANG = LANGUAGES[args.lang]
    shots = [s for s in SHOTS if (not args.only or any(s.name.startswith(o) for o in args.only))
             and not (args.no_model and s.model)]
    LANG.images.mkdir(parents=True, exist_ok=True)
    i18n.set_language(args.lang)
    shutil.rmtree(WORK, ignore_errors=True)
    with serve(WORK, LANG.wiki) as url:
        host = url.split("//", 1)[1].split(":", 1)[0]
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            for shot in shots:
                ctx = browser.new_context(viewport=VIEWPORT)
                ctx.add_cookies([{"name": i18n.COOKIE, "value": args.lang, "domain": host, "path": "/"}])
                ctx.set_default_timeout(30_000)
                page = ctx.new_page()
                shot.take(page, url)
                page.mouse.move(VIEWPORT["width"] - 10, VIEWPORT["height"] - 10)
                name = LANG.names.get(shot.name, shot.name)
                page.screenshot(path=str(LANG.images / f"{name}.png"))
                print(f"wrote {name}.png", flush=True)
                ctx.close()
            browser.close()


if __name__ == "__main__":
    main()
