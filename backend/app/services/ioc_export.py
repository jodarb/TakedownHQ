"""Exportación de IOCs a CSV, STIX 2.1 (OpenCTI) y MISP (evento JSON).

Solo salen los IOCs compartibles (`shareable`) con un TLP no más restrictivo que el máximo elegido;
TLP:RED nunca. No se exportan las notas ni los activos o clientes en los que se vieron: son datos
internos. Funciones puras sobre los IOCs ya cargados (sin BD ni red).
"""

import csv
import io
import re
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

import stix2

from app.models.ioc import Confidence, Ioc, IocType, Tlp

# Del menos al más restrictivo.
TLP_ORDER = [Tlp.CLEAR.value, Tlp.GREEN.value, Tlp.AMBER.value, Tlp.RED.value]
# TLP máximos que se pueden elegir al exportar: RED no sale nunca.
EXPORTABLE_TLPS = [Tlp.CLEAR, Tlp.GREEN, Tlp.AMBER]

# IDs deterministas (mismo IOC → mismo id en cada exportación: OpenCTI y MISP actualizan en vez de
# duplicar).
_NAMESPACE = uuid.UUID("5b0f1a7e-3c1d-4f7a-9d55-7a0e6c2b8e41")


def _uuid(*parts: str) -> str:
    return str(uuid.uuid5(_NAMESPACE, "|".join(parts)))


def exportable(iocs: Sequence[Ioc], max_tlp: Tlp) -> list[Ioc]:
    limit = TLP_ORDER.index(max_tlp.value)
    return [
        i
        for i in iocs
        if i.shareable and i.tlp != Tlp.RED.value and TLP_ORDER.index(i.tlp) <= limit
    ]


def summary(iocs: Sequence[Ioc], max_tlp: Tlp) -> dict[str, Any]:
    """Cuántos IOCs (de los que cumplen los filtros) se exportarían y por qué se quedan fuera los
    demás; también los que STIX no puede representar."""
    included = exportable(iocs, max_tlp)
    not_shareable = sum(1 for i in iocs if not i.shareable)
    return {
        "matching": len(iocs),
        "exportable": len(included),
        "excluded_not_shareable": not_shareable,
        "excluded_tlp": len(iocs) - len(included) - not_shareable,
        "stix_unsupported": sum(1 for i in included if i.type not in _STIX),
    }


# --- CSV ---------------------------------------------------------------------------------------

CSV_COLUMNS = ["type", "value", "tlp", "confidence", "tags", "first_seen", "last_seen", "sightings"]
_NUMERIC = re.compile(r"^[+-]?[\d\s]+$")


def _csv_safe(text: str) -> str:
    """Neutraliza la inyección de fórmulas al abrir el CSV en una hoja de cálculo: los valores
    vienen de webs maliciosas. Los números con signo (teléfonos, chats de Telegram) se dejan."""
    if text[:1] in ("=", "@", "\t", "\r") or (text[:1] in ("+", "-") and not _NUMERIC.match(text)):
        return "'" + text
    return text


def to_csv(iocs: Sequence[Ioc]) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\r\n")
    writer.writerow(CSV_COLUMNS)
    for i in iocs:
        writer.writerow(
            [
                i.type,
                _csv_safe(i.value),
                i.tlp,
                i.confidence,
                _csv_safe(";".join(i.tags)),
                i.first_seen.astimezone(UTC).isoformat(),
                i.last_seen.astimezone(UTC).isoformat(),
                len(i.sightings),
            ]
        )
    # BOM: Excel lo necesita para leer el UTF-8 (tildes, IDN) correctamente.
    return "﻿" + out.getvalue()


# --- STIX 2.1 ----------------------------------------------------------------------------------

# Marcas TLP de STIX 2.1 (TLP 1.0: CLEAR equivale a WHITE).
_STIX_TLP = {
    Tlp.CLEAR.value: stix2.TLP_WHITE,
    Tlp.GREEN.value: stix2.TLP_GREEN,
    Tlp.AMBER.value: stix2.TLP_AMBER,
}
# Escala de confianza de STIX 2.1 (apéndice A, «None/Low/Med/High»).
_STIX_CONFIDENCE = {Confidence.LOW.value: 15, Confidence.MEDIUM.value: 50, Confidence.HIGH.value: 85}
STIX_IDENTITY = stix2.Identity(
    id=f"identity--{_uuid('identity', 'TakedownHQ')}",
    name="TakedownHQ",
    identity_class="system",
    created="2026-01-01T00:00:00Z",
    modified="2026-01-01T00:00:00Z",
)


def _stix_string(value: str) -> str:
    return "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"


def _stix_ip(value: str) -> tuple[Any, str]:
    if ":" in value:
        return stix2.IPv6Address(value=value), "ipv6-addr:value"
    return stix2.IPv4Address(value=value), "ipv4-addr:value"


