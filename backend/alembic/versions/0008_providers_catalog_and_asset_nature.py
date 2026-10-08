"""providers catalog (with initial data) and asset nature

Revision ID: 0008
Revises: 0007
Create Date: 2026-10-08 18:00:00+00:00

"""

import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

asset_nature = postgresql.ENUM(
    "malicious_registration",
    "compromised",
    "platform_abuse",
    name="asset_nature",
    create_type=False,
)

SOCIAL = ["social_profile", "social_post"]
HELP = "Centro de ayuda (sustituir por el formulario de denuncia concreto)"
SEED_NOTE = "Precargado con TakedownHQ: revisa y completa sus canales."


def _ch(kind: str, value: str, label: str = "", preferred: bool = False) -> dict:
    return {"kind": kind, "value": value, "label": label, "preferred": preferred}


# Catálogo inicial. Solo incluye canales públicos y estables; el resto de contactos (abuse de
# registradores y redes) sale de RDAP. Los proveedores sin canal sirven para reconocerlos.
SEED: list[dict] = [
    {
        "name": "Cloudflare",
        "kinds": ["registrar", "cdn", "dns"],
        "match_rules": {
            "iana_ids": ["1910"],
            "asns": [13335, 209242],
            "ns_suffixes": ["ns.cloudflare.com"],
        },
        "channels": [_ch("form", "https://abuse.cloudflare.com/", "Formulario de abuso", True)],
        "notes": (
            "Como CDN no retira contenido alojado en otro sitio: reenvía la denuncia al hosting de "
            "origen y puede facilitar su IP. Como registrador (Cloudflare Registrar) sí suspende."
        ),
    },
    {
        "name": "Namecheap",
        "kinds": ["registrar", "dns"],
        "match_rules": {"iana_ids": ["1068"], "ns_suffixes": ["registrar-servers.com"]},
        "channels": [_ch("email", "abuse@namecheap.com", "Abuso", True)],
    },
    {
        "name": "GoDaddy",
        "kinds": ["registrar", "dns", "hosting"],
        "match_rules": {"iana_ids": ["146"], "ns_suffixes": ["domaincontrol.com"]},
        "channels": [],
    },
    {
        "name": "Amazon Web Services",
        "kinds": ["hosting"],
        "match_rules": {"asns": [16509, 14618]},
        "channels": [_ch("email", "abuse@amazonaws.com", "Abuso", True)],
    },
    {
        "name": "Hetzner",
        "kinds": ["hosting"],
        "match_rules": {"asns": [24940]},
        "channels": [_ch("email", "abuse@hetzner.com", "Abuso", True)],
    },
    {"name": "OVHcloud", "kinds": ["hosting"], "match_rules": {"asns": [16276]}, "channels": []},
    {
        "name": "DigitalOcean",
        "kinds": ["hosting"],
        "match_rules": {"asns": [14061]},
        "channels": [],
    },
    {
        "name": "Akamai",
        "kinds": ["cdn"],
        "match_rules": {"asns": [20940, 16625, 21342]},
        "channels": [],
    },
    {"name": "Fastly", "kinds": ["cdn"], "match_rules": {"asns": [54113]}, "channels": []},
    {
        "name": "Imperva (Incapsula)",
        "kinds": ["cdn"],
        "match_rules": {"asns": [19551]},
        "channels": [],
    },
    {"name": "Sucuri", "kinds": ["cdn"], "match_rules": {"asns": [30148]}, "channels": []},
    {
        "name": "Google",
        "kinds": ["mail", "platform", "hosting"],
        "match_rules": {
            "asns": [15169, 396982],
            "mx_suffixes": ["google.com", "googlemail.com"],
            "host_suffixes": [
                "drive.google.com",
                "docs.google.com",
                "sites.google.com",
                "forms.gle",
                "firebaseapp.com",
                "web.app",
                "appspot.com",
                "blogspot.com",
                "storage.googleapis.com",
                "gmail.com",
            ],
            "platforms": ["google drive", "google forms", "firebase", "blogger", "gmail"],
        },
        "channels": [],
    },
    {
        "name": "Microsoft",
        "kinds": ["mail", "hosting"],
        "match_rules": {
            "asns": [8075],
            "mx_suffixes": ["outlook.com", "protection.outlook.com"],
            "host_suffixes": ["outlook.com", "hotmail.com", "live.com"],
            "platforms": ["outlook", "hotmail"],
        },
        "channels": [],
    },
    {
        "name": "GitHub",
        "kinds": ["platform"],
        "match_rules": {"host_suffixes": ["github.io", "github.com", "githubusercontent.com"]},
        "channels": [
            _ch("form", "https://github.com/contact/report-abuse", "Denuncia de abuso", True)
        ],
    },
    # Redes sociales y mensajería
    {
        "name": "Instagram",
        "kinds": ["platform"],
        "asset_types": SOCIAL,
        "match_rules": {"host_suffixes": ["instagram.com"], "platforms": ["instagram"]},
        "channels": [_ch("web", "https://help.instagram.com/", HELP)],
    },
    {
        "name": "Facebook",
        "kinds": ["platform"],
        "asset_types": SOCIAL + ["marketplace_listing"],
        "match_rules": {
            "host_suffixes": ["facebook.com", "fb.com", "fb.me"],
            "platforms": ["facebook", "facebook marketplace"],
        },
        "channels": [_ch("web", "https://www.facebook.com/help/", HELP)],
    },
    {
        "name": "X",
        "kinds": ["platform"],
        "asset_types": SOCIAL,
        "match_rules": {"host_suffixes": ["x.com", "twitter.com"], "platforms": ["x", "twitter"]},
        "channels": [_ch("web", "https://help.x.com/en/forms", HELP)],
    },
    {
        "name": "TikTok",
        "kinds": ["platform"],
        "asset_types": SOCIAL,
        "match_rules": {"host_suffixes": ["tiktok.com"], "platforms": ["tiktok"]},
        "channels": [_ch("web", "https://support.tiktok.com/", HELP)],
    },
    {
        "name": "YouTube",
        "kinds": ["platform"],
        "asset_types": SOCIAL,
        "match_rules": {"host_suffixes": ["youtube.com", "youtu.be"], "platforms": ["youtube"]},
        "channels": [_ch("web", "https://support.google.com/youtube/", HELP)],
    },
    {
        "name": "LinkedIn",
        "kinds": ["platform"],
        "asset_types": SOCIAL,
        "match_rules": {"host_suffixes": ["linkedin.com"], "platforms": ["linkedin"]},
        "channels": [_ch("web", "https://www.linkedin.com/help/linkedin", HELP)],
    },
    {
        "name": "Telegram",
        "kinds": ["platform"],
        "asset_types": SOCIAL + ["phone"],
        "match_rules": {
            "host_suffixes": ["t.me", "telegram.me", "telegram.org"],
            "platforms": ["telegram"],
        },
        "channels": [_ch("email", "abuse@telegram.org", "Abuso", True)],
    },
    {
        "name": "WhatsApp",
        "kinds": ["platform"],
        "asset_types": SOCIAL + ["phone"],
        "match_rules": {"host_suffixes": ["whatsapp.com", "wa.me"], "platforms": ["whatsapp"]},
        "channels": [_ch("web", "https://www.whatsapp.com/contact", HELP)],
    },
    # Tiendas y marketplaces (solo reconocimiento)
    {
        "name": "Google Play",
        "kinds": ["platform"],
        "asset_types": ["mobile_app"],
        "match_rules": {"host_suffixes": ["play.google.com"], "platforms": ["google play"]},
        "channels": [],
    },
    {
        "name": "App Store",
        "kinds": ["platform"],
        "asset_types": ["mobile_app"],
        "match_rules": {"host_suffixes": ["apps.apple.com"], "platforms": ["app store"]},
        "channels": [],
    },
    {
        "name": "Wallapop",
        "kinds": ["platform"],
        "asset_types": ["marketplace_listing"],
        "match_rules": {"host_suffixes": ["wallapop.com"], "platforms": ["wallapop"]},
        "channels": [],
    },
    # Listas de bloqueo (vías complementarias)
    {
        "name": "Google Safe Browsing",
        "kinds": ["blocklist"],
        "asset_types": ["domain", "url", "ip"],
        "channels": [
            _ch(
                "form",
                "https://safebrowsing.google.com/safebrowsing/report_phish/",
                "Chrome, Firefox, Safari",
                True,
            )
        ],
    },
    {
        "name": "Microsoft SmartScreen",
        "kinds": ["blocklist"],
        "asset_types": ["domain", "url", "ip"],
        "channels": [
            _ch(
                "form",
                "https://www.microsoft.com/en-us/wdsi/support/report-unsafe-site",
                "Edge, Outlook",
                True,
            )
        ],
    },
    {
        "name": "Netcraft",
        "kinds": ["blocklist"],
        "asset_types": ["domain", "url", "ip"],
        "channels": [_ch("form", "https://report.netcraft.com/report", "", True)],
    },
    {
        "name": "APWG",
        "kinds": ["blocklist"],
        "asset_types": ["domain", "url", "email"],
        "channels": [_ch("email", "reportphishing@apwg.org", "Anti-Phishing Working Group", True)],
    },
]


def upgrade() -> None:
    providers = op.create_table(
        "providers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("kinds", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "asset_types",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="[]",
            nullable=False,
        ),
        sa.Column(
            "match_rules",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=False,
        ),
        sa.Column(
            "channels", postgresql.JSONB(astext_type=sa.Text()), server_default="[]", nullable=False
        ),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    asset_nature.create(op.get_bind(), checkfirst=True)
    op.add_column("assets", sa.Column("nature", asset_nature, nullable=True))

    op.bulk_insert(
        providers,
        [
            {
                "id": uuid.uuid4(),
                "name": p["name"],
                "kinds": p["kinds"],
                "asset_types": p.get("asset_types", []),
                "match_rules": p.get("match_rules", {}),
                "channels": p.get("channels", []),
                "notes": " ".join(filter(None, [p.get("notes"), SEED_NOTE])),
            }
            for p in SEED
        ],
    )


def downgrade() -> None:
    op.drop_column("assets", "nature")
    asset_nature.drop(op.get_bind(), checkfirst=True)
    op.drop_table("providers")
