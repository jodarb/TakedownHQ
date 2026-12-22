"""Amplía el catálogo de proveedores precargados.

Añade registradores, hostings, CDN, plataformas, correo, registros de TLD y listas de bloqueo con
sus canales de abuso públicos (datos en `alembic/seed/providers_0042.json`, revisados en
diciembre de 2026).

No pisa lo que ya haya en el catálogo: si un proveedor ya existe (mismo nombre o alguna regla en
común: IANA ID, ASN, sufijo de host o TLD), solo se le añaden las reglas y tipos que no tenga y,
los canales precargados que no tenga (sin ser preferidos si ya tiene alguno). Sus canales, notas,
nombre y estado no cambian.

Revision ID: 0042
Revises: 0041
"""

import json
import uuid
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0042"
down_revision: str | None = "0041"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SEED_FILE = Path(__file__).resolve().parent.parent / "seed" / "providers_0042.json"
SEED_NOTE = "Precargado con TakedownHQ: revisa y completa sus canales."
RULE_KEYS = (
    "iana_ids",
    "asns",
    "ns_suffixes",
    "mx_suffixes",
    "host_suffixes",
    "platforms",
    "tlds",
)
# Reglas que identifican a un proveedor sin ambigüedad (las plataformas y los NS/MX se comparten
# más a menudo, p. ej. un registrador y su DNS).
IDENTITY_KEYS = ("iana_ids", "asns", "host_suffixes", "tlds")

providers = sa.table(
    "providers",
    sa.column("id", sa.Uuid()),
    sa.column("name", sa.String()),
    sa.column("kinds", postgresql.JSONB()),
    sa.column("asset_types", postgresql.JSONB()),
    sa.column("match_rules", postgresql.JSONB()),
    sa.column("channels", postgresql.JSONB()),
    sa.column("notes", sa.Text()),
    sa.column("updated_at", sa.DateTime(timezone=True)),
)


def _clean_rules(rules: dict[str, Any]) -> dict[str, list[Any]]:
    """Las mismas normas que `ProviderMatchRules`: minúsculas, sin duplicados y ordenadas."""
    clean: dict[str, list[Any]] = {}
    for key in RULE_KEYS:
        values = rules.get(key) or []
        if key == "asns":
            clean[key] = sorted({int(v) for v in values if int(v) > 0})
        else:
            clean[key] = sorted(
                {str(v).strip().lower().strip(".") for v in values if str(v).strip().strip(".")}
            )
    return {k: v for k, v in clean.items() if v}


def _overlaps(a: dict[str, list[Any]], b: dict[str, list[Any]]) -> bool:
    return any(set(a.get(k, [])) & set(b.get(k, [])) for k in IDENTITY_KEYS)


def upgrade() -> None:
    bind = op.get_bind()
    seed: list[dict[str, Any]] = json.loads(SEED_FILE.read_text(encoding="utf-8"))
    existing = [
        dict(row._mapping)
        for row in bind.execute(
            sa.select(
                providers.c.id,
                providers.c.name,
                providers.c.kinds,
                providers.c.match_rules,
                providers.c.channels,
            )
        )
    ]

    new_rows: list[dict[str, Any]] = []
    for p in seed:
        rules = _clean_rules(p.get("match_rules", {}))
        found = next(
            (
                e
                for e in existing
                if e["name"].strip().lower() == p["name"].strip().lower()
                or _overlaps(rules, e["match_rules"] or {})
            ),
            None,
        )
        if found is None:
            row = {
                "id": uuid.uuid4(),
                "name": p["name"],
                "kinds": p["kinds"],
                "asset_types": p.get("asset_types", []),
                "match_rules": rules,
                "channels": p.get("channels", []),
                "notes": " ".join(filter(None, [p.get("notes"), SEED_NOTE])),
            }
            new_rows.append(row)
            existing.append(row)
            continue

        # Ya existe: completa reglas, tipos y canales (los nuevos, detrás y sin ser preferidos si
        # ya tiene alguno; los suyos no cambian).
        merged_rules = dict(found["match_rules"] or {})
        for key, values in rules.items():
            merged_rules[key] = sorted(set(merged_rules.get(key, [])) | set(values))
        kinds = list(found["kinds"]) + [k for k in p["kinds"] if k not in found["kinds"]]
        channels = list(found["channels"] or [])
        known = {c["value"].lower() for c in channels}
        for c in p.get("channels", []):
            if c["value"].lower() not in known and len(channels) < 20:
                channels.append({**c, "preferred": c["preferred"] and not found["channels"]})
                known.add(c["value"].lower())
        if any(found is r for r in new_rows):
            found.update(match_rules=merged_rules, kinds=kinds, channels=channels)
            continue
        if (merged_rules, kinds, channels) == (
            found["match_rules"],
            found["kinds"],
            found["channels"],
        ):
            continue
        bind.execute(
            providers.update()
            .where(providers.c.id == found["id"])
            .values(
                match_rules=merged_rules,
                kinds=kinds,
                channels=channels,
                updated_at=sa.func.now(),
            )
        )
        found.update(match_rules=merged_rules, kinds=kinds, channels=channels)

    if new_rows:
        op.bulk_insert(providers, new_rows)


def downgrade() -> None:
    # Migración de datos: no se deshace (los proveedores pueden haberse editado o usado en casos).
    pass
