"""Help opens in a new browser tab, and its link keeps the header in one row."""

from __future__ import annotations

import urllib.parse
from dataclasses import replace

import pytest

from tests.web.e2e.server import WIKI_ID

CONCEPT = "concepts/plazo-fijo-uva"
# The tops of what the header holds: one row when they all start above the middle of the bar.
ONE_ROW = """bar => [...bar.querySelectorAll(':scope > *, .tabs a, .bar-right > *')]
    .filter(e => e.getClientRects().length)
    .every(e => e.getBoundingClientRect().top < bar.getBoundingClientRect().top + bar.clientHeight / 2 + 1)"""


@pytest.mark.parametrize("lang", ["en", "es"])
@pytest.mark.parametrize("path", [f"pages/{CONCEPT}", "maintain", "settings"])
def test_help_opens_in_a_new_tab_and_the_header_stays_in_one_row(page, context, live, lang, path):
    context.add_cookies([{"name": "ui_lang", "value": lang, "url": live.url}])
    page.goto(f"{live.url}/w/{WIKI_ID}/{path}")
    bar = page.locator("header.bar")
    assert bar.bounding_box()["height"] <= 50, "the header took two rows"
    assert bar.evaluate(ONE_ROW)
    before = page.url
    with context.expect_page() as opened:
        page.locator(".help-link").click()
    help_page = opened.value
    help_page.wait_for_load_state()
    chapter = {"maintain": 7, "settings": 10}.get(path, 2)
    assert help_page.url == f"{live.url}/help/{chapter}"
    assert page.url == before


@pytest.mark.parametrize("width", [1440, 1366])
@pytest.mark.parametrize("lang", ["en", "es"])
def test_a_long_model_name_does_not_break_the_header_in_two_rows(page, context, live, monkeypatch, lang, width):
    """The name of the model shrinks to the space that the tabs and the Help link leave."""
    state = live.app.state.web
    monkeypatch.setattr(state, "settings", replace(state.settings, llm_model="a-model-with-a-long-name-preview"))
    context.add_cookies([{"name": "ui_lang", "value": lang, "url": live.url}])
    page.set_viewport_size({"width": width, "height": 900})
    page.goto(f"{live.url}/w/{WIKI_ID}/pages/{CONCEPT}")
    bar = page.locator("header.bar")
    assert bar.bounding_box()["height"] <= 50, "the header took two rows"
    assert bar.evaluate(ONE_ROW)
    assert page.locator(".bar-model").bounding_box()["width"] >= 20


def test_help_keeps_the_chapter_in_the_other_language_and_follows_an_anchor(page, context, live):
    page.goto(f"{live.url}/help/2")
    with page.expect_navigation():
        page.locator('.lang-btn[value="en"]').click()
    assert page.url == f"{live.url}/help/2"
    assert page.locator(".prose h1").inner_text().startswith("2. Asking")
    link = page.locator('.help-list ul a').last
    target = urllib.parse.unquote(link.get_attribute("href").removeprefix("#"))
    link.click()
    heading = page.locator(f'[id="{target}"]')
    page.wait_for_function("id => document.getElementById(id).getBoundingClientRect().top < innerHeight", arg=target)
    assert heading.bounding_box()["y"] >= 0
    assert page.evaluate("document.documentElement.scrollHeight <= innerHeight"), "the columns scroll, not the page"


@pytest.mark.parametrize("lang", ["en", "es"])
def test_an_anchor_of_another_chapter_lands_on_its_heading(page, context, live, lang):
    context.add_cookies([{"name": "ui_lang", "value": lang, "url": live.url}])
    anchor = "the-vector-search" if lang == "en" else "la-búsqueda-vectorial"
    page.goto(f"{live.url}/help/7#{anchor}")
    page.wait_for_load_state("networkidle")
    top = page.locator(f'[id="{anchor}"]').bounding_box()["y"]
    column = page.locator(".help-chapter").bounding_box()
    assert column["y"] - 1 <= top < column["y"] + column["height"] / 2, (top, column)
