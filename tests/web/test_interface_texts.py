"""Texts of the interface that were fixed in Spanish or did not say what the code does."""

from __future__ import annotations

from domain.messages import M_
from tests.web.conftest import WIKI_ID
from web import i18n


def test_a_missing_kept_image_is_reported_in_the_interface_language(en_client):
    response = en_client.get(f"/w/{WIKI_ID}/images/no-such-id/imageFile1.png")
    assert response.status_code == 404 and "The image does not exist." in response.text


def test_verify_all_without_a_verifier_answers_in_the_interface_language(en_client, app, monkeypatch):
    monkeypatch.setattr(app.state.web, "verifier_available", lambda: False)
    response = en_client.post(f"/w/{WIKI_ID}/verify-all")
    assert "The local verifier is not installed." in response.text


def test_a_message_of_base_inside_another_one_is_translated():
    line = M_("❌ Failed: %(file)s — %(error)s", file="broken.pdf",
              error=M_("The PDF could not be read: the file may be damaged or protected by a password"))
    with i18n.use_language("es"):
        assert "No se pudo leer el PDF" in i18n.translate_message(line)
