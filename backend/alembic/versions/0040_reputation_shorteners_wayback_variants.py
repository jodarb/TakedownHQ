"""Reputación, acortadores, Wayback Machine y dominios parecidos.

- `assets.reputation`: listas y servicios en los que ya aparece el activo (herramienta «reputation»).
- `clients.official_domains`: dominios oficiales de la marca del cliente.
- `watched_variants` y `variant_scans`: dominios parecidos a los oficiales y sus comprobaciones.
- Lista editable de acortadores (`tool_wordlists`, herramienta «shortener»).

Revision ID: 0040
Revises: 0039
Create Date: 2026-12-22 22:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0040"
down_revision: str | None = "0039"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Acortadores conocidos (un dominio por línea; cubre también sus subdominios). El analista la
# reemplaza subiendo su propio .txt en Configuración → Herramientas.
DEFAULT_SHORTENERS = [
    "bit.ly",
    "bitly.com",
    "j.mp",
    "t.co",
    "tinyurl.com",
    "is.gd",
    "v.gd",
    "cutt.ly",
    "rb.gy",
    "ow.ly",
    "buff.ly",
    "t.ly",
    "shorturl.at",
    "tiny.cc",
    "s.id",
    "rebrand.ly",
    "bl.ink",
    "short.io",
    "shorturl.com",
    "lnkd.in",
    "goo.gl",
    "g.co",
    "surl.li",
    "u.to",
    "clck.ru",
    "qrco.de",
    "q-r.to",
    "linktr.ee",
    "tr.ee",
    "shorte.st",
    "adf.ly",
    "bc.vc",
    "ouo.io",
    "x.gd",
    "urlz.fr",
    "l.ead.me",
    "rotf.lol",
    "gg.gg",
    "1url.com",
    "tiny.one",
    "shrtco.de",
    "zpr.io",
    "lnk.to",
    "spoti.fi",
    "amzn.to",
    "wa.link",
    "me-qr.com",
    "2u.pw",
    "trib.al",
    "dub.sh",
    "dub.co",
    "kutt.it",
    "1drv.ms",
    "aka.ms",
    "msft.it",
    "fb.me",
    "youtu.be",
]


def upgrade() -> None:
    op.add_column(
        "assets",
        sa.Column("reputation", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "clients",
        sa.Column(
            "official_domains",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="[]",
            nullable=False,
        ),
    )
    op.create_table(
        "watched_variants",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("client_id", sa.Uuid(), nullable=False),
        sa.Column("base_domain", sa.String(length=253), nullable=False),
        sa.Column("variant", sa.String(length=253), nullable=False),
        sa.Column("fuzzer", sa.String(length=32), nullable=False),
        sa.Column("unicode", sa.String(length=253), nullable=True),
        sa.Column("registered", sa.Boolean(), nullable=False),
        sa.Column("resolves", sa.Boolean(), nullable=False),
        sa.Column("has_mx", sa.Boolean(), nullable=False),
        sa.Column("ips", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("ns", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("mx", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("whois_created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("registrar", sa.String(length=255), nullable=True),
        sa.Column(
            "first_seen_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("registered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("change_summary", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["client_id"], ["clients.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("client_id", "variant", name="uq_watched_variant"),
    )
    op.create_index("ix_watched_variants_client_id", "watched_variants", ["client_id"])
    op.create_table(
        "variant_scans",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("client_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column("summary", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("actor_id", sa.Uuid(), nullable=True),
        sa.Column("actor_name", sa.String(length=255), nullable=True),
        sa.ForeignKeyConstraint(["client_id"], ["clients.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_variant_scans_client_id", "variant_scans", ["client_id"])
    content = "\n".join(DEFAULT_SHORTENERS)
    op.execute(
        sa.text(
            "INSERT INTO tool_wordlists (tool_key, filename, content, line_count) "
            "VALUES ('shortener', 'acortadores.txt', :content, :n) "
            "ON CONFLICT (tool_key) DO NOTHING"
        ).bindparams(content=content, n=len(DEFAULT_SHORTENERS))
    )


def downgrade() -> None:
    op.execute("DELETE FROM tool_wordlists WHERE tool_key = 'shortener'")
    op.drop_index("ix_variant_scans_client_id", table_name="variant_scans")
    op.drop_table("variant_scans")
    op.drop_index("ix_watched_variants_client_id", table_name="watched_variants")
    op.drop_table("watched_variants")
    op.drop_column("clients", "official_domains")
    op.drop_column("assets", "reputation")
