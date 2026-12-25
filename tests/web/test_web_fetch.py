"""The download of a web page (`domain/ingestion/web_fetch.py`), against a local server.

No test uses the network: the server is local, and its address is let through with `allowed`."""

from __future__ import annotations

import gzip
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpcore
import pytest

from domain.ingestion import web_fetch
from domain.ingestion.web_fetch import WebPageError, clean_address, fetch, is_public

PAGE = b"<html><body><p>Hola</p></body></html>"


class _Site(BaseHTTPRequestHandler):
    seen: list = []

    def do_GET(self):
        type(self).seen.append((self.path, dict(self.headers)))
        name, _, value = self.path.strip("/").partition("/")
        getattr(self, f"do_{name}")(value)

    def _send(self, status=200, body=PAGE, **headers):
        self.send_response(status)
        for key, header in {"Content_Type": "text/html; charset=utf-8", **headers}.items():
            self.send_header(key.replace("_", "-"), header)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_page(self, _):
        self._send(Set_Cookie="a=1")

    def do_gzip(self, _):
        self._send(body=gzip.compress(PAGE), Content_Encoding="gzip")

    def do_bomb(self, _):
        self._send(body=gzip.compress(b"x" * 3_000_000), Content_Encoding="gzip")

    def do_status(self, code):
        self._send(int(code))

    def do_type(self, value):
        self._send(Content_Type=value.replace("-", "/", 1))

    def do_hops(self, n):
        self._send(302, b"", Location=f"/hops/{int(n) - 1}", Set_Cookie="b=2") if int(n) else self._send()

    def do_to(self, target):
        self._send(302, b"", Location=target)

    def do_slow(self, _):
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        try:
            for _i in range(40):
                self.wfile.write(b"x")
                self.wfile.flush()
                time.sleep(0.05)
        except OSError:
            pass

    def log_message(self, *args):
        pass


@pytest.fixture(scope="module")
def site():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server.server_address
    server.shutdown()


def get(site, path, **options):
    return fetch(f"http://127.0.0.1:{site[1]}/{path}", allowed=[site], **options)


def reason(site, path, **options) -> str:
    with pytest.raises(WebPageError) as caught:
        get(site, path, **options)
    return str(caught.value)


def test_a_page_is_downloaded_with_its_final_address_and_charset(site):
    page = get(site, "hops/2")
    assert page.body == PAGE and page.charset == "utf-8" and page.url.endswith("/hops/0")
    assert get(site, "gzip").body == PAGE


@pytest.mark.parametrize("address", [
    "http://127.0.0.1:{port}/page", "http://localhost:{port}/page", "http://[::1]:{port}/page",
    "http://2130706433:{port}/page", "http://[::ffff:127.0.0.1]:{port}/page", "http://192.168.0.1/",
    "http://10.0.0.1/", "http://169.254.169.254/latest/meta-data/", "http://0.0.0.0:{port}/page"])
def test_an_address_that_is_not_public_is_refused(site, address):
    _Site.seen.clear()
    with pytest.raises(WebPageError, match="public web page"):
        fetch(address.format(port=site[1]), max_seconds=3)
    assert _Site.seen == [], "no request reached the local server"


def test_a_redirect_to_an_address_that_is_not_public_is_refused(site):
    # The server itself is allowed; another port of the same machine is not.
    assert "public web page" in reason(site, f"to/http://127.0.0.1:{site[1] + 1}/secret")
    assert "public web page" in reason(site, "to/file:///etc/passwd")


def test_a_name_with_one_private_address_is_refused(monkeypatch):
    found = [(2, 1, 6, "", ("93.184.216.34", 80)), (2, 1, 6, "", ("10.0.0.5", 80))]
    monkeypatch.setattr(web_fetch.socket, "getaddrinfo", lambda *a, **k: found)
    with pytest.raises(WebPageError, match="public web page"):
        fetch("http://two-faces.example/")


def test_the_connection_goes_to_the_address_that_was_checked(monkeypatch):
    """The name is resolved once: a second answer cannot send the connection elsewhere."""
    answers = iter([[(2, 1, 6, "", ("93.184.216.34", 80))], [(2, 1, 6, "", ("127.0.0.1", 80))]])
    connected = []

    def connect(self, host, *args):
        connected.append(host)
        raise httpcore.ConnectError("no network in the tests")

    monkeypatch.setattr(web_fetch.socket, "getaddrinfo", lambda *a, **k: next(answers))
    monkeypatch.setattr(httpcore.SyncBackend, "connect_tcp", connect)
    with pytest.raises(WebPageError, match="could not be reached"):
        fetch("http://rebinding.example/")
    assert connected == ["93.184.216.34"]


@pytest.mark.parametrize("ip,public", [
    ("93.184.216.34", True), ("2606:2800:220:1::1", True), ("127.0.0.1", False), ("100.64.0.1", False),
    ("224.0.0.1", False), ("fe80::1%en0", False), ("fc00::1", False), ("::ffff:10.0.0.1", False),
    ("64:ff9b::7f00:1", False), ("2002:7f00:1::", False)])
def test_which_ip_addresses_are_public(ip, public):
    assert is_public(ip) is public


@pytest.mark.parametrize("address", ["", "ftp://example.org/x", "javascript:alert(1)", "http://", "https://a b.org/",
                                     "https://user:pass@example.org/", "http://example.org:port/"])
def test_an_address_that_is_not_of_the_web_is_refused(address):
    with pytest.raises(WebPageError, match="public web page"):
        clean_address(address)


def test_an_address_without_a_scheme_gets_https():
    assert clean_address("  example.org/calcio ") == "https://example.org/calcio"


def test_the_limits_of_the_download(site):
    assert "more than 5 times" in reason(site, "hops/6")
    assert get(site, "hops/5").body == PAGE
    assert "larger than 1.0 MB" in reason(site, "bomb", max_bytes=1024 * 1024)
    started = time.monotonic()
    assert "more than 1 seconds" in reason(site, "slow", max_seconds=0.5 + 0.1)
    assert time.monotonic() - started < 1.8


def test_the_answers_that_are_not_a_page_say_why(site):
    assert "403" in reason(site, "status/403") and "login" in reason(site, "status/401")
    assert "error 404" in reason(site, "status/404")
    assert "is a PDF" in reason(site, "type/application-pdf")
    assert "(image/png)" in reason(site, "type/image-png")


def test_a_site_that_does_not_answer_says_so(site, monkeypatch):
    monkeypatch.setattr(web_fetch.socket, "getaddrinfo",
                        lambda *a, **k: (_ for _ in ()).throw(OSError("unknown name")))
    with pytest.raises(WebPageError, match="could not be reached"):
        fetch("https://no-such-site.example/")


def test_no_cookie_goes_with_the_next_request(site):
    _Site.seen.clear()
    get(site, "hops/1")
    assert len(_Site.seen) == 2 and all("Cookie" not in headers for _path, headers in _Site.seen)


def test_an_image_has_the_limits_of_a_page_and_any_type(site):
    def image(path, port=None, **limits):
        return web_fetch.fetch_image(f"http://127.0.0.1:{port or site[1]}/{path}", allowed=[site],
                                     **{"max_bytes": 1024 * 1024, **limits})

    _Site.seen.clear()
    assert image("type/image-png") == PAGE
    assert "image/png" in _Site.seen[0][1]["Accept"] and "html" not in _Site.seen[0][1]["Accept"]
    for path, limits in (("bomb", {}), ("status/404", {}), ("hops/6", {}), (f"to/http://127.0.0.1:{site[1] + 1}/x", {})):
        with pytest.raises(WebPageError):
            image(path, **limits)
