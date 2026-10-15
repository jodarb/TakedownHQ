"""legit domains: shared list of legitimate domains (replaces the Subdomains «excluded_domains»)

Revision ID: 0020
Revises: 0019
Create Date: 2026-10-15 19:00:00+00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Plataformas y servicios legítimos con miles de subdominios de clientes y certificados con
# decenas de dominios propios. Lista inicial, editable en Herramientas → Dominios legítimos.
SEED = (
    "amazon.com", "amazonaws.com", "apple.com", "azurewebsites.net", "blogspot.com",
    "cloudflare.com", "cloudfront.net", "dropbox.com", "facebook.com", "firebaseapp.com",
    "github.com", "github.io", "githubusercontent.com", "google.com", "googleusercontent.com",
    "herokuapp.com", "icloud.com", "instagram.com", "linkedin.com", "live.com", "microsoft.com",
    "netlify.app", "office.com", "onedrive.com", "pages.dev", "sharepoint.com", "twitter.com",
    "vercel.app", "web.app", "weebly.com", "wetransfer.com", "whatsapp.com", "windows.net",
    "wixsite.com", "wordpress.com", "workers.dev", "x.com",
)  # fmt: skip


def upgrade() -> None:
    table = op.create_table(
        "legit_domains",
        sa.Column("domain", sa.String(length=253), nullable=False),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.PrimaryKeyConstraint("domain"),
    )
    # La lista de exclusión que hubiera en la configuración de Subdominios pasa a esta tabla.
    conn = op.get_bind()
    stored = conn.execute(
        sa.text("SELECT settings -> 'excluded_domains' FROM tool_configs WHERE tool_key = 'subdomains'")
    ).scalar()
    domains = sorted(set(SEED) | {d for d in stored or [] if isinstance(d, str) and d})
    op.bulk_insert(table, [{"domain": d} for d in domains])
    conn.execute(
        sa.text(
            "UPDATE tool_configs SET settings = settings - 'excluded_domains' "
            "WHERE tool_key = 'subdomains'"
        )
    )


def downgrade() -> None:
    op.drop_table("legit_domains")
