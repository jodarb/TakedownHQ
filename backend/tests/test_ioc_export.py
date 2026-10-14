"""Exportación de IOCs (ioc_export): qué se exporta según TLP y «compartible», y los formatos CSV,
STIX 2.1 y MISP."""

import csv
import io
import json
import uuid
from datetime import UTC, datetime, timedelta

import pytest
import stix2

from app.models.ioc import Ioc, IocSighting, Tlp
from app.services import ioc_export

T0 = datetime(2026, 9, 1, 10, 0, tzinfo=UTC)


def ioc(type_: str = "domain", value: str = "kit-phish.com", **kw) -> Ioc:
    sightings = kw.pop("sightings", 1)
    return Ioc(
        id=uuid.uuid4(),
        type=type_,
        value=value,
        tlp=kw.pop("tlp", "amber"),
        confidence=kw.pop("confidence", "medium"),
        tags=kw.pop("tags", []),
        notes=kw.pop("notes", None),
        shareable=kw.pop("shareable", True),
        first_seen=T0,
        last_seen=T0 + timedelta(days=2),
        created_at=T0,
        updated_at=T0 + timedelta(days=2),
        sightings=[IocSighting(asset_id=uuid.uuid4()) for _ in range(sightings)],
    )


# --- Qué se exporta ------------------------------------------------------------------------


def test_solo_compartibles_y_con_tlp_hasta_el_maximo():
    iocs = [
        ioc(value="a.com", tlp="clear"),
        ioc(value="b.com", tlp="green"),
        ioc(value="c.com", tlp="amber"),
        ioc(value="d.com", tlp="red"),
        ioc(value="e.com", tlp="clear", shareable=False),
    ]
    values = lambda max_tlp: [i.value for i in ioc_export.exportable(iocs, max_tlp)]  # noqa: E731
    assert values(Tlp.CLEAR) == ["a.com"]
    assert values(Tlp.GREEN) == ["a.com", "b.com"]
    assert values(Tlp.AMBER) == ["a.com", "b.com", "c.com"]


def test_tlp_red_no_se_exporta_nunca():
    assert ioc_export.exportable([ioc(tlp="red")], Tlp.RED) == []


def test_resumen():
    iocs = [
        ioc(value="a.com", tlp="clear"),
        ioc(value="b.com", tlp="red"),
        ioc(value="c.com", shareable=False),
        ioc("telegram_bot", "123456:ABC", tlp="clear"),
    ]
    assert ioc_export.summary(iocs, Tlp.GREEN) == {
        "matching": 4,
        "exportable": 2,
        "excluded_not_shareable": 1,
        "excluded_tlp": 1,
        "stix_unsupported": 1,
    }


# --- CSV -----------------------------------------------------------------------------------


def read_csv(text: str) -> list[dict[str, str]]:
    assert text.startswith("﻿")  # BOM para Excel.
    return list(csv.DictReader(io.StringIO(text.removeprefix("﻿"))))


def test_csv_columnas_y_valores():
    rows = read_csv(ioc_export.to_csv([ioc(tags=["kit", "banco"], notes="nota interna", sightings=3)]))
    assert list(rows[0]) == ioc_export.CSV_COLUMNS
    assert rows[0]["value"] == "kit-phish.com"
    assert rows[0]["tags"] == "kit;banco"
    assert rows[0]["sightings"] == "3"
    assert rows[0]["first_seen"] == "2026-09-01T10:00:00+00:00"


def test_csv_no_incluye_notas_internas():
    assert "nota interna" not in ioc_export.to_csv([ioc(notes="nota interna")])


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ('=HYPERLINK("http://x","clic")', '\'=HYPERLINK("http://x","clic")'),
        ("@SUM(1+1)", "'@SUM(1+1)"),
        ("+cmd|' /C calc'!A0", "'+cmd|' /C calc'!A0"),
        ("-2+3+cmd|' /C calc'!A0", "'-2+3+cmd|' /C calc'!A0"),
        ("-1001234567890", "-1001234567890"),  # Chat de Telegram: número, se deja.
        ("+34 600 123 456", "+34 600 123 456"),  # Teléfono: número, se deja.
        ("https://ejemplo.com/=a", "https://ejemplo.com/=a"),
    ],
)
def test_csv_neutraliza_formulas(value, expected):
    rows = read_csv(ioc_export.to_csv([ioc("other", value)]))
    assert rows[0]["value"] == expected


# --- STIX 2.1 ------------------------------------------------------------------------------


def parse_bundle(text: str):
    return stix2.parse(text, allow_custom=False)


def by_type(bundle, stix_type: str) -> list:
    return [o for o in bundle.objects if o.type == stix_type]


