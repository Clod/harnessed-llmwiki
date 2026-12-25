"""Download of one web page whose address the user typed, and of its images.

The address could name a service of the user's own machine or network, so the
download has limits: only `http` and `https`, only public IP addresses, and a cap on
the redirects, the size and the time. The IP address is checked when the connection
opens (`_PublicOnly.connect_tcp`), and the connection goes to the address that was
checked: a name that changes between the check and the connection does not get
through, and each redirect is checked as the first address.

No cookie is sent and no proxy of the environment is used. Nothing of the page is executed.
"""

from __future__ import annotations

import ipaddress
import re
import socket
import time
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit

import httpcore
import httpx

from domain.messages import M_

MAX_BYTES = 5 * 1024 * 1024
MAX_SECONDS = 15.0
MAX_REDIRECTS = 5
READ_TIMEOUT = 5.0
HTML_TYPES = {"text/html", "application/xhtml+xml"}
_HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; llmwiki)",
    "Accept-Language": "*",
}
_ACCEPT_PAGE = "text/html,application/xhtml+xml"
# The formats that `web_images` keeps. A site that chooses the format by this header sends no other.
_ACCEPT_IMAGE = "image/png,image/jpeg,image/webp,image/gif"
_NAT64 = ipaddress.ip_network("64:ff9b::/96")


class WebPageError(Exception):
    """The page cannot be read. The argument is a message for the user (`M_`)."""


def _not_public() -> WebPageError:
    return WebPageError(M_("The address must be a public web page, starting with http:// or https://."))


@dataclass(frozen=True)
class Download:
    """A downloaded page: its final address, its bytes and the charset of its header, or None."""

    url: str
    body: bytes
    charset: str | None


def is_public(ip: str) -> bool:
    """Whether `ip` is an address of the public Internet. An IPv6 address that carries an
    IPv4 one (mapped, 6to4 or NAT64) is judged by both."""
    address = ipaddress.ip_address(ip.split("%", 1)[0])
    if isinstance(address, ipaddress.IPv6Address):
        inner = address.ipv4_mapped or address.sixtofour
        if inner is None and address in _NAT64:
            inner = ipaddress.IPv4Address(int(address) & 0xFFFFFFFF)
        if inner is not None:
            return is_public(str(inner))
    return address.is_global and not address.is_multicast


class _PublicOnly(httpcore.NetworkBackend):
    """Opens connections to public IP addresses only. `allowed` holds the `(ip, port)`
    pairs that a test lets through."""

    def __init__(self, allowed: Iterable[tuple[str, int]] = ()):
        self._real = httpcore.SyncBackend()
        self._allowed = frozenset(allowed)

    def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        try:
            found = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        except OSError as exc:
            raise httpcore.ConnectError(str(exc)) from exc
        ips = list(dict.fromkeys(str(info[4][0]) for info in found))
        # One private address is enough to refuse the name: which one answers is not ours to choose.
        if not ips or any(not is_public(ip) and (ip, port) not in self._allowed for ip in ips):
            raise _not_public()
        error: Exception | None = None
        for ip in ips[:3]:
            try:
                return self._real.connect_tcp(ip, port, timeout, local_address, socket_options)
            except (httpcore.ConnectError, httpcore.ConnectTimeout) as exc:
                error = exc
        assert error is not None
        raise error

    def connect_unix_socket(self, path, timeout=None, socket_options=None):
        raise _not_public()


@contextmanager
def _as_httpx_errors() -> Iterator[None]:
    try:
        yield
    except httpcore.TimeoutException as exc:
        raise httpx.ReadTimeout(str(exc)) from exc
    except (httpcore.NetworkError, httpcore.ProtocolError) as exc:
        raise httpx.NetworkError(str(exc)) from exc


class _Body(httpx.SyncByteStream):
    def __init__(self, stream):
        self._stream = stream

    def __iter__(self) -> Iterator[bytes]:
        with _as_httpx_errors():
            yield from self._stream

    def close(self) -> None:
        self._stream.close()


class _Transport(httpx.BaseTransport):
    """httpx over a connection pool of httpcore that uses `_PublicOnly`."""

    def __init__(self, backend: httpcore.NetworkBackend):
        self._pool = httpcore.ConnectionPool(ssl_context=httpx.create_ssl_context(), network_backend=backend)

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        url = httpcore.URL(scheme=request.url.raw_scheme, host=request.url.raw_host,
                           port=request.url.port, target=request.url.raw_path)
        with _as_httpx_errors():
            response = self._pool.handle_request(httpcore.Request(
                request.method, url, headers=request.headers.raw, extensions=request.extensions))
        return httpx.Response(response.status, headers=response.headers, stream=_Body(response.stream),
                              extensions=response.extensions)

    def close(self) -> None:
        self._pool.close()