# Tipo de IOC → (observable, ruta del patrón). Telegram, carteras, teléfonos y «otro» no tienen
# objeto en STIX 2.1: van solo en CSV y MISP.
_STIX = {
    IocType.DOMAIN.value: lambda v: (stix2.DomainName(value=v), "domain-name:value"),
    IocType.URL.value: lambda v: (stix2.URL(value=v), "url:value"),
    IocType.WEBHOOK.value: lambda v: (stix2.URL(value=v), "url:value"),
    IocType.IP.value: _stix_ip,
    IocType.EMAIL.value: lambda v: (stix2.EmailAddress(value=v), "email-addr:value"),
    IocType.HASH_SHA256.value: lambda v: (
        stix2.File(hashes={"SHA-256": v}),
        "file:hashes.'SHA-256'",
    ),
}


def to_stix(iocs: Sequence[Ioc]) -> str:
    """Bundle STIX 2.1: por cada IOC, el observable, un `indicator` con su patrón y un
    `observed-data` con primera y última vez visto, unidos por una relación `based-on`."""
    objects: list[Any] = [STIX_IDENTITY]
    markings: dict[str, Any] = {}
    for i in iocs:
        build = _STIX.get(i.type)
        if build is None:
            continue
        observable, path = build(i.value)
        marking = _STIX_TLP[i.tlp]
        markings[marking.id] = marking
        created = i.created_at
        modified = max(i.updated_at, created)
        common = {
            "created": created,
            "modified": modified,
            "created_by_ref": STIX_IDENTITY.id,
            "object_marking_refs": [marking.id],
        }
        indicator = stix2.Indicator(
            id=f"indicator--{_uuid('indicator', i.type, i.value)}",
            name=i.value,
            pattern=f"[{path} = {_stix_string(i.value)}]",
            pattern_type="stix",
            valid_from=i.first_seen,
            indicator_types=["malicious-activity"],
            confidence=_STIX_CONFIDENCE[i.confidence],
            labels=list(i.tags) or None,
            **common,
        )
        observed = stix2.ObservedData(
            id=f"observed-data--{_uuid('observed-data', i.type, i.value)}",
            first_observed=i.first_seen,
            last_observed=max(i.last_seen, i.first_seen),
            number_observed=max(1, len(i.sightings)),
            object_refs=[observable.id],
            **common,
        )
        relationship = stix2.Relationship(
            id=f"relationship--{_uuid('based-on', i.type, i.value)}",
            relationship_type="based-on",
            source_ref=indicator.id,
            target_ref=observed.id,
            **common,
        )
        objects += [observable, indicator, observed, relationship]
    bundle = stix2.Bundle(objects=[*markings.values(), *objects])
    return bundle.serialize(pretty=True)


# --- MISP --------------------------------------------------------------------------------------

# Tipo de IOC → (tipo de atributo MISP, categoría, to_ids, comentario).
_MISP: dict[str, tuple[str, str, bool, str]] = {
    IocType.DOMAIN.value: ("domain", "Network activity", True, ""),
    IocType.URL.value: ("url", "Network activity", True, ""),
    IocType.WEBHOOK.value: ("url", "Network activity", True, "Webhook"),
    IocType.IP.value: ("ip-dst", "Network activity", True, ""),
    IocType.EMAIL.value: ("email", "Network activity", True, ""),
    IocType.HASH_SHA256.value: ("sha256", "Payload delivery", True, ""),
    IocType.PHONE.value: ("phone-number", "Other", False, ""),
    IocType.TELEGRAM_BOT.value: ("text", "Other", False, "Token de bot de Telegram"),
    IocType.TELEGRAM_CHAT.value: ("text", "Other", False, "ID de chat de Telegram"),
    IocType.WALLET.value: ("text", "Other", False, "Cartera de criptomonedas"),
    IocType.OTHER.value: ("text", "Other", False, ""),
}


def _misp_time(value: datetime) -> str:
    return value.astimezone(UTC).isoformat()


def to_misp(iocs: Sequence[Ioc], info: str, now: datetime | None = None) -> dict[str, Any]:
    """Evento MISP (formato de importación JSON) con un atributo por IOC. Se importa sin publicar
    y con distribución «solo tu organización»: se revisa y se comparte desde MISP."""
    now = now or datetime.now(UTC)
    attributes = []
    for i in iocs:
        mtype, category, to_ids, comment = _MISP[i.type]
        attributes.append(
            {
                "uuid": _uuid("misp-attribute", i.type, i.value),
                "type": mtype,
                "category": category,
                "value": i.value,
                "to_ids": to_ids,
                "comment": comment,
                "distribution": "5",  # La del evento.
                "first_seen": _misp_time(i.first_seen),
                "last_seen": _misp_time(max(i.last_seen, i.first_seen)),
                "Tag": [{"name": f"tlp:{i.tlp}"}, *({"name": t} for t in i.tags)],
            }
        )
    # El evento lleva el TLP más restrictivo de sus atributos.
    event_tlp = max((i.tlp for i in iocs), key=TLP_ORDER.index, default=Tlp.CLEAR.value)
    return {
        "Event": {
            "uuid": str(uuid.uuid4()),
            "info": info,
            "date": now.date().isoformat(),
            "threat_level_id": "2",  # Medio.
            "analysis": "1",  # En curso.
            "distribution": "0",  # Solo tu organización.
            "published": False,
            "Tag": [{"name": f"tlp:{event_tlp}"}],
            "Attribute": attributes,
        }
    }
