"""The images of a web page: which ones the text has, their download and their place in the
edited text. The download is replaced; no test uses the network."""

from __future__ import annotations

import io

import pytest
from PIL import Image

from domain.ingestion import web_images
from domain.ingestion.web_fetch import WebPageError
from domain.ingestion.web_images import download_images, downloaded_images, place_images
from domain.ingestion.web_page import MAX_IMAGES, PageImage
from tests.web.test_web_page import P, extract

HOST = "https://ejemplo.org"


def picture(width=300, height=200, kind="PNG", color="red") -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (width, height), color).save(out, kind)
    return out.getvalue()


def image(n=1, *, text="", line="", line_n=0, after="", after_n=0):
    return PageImage(f"{HOST}/{n}.png", text, line, line_n, after, after_n)


# ── The images of the text ───────────────────────────────────────────────────

@pytest.mark.parametrize("attributes,address", [
    ('src="/a.png"', "/a.png"),
    ('src="data:image/gif;base64,R0" data-src="/real.png"', "/real.png"),
    ('src="/s.png" srcset="/m.png 640w, /l.png 1280w, /xl.png 4000w"', "/l.png"),
    ('src="/s.png" srcset="/s.png 1x, /d.png 2x"', "/d.png"),
    ('src="/s.png" data-srcset="/w_640,c_fit/a.png 640w, /w_900,c_fit/a.png 900w"', "/w_900,c_fit/a.png"),
])
def test_the_address_of_an_image_is_the_one_of_its_best_size(attributes, address):
    (found,) = extract(f'<img {attributes} alt="Un gráfico">').images
    assert found.address == HOST + address and found.text == "Un gráfico"


def test_the_images_outside_the_text_the_icons_and_the_repeated_ones_are_left_out():
    result = extract('<img src="/a.png" alt="Uno"><p><img src="/i.png" alt="Ícono" width="16"></p>'
                     '<p><img src="/a.png" alt="Otra vez"></p><img src="data:image/png;base64,xx" alt="Sin dirección">',
                     head="")
    assert [i.address for i in result.images] == [f"{HOST}/a.png"] and result.small_images == 1


def test_an_image_without_text_leaves_no_line_and_names_the_text_before_it():
    plain = extract("<h2>Dosis</h2><p>Depende de la edad.</p><p>Otra oración del artículo.</p>")
    result = extract('<h2>Dosis</h2><p>Depende de la edad.</p><p><img src="/a.png"></p><p>Otra oración del artículo.</p>')
    assert result.markdown == plain.markdown
    (found,) = result.images
    assert (found.line, found.after) == ("", "Depende de la edad.")


@pytest.mark.parametrize("block", ['<div class="photo"><img src="/a.png"></div>',
                                   '<div><a href="/a"><picture><source srcset="/a.webp"><img src="/a.png"></picture></a></div>'])
def test_an_image_alone_in_a_block_is_found(block):
    """The extraction loses the text of a `<div>` that holds nothing else."""
    result = extract(f"<p>Depende de la edad.</p>{block}<p>Otra oración del artículo.</p>")
    assert [(i.address, i.after) for i in result.images] == [(f"{HOST}/a.png", "Depende de la edad.")]


def test_the_number_of_images_has_a_maximum():
    result = extract("".join(f'<p><img src="/{n}.png" alt="Gráfico {n}"></p>' for n in range(MAX_IMAGES + 3)))
    assert len(result.images) == MAX_IMAGES and result.more_images == 3


# ── The download ─────────────────────────────────────────────────────────────

def test_the_images_are_downloaded_with_a_thumbnail(tmp_path):
    files = {f"{HOST}/1.png": picture(900, 600), f"{HOST}/2.png": picture(kind="JPEG"),
             f"{HOST}/3.png": picture(50, 300), f"{HOST}/4.png": b"<svg onload='x()'/>",
             f"{HOST}/6.png": picture()[:200]}

    def fetch(address, **limits):
        assert limits["max_bytes"] and limits["max_seconds"]
        if address not in files:
            raise WebPageError("404")
        return files[address]

    result = download_images([image(n) for n in range(1, 7)], tmp_path, fetch=fetch)
    # The name says .png: the format is the one of the contents.
    assert [(i.n, i.file, i.width, i.height) for i in result.images] == [(1, "1.png", 900, 600), (2, "2.jpg", 300, 200)]
    assert (result.small, result.failed) == (1, 3)
    with Image.open(tmp_path / "1-thumbnail.webp") as thumbnail:
        assert thumbnail.size == (320, 213)
    assert downloaded_images(tmp_path) == list(result.images)
    assert (tmp_path / "1.png").read_bytes() == files[f"{HOST}/1.png"]