def clean_address(address: str) -> str:
    """The address the user typed, with `https://` when it has no scheme. Raises
    `WebPageError` when it is not an http or https address, or carries a user name."""
    address = address.strip()
    if "://" not in address:
        address = f"https://{address}"
    try:
        parts = urlsplit(address)
        valid = parts.scheme.lower() in ("http", "https") and bool(parts.hostname) and "@" not in parts.netloc
        _ = parts.port      # raises ValueError when it is not a number
        httpx.URL(address)
    except (ValueError, httpx.InvalidURL):
        valid = False
    if not valid or re.search(r"\s", address):
        raise _not_public()
    return address


def fetch(address: str, *, allowed: Iterable[tuple[str, int]] = (), max_bytes: int = MAX_BYTES,
          max_seconds: float = MAX_SECONDS) -> Download:
    """Download the page at `address`. Raises `WebPageError` with the reason for the user.

    `allowed` lets the tests reach their local server; the application never passes it."""
    return _get(address, _ACCEPT_PAGE, _page_kind, allowed, max_bytes, max_seconds)


def fetch_image(address: str, *, allowed: Iterable[tuple[str, int]] = (), max_bytes: int,
                max_seconds: float = MAX_SECONDS) -> bytes:
    """The bytes at `address`, an image of a page, with the limits of `fetch`. What the site
    says about their type is not checked: `web_images` opens them. Raises `WebPageError`."""
    return _get(address, _ACCEPT_IMAGE, lambda kind: None, allowed, max_bytes, max_seconds).body


def _get(address: str, accept: str, check_kind: Callable[[str], None], allowed: Iterable[tuple[str, int]],
         max_bytes: int, max_seconds: float) -> Download:
    url = clean_address(address)
    deadline = time.monotonic() + max_seconds
    try:
        with httpx.Client(transport=_Transport(_PublicOnly(allowed)), headers={**_HEADERS, "Accept": accept}, trust_env=False,
                          timeout=min(READ_TIMEOUT, max_seconds)) as client:
            for _hop in range(MAX_REDIRECTS + 1):
                client.cookies.clear()
                with client.stream("GET", url) as response:
                    if response.is_redirect:
                        url = clean_address(urljoin(url, response.headers["location"]))
                        if time.monotonic() > deadline:
                            raise _too_slow(max_seconds)
                        continue
                    return _read(response, check_kind, max_bytes, max_seconds, deadline)
            raise WebPageError(M_("The page redirects more than %(n)s times.", n=MAX_REDIRECTS))
    except httpx.TimeoutException as exc:
        raise _too_slow(max_seconds) from exc
    except (httpx.HTTPError, httpx.InvalidURL, httpcore.UnsupportedProtocol) as exc:
        raise WebPageError(M_("The site could not be reached. Check the address and the connection.")) from exc


def _too_slow(seconds: float) -> WebPageError:
    return WebPageError(M_("The page took more than %(n)s seconds.", n=round(seconds)))


def _page_kind(kind: str) -> None:
    if kind == "application/pdf":
        raise WebPageError(M_("The address is a PDF. Download it and add it as a file."))
    if kind not in HTML_TYPES:
        raise WebPageError(M_("The address is not a web page (%(kind)s).", kind=kind or "?"))


def _read(response: httpx.Response, check_kind: Callable[[str], None], max_bytes: int, max_seconds: float,
          deadline: float) -> Download:
    if response.status_code in (401, 403):
        raise WebPageError(M_("The site answered %(status)s. The page may need a login, or the site may refuse "
                              "automatic requests.", status=response.status_code))
    if not response.is_success:
        raise WebPageError(M_("The site answered with the error %(status)s.", status=response.status_code))
    check_kind(response.headers.get("content-type", "").split(";", 1)[0].strip().lower())
    body = bytearray()
    for chunk in response.iter_bytes():
        body += chunk
        if len(body) > max_bytes:
            raise WebPageError(M_("The page is larger than %(n)s MB.", n=round(max_bytes / 1024 / 1024, 1)))
        if time.monotonic() > deadline:
            raise _too_slow(max_seconds)
    return Download(str(response.url), bytes(body), response.charset_encoding)
