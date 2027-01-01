"""Playwright flow of the text search of the index column: the "Text" switch turns the
one box from the title filter into a search of the text of the pages."""

from __future__ import annotations

from playwright.sync_api import expect

from tests.web.e2e.server import WIKI_ID


def test_the_text_switch_searches_the_pages_and_keeps_the_search(page, live):
    page.goto(f"{live.url}/w/{WIKI_ID}/home")
    if page.locator("#index-btn").get_attribute("aria-pressed") != "true":
        page.locator("#index-btn").click()
    box, switch = page.locator("#index-search"), page.locator("#index-mode")
    plazo = page.locator("#search-results a[href$='/pages/concepts/plazo-fijo']")

    # Switch off: the title filter. No title contains "tasa", so "Plazo fijo" is hidden.
    box.fill("tasa")
    expect(page.locator("#index-groups a[href$='/pages/concepts/plazo-fijo']")).to_be_hidden()

    # Switch on: the list replaces the index and finds "Plazo fijo" by its text, once.
    switch.check()
    expect(box).to_have_attribute("placeholder", "Buscar en texto…")
    expect(plazo).to_have_count(1)
    expect(page.locator("#index-groups")).to_be_hidden()
    expect(plazo.locator("mark").first).to_have_text("tasa")

    # Switch off again: back to the index filtered by title, where no title has "tasa".
    switch.uncheck()
    expect(page.locator("#search-results")).to_be_hidden()
    expect(page.locator("#index-groups")).to_have_js_property("hidden", False)
    expect(page.locator("#index-groups .index-group").first).to_be_hidden()

    # A page opened from the list shows the same search.
    switch.check()
    plazo.click()
    expect(page).to_have_url(f"{live.url}/w/{WIKI_ID}/pages/concepts/plazo-fijo")
    expect(page.locator("#index-mode")).to_be_checked()
    expect(page.locator("#index-search")).to_have_value("tasa")
    expect(page.locator("#search-results a[href$='/pages/concepts/plazo-fijo']")).to_have_count(1)

    # No page with every word: the widened note. Emptying the box brings the index back.
    page.locator("#index-search").fill("tasa caución mensual")
    expect(page.locator("#search-results .search-note")).to_contain_text("Ninguna página contiene todas las palabras")
    page.locator("#index-search").fill("")
    expect(page.locator("#index-groups")).to_be_visible()
    expect(page.locator("#search-results")).to_be_hidden()


def test_the_title_filter_ignores_accents(page, live):
    page.goto(f"{live.url}/w/{WIKI_ID}/home")
    if page.locator("#index-btn").get_attribute("aria-pressed") != "true":
        page.locator("#index-btn").click()
    link = page.locator("#index-groups a[href$='/pages/concepts/cauciones-bursatiles']")
    for query in ("cauciones bursatiles", "Cauciones BURSÁTILES"):
        page.locator("#index-search").fill(query)
        expect(link).to_be_visible()
