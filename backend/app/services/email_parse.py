"""Lectura de un correo ya enviado (.eml, RFC 822) para rellenar una solicitud de takedown.

Solo se usa la librería estándar (`email`, política `default`, que decodifica las cabeceras
codificadas y los cuerpos en quoted-printable o base64). No se guarda nada, no se abre ningún
adjunto (de cada uno solo se calcula el SHA-256, para reconocer evidencias ya subidas) y no se
sigue ningún enlace: el HTML se pasa a texto plano.
"""

import hashlib
import re
from datetime import UTC, datetime
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from email.utils import getaddresses, parsedate_to_datetime
from html.parser import HTMLParser

from pydantic import BaseModel

EMAIL_MAX_BYTES = 25 * 1024 * 1024
BODY_MAX = 100_000
SUBJECT_MAX = 1_000


class EmailParseError(ValueError):
    """El fichero no es un correo que se pueda leer."""


class ParsedAttachment(BaseModel):
    filename: str | None
    content_type: str
    size: int
    sha256: str


class ParsedEmail(BaseModel):
    from_address: str | None
    to: list[str]
    cc: list[str]
    subject: str | None
    date: datetime | None
    message_id: str | None
    body: str | None
    attachments: list[ParsedAttachment]


class _HtmlToText(HTMLParser):
    """HTML → texto: respeta los saltos de bloque y descarta scripts y estilos."""

    _BLOCKS = frozenset({"p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "h5", "h6"})
    _SKIP = frozenset({"script", "style", "head", "title"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skipping = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self._SKIP:
            self._skipping += 1
        elif tag in self._BLOCKS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self._SKIP and self._skipping:
            self._skipping -= 1
        elif tag in self._BLOCKS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skipping:
            self.parts.append(data)


def html_to_text(html: str) -> str:
    parser = _HtmlToText()
    parser.feed(html)
    parser.close()
    lines = [re.sub(r"[ \t\xa0]+", " ", line).strip() for line in "".join(parser.parts).split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def _addresses(msg: EmailMessage, header: str) -> list[str]:
    values = [str(v) for v in msg.get_all(header, [])]
    seen: list[str] = []
    for _name, addr in getaddresses(values):
        addr = addr.strip()
        if addr and "@" in addr and addr.lower() not in (a.lower() for a in seen):
            seen.append(addr)
    return seen


def _date(msg: EmailMessage) -> datetime | None:
    raw = msg.get("Date")
    if not raw:
        return None
    try:
        value = parsedate_to_datetime(str(raw))
    except (TypeError, ValueError, IndexError):
        return None
    if value.tzinfo is None:  # Sin zona: se interpreta como UTC.
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _body(msg: EmailMessage) -> str | None:
    part = msg.get_body(preferencelist=("plain", "html"))
    if part is None:
        return None
    try:
        content = part.get_content()
    except (LookupError, ValueError):  # Juego de caracteres desconocido o cuerpo roto.
        payload = part.get_payload(decode=True) or b""
        content = payload.decode("utf-8", errors="replace") if isinstance(payload, bytes) else ""
    if not isinstance(content, str):
        return None
    content = content.replace("\r\n", "\n").replace("\r", "\n")
    text = html_to_text(content) if part.get_content_type() == "text/html" else content.strip()
    return text[:BODY_MAX] or None


def _attachments(msg: EmailMessage) -> list[ParsedAttachment]:
    items: list[ParsedAttachment] = []
    for part in msg.iter_attachments():
        payload = part.get_payload(decode=True)
        if not isinstance(payload, bytes):  # Un mensaje adjunto (message/rfc822): se serializa.
            payload = part.as_bytes()
        items.append(
            ParsedAttachment(
                filename=part.get_filename(),
                content_type=part.get_content_type(),
                size=len(payload),
                sha256=hashlib.sha256(payload).hexdigest(),
            )
        )
    return items


def parse_email(raw: bytes) -> ParsedEmail:
    """Lee un .eml. Falla si no tiene ninguna cabecera de correo reconocible."""
    if not raw.strip():
        raise EmailParseError("El fichero está vacío")
    msg = BytesParser(policy=policy.default).parsebytes(raw)
    if not isinstance(msg, EmailMessage) or not any(
        msg.get(h) for h in ("From", "To", "Subject", "Date", "Message-ID")
    ):
        raise EmailParseError("No parece un correo (.eml): no tiene cabeceras From, To ni Subject")
    subject = str(msg.get("Subject") or "").strip()[:SUBJECT_MAX] or None
    from_ = _addresses(msg, "From")
    return ParsedEmail(
        from_address=from_[0] if from_ else None,
        to=_addresses(msg, "To"),
        cc=_addresses(msg, "Cc"),
        subject=subject,
        date=_date(msg),
        message_id=str(msg.get("Message-ID") or "").strip() or None,
        body=_body(msg),
        attachments=_attachments(msg),
    )