@pytest.mark.parametrize("limit,value", [("MAX_TOTAL_BYTES", 10), ("MAX_TOTAL_SECONDS", 0), ("MAX_PIXELS", 100)])
def test_the_limits_of_the_download(tmp_path, monkeypatch, limit, value):
    monkeypatch.setattr(web_images, limit, value)
    result = download_images([image()], tmp_path, fetch=lambda address, **_: picture())
    assert result.images == () and result.failed == 1


# ── The place in the edited text ─────────────────────────────────────────────

LINE = "[Imagen no incluida: Dosis]"


def test_a_chosen_image_takes_the_place_of_its_line():
    text = f"Uno.\n\n{LINE}\n\nDos {LINE} tres."
    first, second = image(text="Dosis", line=LINE), image(2, text="Dosis", line=LINE, line_n=1)
    assert place_images(text, [(first, "x/1.png")]) == f"Uno.\n\n![Dosis](x/1.png)\n\nDos {LINE} tres."
    assert place_images(text, [(second, "x/2.png")]) == f"Uno.\n\n{LINE}\n\nDos ![Dosis](x/2.png) tres."
    both = place_images(text, [(first, "x/1.png"), (second, "x/2.png")])
    assert both == "Uno.\n\n![Dosis](x/1.png)\n\nDos ![Dosis](x/2.png) tres."


def test_the_images_of_one_figure_share_its_line():
    chosen = [(image(n, text="Dosis", line=LINE), f"x/{n}.png") for n in (1, 2)]
    assert place_images(f"Uno.\n\n{LINE}\n\nDos.", chosen) == "Uno.\n\n![Dosis](x/1.png)\n\n![Dosis](x/2.png)\n\nDos."


def test_an_image_without_its_line_goes_after_the_text_before_it_or_at_the_end():
    lost = image(text="Dosis", line=LINE, after="Uno.")
    assert place_images("Uno.\n\nEl gráfico dice 1000 mg.", [(lost, "x/1.png")]) \
        == "Uno.\n\n![Dosis](x/1.png)\n\nEl gráfico dice 1000 mg."
    assert place_images("Otro texto.", [(lost, "x/1.png")]) == "Otro texto.\n\n![Dosis](x/1.png)"
    repeated = image(after="Uno.", after_n=1)
    assert place_images("Uno.\n\nDos.\n\nUno.\n\nTres.", [(repeated, "x/1.png")]) \
        == "Uno.\n\nDos.\n\nUno.\n\n![](x/1.png)\n\nTres."


def test_an_image_of_a_table_goes_after_the_table():
    text = f"| a | b |\n|---|---|\n| {LINE} | 1 |\n| c | 2 |\n\nFin."
    assert place_images(text, [(image(text="Dosis", line=LINE), "x/1.png")]) \
        == "| a | b |\n|---|---|\n| Dosis | 1 |\n| c | 2 |\n\n![Dosis](x/1.png)\n\nFin."


def test_the_places_of_a_page_that_was_not_edited_are_found():
    """From the extraction to the text: the images with a line and without one, in their order."""
    result = extract(f'<p>Uno.</p><figure><img src="/1.png"><figcaption>Dosis.</figcaption></figure><p>{P}</p>'
                     '<p><img src="/2.png"></p><p>Dos, la última parte del artículo.</p>')
    text = place_images(result.markdown, [(i, f"x{i.address.removeprefix(HOST)}") for i in result.images])
    assert text.index("![Dosis.](x/1.png)") < text.index("![](x/2.png)") < text.index("Dos, la última")
    assert "no incluida" not in text
