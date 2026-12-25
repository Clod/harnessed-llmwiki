"""The ingestion of a web page by its address, for any user interface.

`read_page` downloads the page and returns a `Draft`: nothing is written and no model is
called. The user edits the text of the draft. `save_page` writes the edited text as a `.md`
source, with a front-matter block that says where it comes from, and keeps the extracted
text apart, in `.llmwiki/web/`: when the user changed a figure, only that copy shows what the
page said. The file then goes through the ingestion of any upload (`services.ingest`).

In a wiki that keeps the images of a `.md` (`keeps_images`), the user can also choose images.
`read_images` downloads them to a temporary folder named by a token, `chosen_images` takes the
chosen ones, and `save_page` copies them to `sources/<name>-images/` and links them in the text.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import re
import secrets
import shutil
import time
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from domain.datasets.frontmatter import parse_frontmatter, render_frontmatter, split_frontmatter
from domain.ingestion.web_fetch import WebPageError, clean_address, fetch
from domain.messages import M_
from domain.wiki_settings import load_images_config
from services.ingest import Upload
from services.wiki import Wiki

if TYPE_CHECKING:
    from domain.ingestion.web_images import Downloaded, DownloadedImage
    from domain.ingestion.web_page import PageImage, PageText, SuspiciousLine

_MAX_SLUG = 80
# The front-matter block of a source of this module is at the start of the file.
_HEAD_BYTES = 8192
_TOKEN = re.compile(r"[\w-]{20,64}$")
# The names that `_copy_images` writes. The images of an earlier reading are deleted by them.
_COPIED = re.compile(r".+-[0-9a-f]{8}\.(?:png|jpg|webp|gif)$")
_ABANDONED_SECONDS = 24 * 3600


@dataclass(frozen=True)
class WebSource:
    """What a `.md` source says about the web page it comes from."""

    url: str
    read_at: str
    edited: bool

    @property
    def host(self) -> str:
        return urlsplit(self.url).hostname or self.url


@dataclass(frozen=True)
class Draft:
    """A page that was read and not saved. `existing` is the source that already holds this
    address, or None; `page` and `suspicious` are the text and its warnings
    (`domain.ingestion.web_page`)."""

    url: str
    page: PageText
    suspicious: tuple[SuspiciousLine, ...]
    existing: str | None
    existing_source: WebSource | None


def _web_source(path: Path) -> WebSource | None:
    try:
        with path.open("rb") as file:
            head = file.read(_HEAD_BYTES).decode("utf-8", errors="ignore")
        block, _ = split_frontmatter(head)
        fields = parse_frontmatter(block) if block else {}
    except (OSError, ValueError):
        return None
    url = fields.get("url")
    if not isinstance(url, str) or urlsplit(url).scheme not in ("http", "https"):
        return None
    return WebSource(url, str(fields.get("read_at") or ""), fields.get("edited") is True)


def web_source(wiki: Wiki, filename: str) -> WebSource | None:
    """The web page the source `filename` comes from, or None when it is not of one."""
    return _web_source(wiki.sources_dir / filename) if filename.lower().endswith(".md") else None


def web_sources(wiki: Wiki) -> dict[str, WebSource]:
    """The sources that come from a web page, by file name."""
    if not wiki.sources_dir.is_dir():
        return {}
    found = ((p.name, _web_source(p)) for p in sorted(wiki.sources_dir.glob("*.md")) if p.is_file())
    return {name: source for name, source in found if source is not None}


def _source_of(wiki: Wiki, url: str) -> tuple[str, WebSource] | None:
    return next(((name, s) for name, s in web_sources(wiki).items() if s.url == url), None)


def read_page(wiki: Wiki, address: str) -> Draft:
    """Download and extract the page at `address`. Raises `WebPageError` with the reason
    for the user."""
    from domain.ingestion.web_page import extract_page, suspicious_lines

    download = fetch(address)
    page = extract_page(download, wiki.language)
    existing = _source_of(wiki, download.url)
    return Draft(download.url, page, suspicious_lines(page.markdown), *(existing or (None, None)))


def original_path(wiki: Wiki, filename: str) -> Path:
    """Where the text extracted from the page of the source `filename` is kept."""
    return wiki.path / ".llmwiki" / "web" / filename


def _normal(text: str) -> str:
    """`text` with the line ends of the wiki: a form sends CRLF."""
    return text.replace("\r\n", "\n").replace("\r", "\n").strip()


def _filename(wiki: Wiki, title: str, url: str) -> str:
    """A free name in `sources/` for a page with this title: `calcio.md`, then `calcio-2.md`."""
    from domain.ingestion.wiki_generator import make_wiki_slug

    # The dot would read as an extension in `make_wiki_slug`.
    slug = make_wiki_slug(title.replace(".", " ").replace("/", " "))
    slug = slug or make_wiki_slug((urlsplit(url).hostname or "").replace(".", " ")) or "web-page"
    slug = slug[:_MAX_SLUG].strip("-")
    taken = {p.name.lower() for p in wiki.sources_dir.iterdir()} if wiki.sources_dir.is_dir() else set()
    name, n = f"{slug}.md", 1
    while name in taken or images_folder(name) in taken:
        n += 1
        name = f"{slug}-{n}.md"
    return name


# ── Images ───────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class ChosenImage:
    """An image that the user chose: where it was, and its file in the temporary folder."""

    image: PageImage
    path: Path


def keeps_images(wiki: Wiki) -> bool:
    """Whether the ingestion keeps the images of a `.md` (`text_extract.extract_text_file`)."""
    config = load_images_config(wiki.path)
    return config.describe and not config.ignore


def images_folder(filename: str) -> str:
    """The folder of `sources/` with the images of the source `filename`."""
    return f"{filename.removesuffix('.md')}-images"


def image_listing(page: PageText) -> str:
    """The images of `page` as JSON, for the form: the server keeps nothing of a draft."""
    return json.dumps([asdict(image) for image in page.images])


def temporary_images(parent: Path, token: str) -> Path | None:
    """The temporary folder `token` of `parent`, or None when it does not exist."""
    folder = parent / token
    return folder if _TOKEN.match(token) and folder.is_dir() else None


def discard_images(parent: Path, token: str) -> None:
    """Delete the temporary folder `token`."""
    if folder := temporary_images(parent, token):
        shutil.rmtree(folder, ignore_errors=True)


def read_images(parent: Path, listing: str) -> tuple[str, Downloaded]:
    """Download the images of `listing` (`image_listing`) to a new folder of `parent`, and
    return its token. Raises ValueError when the listing is not one."""
    from domain.ingestion.web_images import download_images
    from domain.ingestion.web_page import MAX_IMAGES, PageImage

    try:
        images = [PageImage(**item) for item in json.loads(listing)][:MAX_IMAGES]
    except TypeError as exc:
        raise ValueError("not a list of images") from exc
    # A tab that was closed without Cancel left its folder.
    for old in parent.iterdir():
        with contextlib.suppress(OSError):
            if time.time() - old.stat().st_mtime > _ABANDONED_SECONDS:
                shutil.rmtree(old, ignore_errors=True)
    token = secrets.token_urlsafe(24)
    (parent / token).mkdir()
    return token, download_images(images, parent / token)


def temporary_image(parent: Path, token: str, n: int, *, thumbnail: bool) -> Path | None:
    """The file of the image `n` of a temporary folder, or None."""
    found = next((i for i in _downloaded(parent, token) if i.n == n), None)
    return parent / token / (found.thumbnail if thumbnail else found.file) if found else None


def _downloaded(parent: Path, token: str) -> list[DownloadedImage]:
    from domain.ingestion.web_images import downloaded_images

    folder = temporary_images(parent, token)
    try:
        return downloaded_images(folder) if folder else []
    except OSError:
        return []


def chosen_images(parent: Path, token: str, numbers: Sequence[int]) -> list[ChosenImage]:
    """The images `numbers` of a temporary folder, in the order of the page. Raises
    `WebPageError` when one is not there: the application was started again, for example."""
    found = [ChosenImage(i.image, parent / token / i.file) for i in _downloaded(parent, token) if i.n in set(numbers)]
    if len(found) != len(set(numbers)):
        raise WebPageError(M_("The images of the page are no longer available. Read the page again to choose them."))
    return found


def _image_names(images: Sequence[ChosenImage]) -> list[str]:
    """The file name of each image: its text, and 8 digits of its contents. Another image
    then changes the text of the source, and the ingestion sees the change."""
    from domain.ingestion.wiki_generator import make_wiki_slug

    names = []
    for chosen in images:
        slug = make_wiki_slug(chosen.image.text.replace(".", " ").replace("/", " "))[:40].strip("-") or "image"
        names.append(f"{slug}-{hashlib.sha256(chosen.path.read_bytes()).hexdigest()[:8]}{chosen.path.suffix}")
    return names


def _copy_images(wiki: Wiki, filename: str, images: Sequence[ChosenImage], names: Sequence[str]) -> None:
    """Leave in the folder of the source `filename` the chosen images and no other of an
    earlier reading. An image that stays without a link would be a source of the next scan."""
    folder = wiki.sources_dir / images_folder(filename)
    if images:
        folder.mkdir(parents=True, exist_ok=True)
    for chosen, name in zip(images, names, strict=True):
        shutil.copyfile(chosen.path, folder / name)
    if folder.is_dir():
        for old in folder.iterdir():
            if old.name not in names and _COPIED.match(old.name):
                old.unlink()
        if not any(folder.iterdir()):
            folder.rmdir()


def save_page(wiki: Wiki, *, url: str, title: str, text: str, original: str,
              images: Sequence[ChosenImage] = ()) -> Upload:
    """The edited page as an upload for `services.ingest.ingest_uploads`; its extracted text
    is written to `original_path`, and the chosen `images` to `images_folder`.

    A page that is already a source keeps its file name, so the ingestion updates it. When
    its text did not change either, the file is returned as it is: the ingestion then skips
    it. Raises `WebPageError` when there is no text or the address is not a web address."""
    url, text, original = clean_address(url), _normal(text), _normal(original)
    title = " ".join(title.split())
    if not text:
        raise WebPageError(M_("The text is empty."))
    existing = _source_of(wiki, url)
    name = existing[0] if existing else _filename(wiki, title, url)
    edited = text != original
    names = _image_names(images)
    if images:
        from domain.ingestion.web_images import place_images

        text = place_images(text, [(c.image, f"{images_folder(name)}/{file}")
                                   for c, file in zip(images, names, strict=True)])
    _copy_images(wiki, name, images, names)
    if existing:
        current = (wiki.sources_dir / name).read_bytes()
        if _normal(split_frontmatter(current.decode("utf-8", errors="replace"))[1]) == text:
            return Upload(name, current)
    block = render_frontmatter({"title": title or urlsplit(url).hostname or url, "url": url,
                                "read_at": date.today().isoformat(), "edited": edited})
    kept = original_path(wiki, name)
    kept.parent.mkdir(parents=True, exist_ok=True)
    kept.write_text(original + "\n", encoding="utf-8")
    return Upload(name, f"{block}{text}\n".encode())
