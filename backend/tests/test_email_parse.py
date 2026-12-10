"""Lectura de correos .eml para rellenar solicitudes (services/email_parse.py)."""

import hashlib
from datetime import UTC, datetime
from email.message import EmailMessage

import pytest

from app.services.email_parse import EmailParseError, html_to_text, parse_email


def _eml(*, html: bool = False, attachment: bytes | None = None) -> bytes:
    msg = EmailMessage()
    msg["From"] = "Analista <analista@example.org>"
    msg["To"] = "Abuse <abuse@registrar.example>, abuse@registrar.example"
    msg["Cc"] = "soc@example.org"
    msg["Subject"] = "Solicitud de retirada: banco[.]example – phishing"
    msg["Date"] = "Wed, 09 Dec 2026 10:15:00 +0100"
    msg["Message-ID"] = "<abc@example.org>"
    msg.set_content("Hola,\n\nEl dominio suplanta a Banco Ejemplo.\n")
    if html:
        msg.add_alternative(
            "<html><head><style>p{}</style></head><body><p>Hola&nbsp;HTML</p></body></html>",
            subtype="html",
        )
    if attachment is not None:
        msg.add_attachment(
            attachment, maintype="image", subtype="png", filename="captura.png"
        )
    return msg.as_bytes()


def test_headers_body_and_date() -> None:
    parsed = parse_email(_eml())
    assert parsed.from_address == "analista@example.org"
    assert parsed.to == ["abuse@registrar.example"]  # Sin repetir.
    assert parsed.cc == ["soc@example.org"]
    assert parsed.subject == "Solicitud de retirada: banco[.]example – phishing"
    assert parsed.date == datetime(2026, 12, 9, 9, 15, tzinfo=UTC)
    assert parsed.message_id == "<abc@example.org>"
    assert parsed.body == "Hola,\n\nEl dominio suplanta a Banco Ejemplo."
    assert parsed.attachments == []


def test_prefers_plain_text_and_hashes_attachments() -> None:
    parsed = parse_email(_eml(html=True, attachment=b"\x89PNG fake"))
    assert parsed.body is not None and parsed.body.startswith("Hola,")
    [att] = parsed.attachments
    assert att.filename == "captura.png"
    assert att.size == len(b"\x89PNG fake")
    assert att.sha256 == hashlib.sha256(b"\x89PNG fake").hexdigest()


def test_html_only_body_is_converted_to_text() -> None:
    msg = EmailMessage()
    msg["Subject"] = "Solo HTML"
    msg.set_content("<p>Uno</p><script>alert(1)</script><p>Dos<br>Tres</p>", subtype="html")
    assert parse_email(msg.as_bytes()).body == "Uno\n\nDos\nTres"


def test_html_to_text_drops_styles() -> None:
    assert html_to_text("<style>x{}</style><div>A&amp;B</div>") == "A&B"


@pytest.mark.parametrize("raw", [b"", b"   \n", b"esto no es un correo\n"])
def test_rejects_non_email(raw: bytes) -> None:
    with pytest.raises(EmailParseError):
        parse_email(raw)
