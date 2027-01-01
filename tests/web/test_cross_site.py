"""The check of the origin of a request (`web.app.SameOrigin`): a request that changes something
is refused when the browser says that another site sent it."""

from __future__ import annotations

import pytest

from tests.web.conftest import WIKI_ID

DELETE = f"/w/{WIKI_ID}/delete/concepts/prince"
REFUSED = "La petición viene de otro sitio y la aplicación la rechazó."
# TestClient sends `Host: testserver`.
OWN = "http://testserver"


def prince(wiki):
    return wiki.wiki_dir / "concepts" / "prince.md"


@pytest.mark.parametrize("headers", [
    {"Sec-Fetch-Site": "cross-site", "Origin": "http://evil.example"},
    {"Sec-Fetch-Site": "same-site", "Origin": "http://localhost:8793"},   # another port of the same host
    {"Sec-Fetch-Site": "cross-site"},
    {"Origin": "http://evil.example"},
    {"Origin": "http://testserver:8793"},
    {"Origin": "null"},                                                   # a sandboxed frame, a data: page
])
def test_a_request_of_another_site_is_refused_and_changes_nothing(client, wiki, headers):
    response = client.post(DELETE, data={"title": "Prince"}, headers=headers)
    assert response.status_code == 403
    assert response.text == REFUSED
    assert prince(wiki).exists()


@pytest.mark.parametrize("headers", [
    {"Sec-Fetch-Site": "same-origin", "Origin": OWN},
    {"Sec-Fetch-Site": "none"},                                           # the user, not a page
    # A reverse proxy that rewrites `Host`: the word of the browser prevails.
    {"Sec-Fetch-Site": "same-origin", "Origin": "https://wiki.example"},
    {"Origin": OWN},                                                      # no `Sec-Fetch-Site`: plain HTTP
    {"Origin": "https://testserver"},                                     # a proxy that terminates TLS
    {"Origin": "http://TestServer"},
    {},                                                                   # curl, a script
])
def test_a_request_of_the_application_or_of_no_browser_is_served(client, wiki, headers):
    response = client.post(DELETE, data={"title": "Prince"}, headers=headers)
    assert response.status_code == 303
    assert not prince(wiki).exists()


@pytest.mark.parametrize("method", ["PUT", "PATCH", "DELETE"])
def test_every_method_that_changes_something_is_checked(client, method):
    assert client.request(method, DELETE, headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403


@pytest.mark.parametrize("method", ["GET", "HEAD", "OPTIONS"])
def test_reading_from_another_site_is_not_checked(client, method):
    response = client.request(method, f"/w/{WIKI_ID}/pages/overview", headers={"Sec-Fetch-Site": "cross-site"})
    assert response.status_code != 403


def test_the_refusal_is_in_the_interface_language(en_client):
    response = en_client.post(DELETE, headers={"Sec-Fetch-Site": "cross-site"})
    assert response.text == "The request comes from another site and the application refused it."
    assert "Cookie" in response.headers["vary"]