def test_stix_bundle_valido_con_indicador_observado_y_relacion():
    bundle = parse_bundle(ioc_export.to_stix([ioc(tags=["kit"], confidence="high", sightings=2)]))
    (indicator,) = by_type(bundle, "indicator")
    (observed,) = by_type(bundle, "observed-data")
    (relationship,) = by_type(bundle, "relationship")
    (domain,) = by_type(bundle, "domain-name")
    assert indicator.pattern == "[domain-name:value = 'kit-phish.com']"
    assert indicator.confidence == 85
    assert indicator.labels == ["kit"]
    assert indicator.object_marking_refs == [stix2.TLP_AMBER.id]
    assert observed.object_refs == [domain.id]
    assert observed.number_observed == 2
    assert (relationship.source_ref, relationship.target_ref) == (indicator.id, observed.id)
    assert by_type(bundle, "marking-definition")[0].id == stix2.TLP_AMBER.id
    assert by_type(bundle, "identity")[0].name == "TakedownHQ"


@pytest.mark.parametrize(
    ("type_", "value", "pattern"),
    [
        ("url", "https://ejemplo.com/a'b\\c", "[url:value = 'https://ejemplo.com/a\\'b\\\\c']"),
        ("webhook", "https://hooks.slack.com/services/X", "[url:value = 'https://hooks.slack.com/services/X']"),
        ("ip", "1.2.3.4", "[ipv4-addr:value = '1.2.3.4']"),
        ("ip", "2001:db8::1", "[ipv6-addr:value = '2001:db8::1']"),
        ("email", "phish@ejemplo.com", "[email-addr:value = 'phish@ejemplo.com']"),
        ("hash_sha256", "ab" * 32, f"[file:hashes.'SHA-256' = '{'ab' * 32}']"),
    ],
)
def test_stix_patrones_por_tipo_y_escapado(type_, value, pattern):
    (indicator,) = by_type(parse_bundle(ioc_export.to_stix([ioc(type_, value)])), "indicator")
    assert indicator.pattern == pattern


def test_stix_tlp_clear_es_white_y_omite_tipos_sin_equivalente():
    bundle = parse_bundle(
        ioc_export.to_stix([ioc(tlp="clear"), ioc("telegram_bot", "123456:ABC"), ioc("phone", "+34600123456")])
    )
    assert len(by_type(bundle, "indicator")) == 1
    assert by_type(bundle, "indicator")[0].object_marking_refs == [stix2.TLP_WHITE.id]


def test_stix_ids_deterministas():
    first = parse_bundle(ioc_export.to_stix([ioc()]))
    second = parse_bundle(ioc_export.to_stix([ioc()]))
    assert {o.id for o in first.objects} == {o.id for o in second.objects}


# --- MISP ----------------------------------------------------------------------------------


def test_misp_evento_con_atributos_y_tlp_mas_restrictivo():
    event = ioc_export.to_misp(
        [ioc(tlp="clear", tags=["kit"]), ioc("ip", "1.2.3.4", tlp="amber")], "Prueba"
    )["Event"]
    assert event["info"] == "Prueba"
    assert event["published"] is False
    assert event["distribution"] == "0"
    assert event["Tag"] == [{"name": "tlp:amber"}]
    domain, ip = event["Attribute"]
    assert (domain["type"], domain["category"], domain["to_ids"]) == ("domain", "Network activity", True)
    assert domain["Tag"] == [{"name": "tlp:clear"}, {"name": "kit"}]
    assert (ip["type"], ip["value"]) == ("ip-dst", "1.2.3.4")
    json.dumps(event)  # Serializable tal cual.


@pytest.mark.parametrize(
    ("type_", "value", "misp_type", "to_ids", "comment"),
    [
        ("telegram_bot", "123456:ABC", "text", False, "Token de bot de Telegram"),
        ("phone", "+34600123456", "phone-number", False, ""),
        ("hash_sha256", "ab" * 32, "sha256", True, ""),
        ("webhook", "https://webhook.site/x", "url", True, "Webhook"),
    ],
)
def test_misp_tipos(type_, value, misp_type, to_ids, comment):
    (attribute,) = ioc_export.to_misp([ioc(type_, value)], "x")["Event"]["Attribute"]
    assert (attribute["type"], attribute["to_ids"], attribute["comment"]) == (misp_type, to_ids, comment)


def test_misp_uuid_de_atributo_determinista():
    first = ioc_export.to_misp([ioc()], "x")["Event"]["Attribute"][0]["uuid"]
    assert ioc_export.to_misp([ioc()], "x")["Event"]["Attribute"][0]["uuid"] == first
