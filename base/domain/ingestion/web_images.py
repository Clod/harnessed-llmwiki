"""The images of a web page: their download, and their place in the text the user edited.

`download_images` downloads the images that `web_page.extract_page` found, with the limits
of `web_fetch`, to a temporary folder. It makes a thumbnail of each one and writes
`images.json`, the list the screen shows. The format is the one that Pillow finds when it
opens the file, not the one its name says. SVG is refused: it can carry scripts.

`place_images` writes the links of the chosen images into the text. It uses no file.
"""

from __future__ import annotations

import io
import json
import threading
import time
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path

from .web_fetch import MAX_SECONDS, fetch_image
from .web_page import MIN_SIDE, PageImage

MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_TOTAL_BYTES = 50 * 1024 * 1024
MAX_PIXELS = 40_000_000     # a small file can open to an image that fills the memory
MAX_TOTAL_SECONDS = 45.0
THUMBNAIL = (320, 240)
LISTING = "images.json"
_AT_ONCE = 6
# Pillow reads some phone photos as MPO: a JPEG with more than one picture.
_EXTENSIONS = {"PNG": ".png", "JPEG": ".jpg", "MPO": ".jpg", "WEBP": ".webp", "GIF": ".gif"}


@dataclass(frozen=True)
class DownloadedImage:
    """A downloaded image. `file` and `thumbnail` are names in its temporary folder."""

    n: int
    file: str
    thumbnail: str
    width: int
    height: int
    image: PageImage


@dataclass(frozen=True)
class Downloaded:
    """The images to choose from, how many are smaller than `MIN_SIDE` and how many could
    not be downloaded or have another format."""

    images: tuple[DownloadedImage, ...]
    small: int
    failed: int


class _Small(Exception):
    pass


def _keep(n: int, image: PageImage, contents: bytes, folder: Path) -> DownloadedImage:
    """Write the image and its thumbnail. Raises when it is not one of the formats, and
    `_Small` when it is an icon."""
    from PIL import Image, ImageOps

    with Image.open(io.BytesIO(contents), formats=("PNG", "JPEG", "WEBP", "GIF")) as opened:
        width, height = opened.size
        if min(width, height) < MIN_SIDE:
            raise _Small
        if width * height > MAX_PIXELS:
            raise ValueError("too many pixels")
        extension = _EXTENSIONS[opened.format or ""]
        opened.draft("RGB", THUMBNAIL)
        small = ImageOps.exif_transpose(opened)
        small = small.convert("RGBA" if small.mode in ("RGBA", "LA", "PA", "P") else "RGB")
        small.thumbnail(THUMBNAIL)
    file, thumbnail = f"{n}{extension}", f"{n}-thumbnail.webp"
    small.save(folder / thumbnail, "WEBP", quality=80)
    (folder / file).write_bytes(contents)
    return DownloadedImage(n, file, thumbnail, width, height, image)


def download_images(images: Sequence[PageImage], folder: Path, *,
                    fetch: Callable[..., bytes] = fetch_image) -> Downloaded:
    """Download `images` to `folder`, `_AT_ONCE` at a time. An image that fails is counted
    and does not stop the others."""
    deadline = time.monotonic() + MAX_TOTAL_SECONDS
    lock, total = threading.Lock(), 0

    def one(item: tuple[int, PageImage]) -> DownloadedImage | str:
        nonlocal total
        n, image = item
        seconds = min(MAX_SECONDS, deadline - time.monotonic())
        if seconds <= 0 or total >= MAX_TOTAL_BYTES:
            return "failed"
        try:
            contents = fetch(image.address, max_bytes=MAX_IMAGE_BYTES, max_seconds=seconds)
            with lock:
                if total + len(contents) > MAX_TOTAL_BYTES:
                    return "failed"
                total += len(contents)
            return _keep(n, image, contents, folder)
        except _Small:
            return "small"
        except Exception:       # noqa: BLE001 — the download, or Pillow with a damaged file: errors of many types
            return "failed"

    with ThreadPoolExecutor(_AT_ONCE) as pool:
        results = list(pool.map(one, enumerate(images, start=1)))
    kept = tuple(r for r in results if isinstance(r, DownloadedImage))
    (folder / LISTING).write_text(json.dumps([asdict(k) for k in kept]), encoding="utf-8")
    return Downloaded(kept, results.count("small"), results.count("failed"))


def downloaded_images(folder: Path) -> list[DownloadedImage]:
    """The images of `folder`, as `download_images` listed them. Raises OSError when the
    folder does not exist."""
    listed = json.loads((folder / LISTING).read_text(encoding="utf-8"))
    return [DownloadedImage(**{**item, "image": PageImage(**item["image"])}) for item in listed]


# ── The place of an image in the text ────────────────────────────────────────

def _find(text: str, wanted: str, n: int) -> int:
    """Where the occurrence `n` (from 0) of `wanted` starts in `text`, or -1."""
    at = -1
    for _ in range(n + 1):
        at = text.find(wanted, at + 1)
        if at < 0:
            return -1
    return at


def _find_line(text: str, wanted: str, n: int) -> int:
    """Where the line `n` (from 0) equal to `wanted` starts in `text`, or -1."""
    at = 0
    for line in text.split("\n"):
        if line == wanted:
            if n == 0:
                return at
            n -= 1
        at += len(line) + 1
    return -1


def _end_of_block(text: str, at: int) -> int:
    """The end of the line at `at`; in a table, the end of the table: a link between two
    rows would cut it."""
    end = text.find("\n", at)
    end = len(text) if end < 0 else end
    if text[text.rfind("\n", 0, at) + 1:].startswith("|"):
        while text.startswith("\n|", end):
            following = text.find("\n", end + 1)
            end = len(text) if following < 0 else following
    return end


def place_images(text: str, chosen: Sequence[tuple[PageImage, str]]) -> str:
    """`text` with a link to each chosen image, given with its path. The link replaces the
    line of the image. When the line is not there, because the image has no text or the user
    changed the line, the link goes after the text that came before the image, or at the end."""
    replaced: dict[tuple[int, int], list[str]] = {}
    inserted: dict[int, list[str]] = {}
    words: dict[tuple[int, int], str] = {}
    for image, path in chosen:
        link = f"![{image.text}]({path})"
        at = _find(text, image.line, image.line_n) if image.line else -1
        if at < 0:
            place = _find_line(text, image.after, image.after_n) if image.after else -1
            inserted.setdefault(_end_of_block(text, place) if place >= 0 else len(text), []).append(link)
        elif text[text.rfind("\n", 0, at) + 1:].startswith("|"):
            words[at, at + len(image.line)] = image.text
            inserted.setdefault(_end_of_block(text, at), []).append(link)
        else:
            replaced.setdefault((at, at + len(image.line)), []).append(link)
    edits = [(start, end, "\n\n".join(links) if _alone(text, start, end) else " ".join(links))
             for (start, end), links in replaced.items()]
    edits += [(start, end, word) for (start, end), word in words.items()]
    edits += [(at, at, "".join(f"\n\n{link}" for link in links)) for at, links in inserted.items()]
    # From the end, so that an edit does not move the ones before it. At the same place, the
    # link that is inserted goes after the line that is replaced.
    for start, end, new in sorted(edits, key=lambda e: (e[1], e[0]), reverse=True):
        text = text[:start] + new + text[end:]
    return text


def _alone(text: str, start: int, end: int) -> bool:
    """Whether `text[start:end]` is a whole line."""
    return (start == 0 or text[start - 1] == "\n") and (end == len(text) or text[end] == "\n")
