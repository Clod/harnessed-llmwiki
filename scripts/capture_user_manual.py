"""Write the screenshots of the user manual (`docs/user_manual/images/`).

    uv run --group web python scripts/capture_user_manual.py            # every shot
    uv run --group web python scripts/capture_user_manual.py --no-model # skip the shots with a chat answer
    uv run --group web python scripts/capture_user_manual.py 06_1       # only the shots whose name starts so

The application runs in this process over copies of `examples/nutrition` and
`examples/nutricion` in `/tmp/llmwiki-manual/wikis`, with a copy of `.env` in
`/tmp/llmwiki-manual`: the example wikis do not change, and the screens show
paths with no user name. The
interface is in English, 1440 × 900. The shots with a chat answer ask the model of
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

IMAGES = _PROJECT_ROOT / "docs" / "user_manual" / "images"
# A fixed, neutral folder: the picker and other screens show the path of the wikis.
WORK = Path("/tmp") / "llmwiki-manual"
VIEWPORT = {"width": 1440, "height": 900}
WIKIS = ("nutrition", "nutricion")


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
def serve(work: Path) -> Iterator[str]:
    """Run the application over copies of the nutrition wikis in `work`; yield its URL."""
    home = work / "wikis"
    for wiki in WIKIS:
        shutil.copytree(_PROJECT_ROOT / "examples" / wiki, home / wiki, ignore=shutil.ignore_patterns(".git"))
    settings = WebSettings.from_env()
    env_file = work / ".env"            # the Settings tab shows this path, not the one of the repository
    if settings.env_file and settings.env_file.is_file():
        shutil.copy(settings.env_file, env_file)
    settings = replace(settings, wiki_path=str(home / "nutrition"), wiki_home=home,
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
    _open(page, f"{url}/w/nutrition/pages/concepts/calcium")


def answer(page: Page, url: str) -> None:
    _open(page, f"{url}/w/nutrition/pages/concepts/calcium")
    ask(page, "How much calcium do adults need each day?", "pre-retrieval")
    page.evaluate("document.getElementById('messages').scrollTop = 0")


def ingest(page: Page, url: str) -> None:
    _open(page, f"{url}/w/nutrition/ingest")


def data(page: Page, url: str) -> None:
    _open(page, f"{url}/w/nutrition/data")


def figure(page: Page, url: str) -> None:
    _open(page, f"{url}/w/nutrition/")
    ask(page, "How much protein do lentils have per 100 g?", "pre-retrieval")
    block = page.locator("#messages .a").last.locator("details.data-tables")
    if block.count():
        block.locator("> summary").click()
    page.evaluate("document.getElementById('messages').scrollTop = 0")


def vocabulary(page: Page, url: str) -> None:
    _open(page, f"{url}/w/nutricion/vocabulary")


def tools(page: Page, url: str) -> None:
    _open(page, f"{url}/w/nutrition/tools")
    section = page.locator("details.domain", has=page.locator(".domain-name", has_text="nutrition"))
    section.locator("> summary").click()
    section.evaluate("e => e.scrollIntoView({block: 'start'})")


def tool_answer(page: Page, url: str) -> None:
    _open(page, f"{url}/w/nutrition/")
    ask(page, "How much protein and fibre do 150 g of lentils and 200 g of skim milk give?", "agent")
    page.locator("#messages .a").last.locator("table").last.scroll_into_view_if_needed()


def maintain(page: Page, url: str) -> None:
    _open(page, f"{url}/w/nutrition/maintain")


def relations(page: Page, url: str) -> None:
    _open(page, f"{url}/w/nutrition/relations")
    page.wait_for_timeout(2500)        # the graph settles


def _edit_page(page: Page, url: str, slug: str, sentence: str) -> None:
    _open(page, f"{url}/w/nutrition/edit/concepts/{slug}")
    body = page.locator("textarea[name=body]")
    body.fill(body.input_value().rstrip() + "\n\n" + sentence + "\n")
    page.locator(".editor-form button.btn-primary").click()
    page.wait_for_load_state("networkidle")


def history(page: Page, url: str) -> None:
    """Two real points first: two pages edited from the Edit screen."""
    _edit_page(page, url, "calcium", "Dairy foods are the main source of calcium in the diet.")
    _edit_page(page, url, "iron", "Vitamin C helps the body absorb nonheme iron.")
    _open(page, f"{url}/w/nutrition/history")


def settings(page: Page, url: str) -> None:
    _open(page, f"{url}/w/nutrition/settings")


def audit(page: Page, url: str) -> None:
    _open(page, f"{url}/w/nutrition/")
    ask(page, "What is heme iron?", "pre-retrieval")
    # The «Criterion» button opens the audit page in a new tab; the shot follows its link here.
    href = page.locator("#audit-buttons a").first.get_attribute("href")
    _open(page, f"{url}{href.split('#', 1)[0]}")


SHOTS = (
    Shot("01_1-picker", False, picker),
    Shot("01_2-read", False, read),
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
    args = parser.parse_args()
    shots = [s for s in SHOTS if (not args.only or any(s.name.startswith(o) for o in args.only))
             and not (args.no_model and s.model)]
    IMAGES.mkdir(parents=True, exist_ok=True)
    i18n.set_language("en")
    shutil.rmtree(WORK, ignore_errors=True)
    with serve(WORK) as url:
        host = url.split("//", 1)[1].split(":", 1)[0]
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            for shot in shots:
                ctx = browser.new_context(viewport=VIEWPORT)
                ctx.add_cookies([{"name": i18n.COOKIE, "value": "en", "domain": host, "path": "/"}])
                ctx.set_default_timeout(30_000)
                page = ctx.new_page()
                shot.take(page, url)
                page.mouse.move(VIEWPORT["width"] - 10, VIEWPORT["height"] - 10)
                page.screenshot(path=str(IMAGES / f"{shot.name}.png"))
                print(f"wrote {shot.name}.png", flush=True)
                ctx.close()
            browser.close()


if __name__ == "__main__":
    main()
