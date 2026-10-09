"""dirbuster: discovered routes, run params and editable wordlist

Revision ID: 0017
Revises: 0016
Create Date: 2026-10-09 12:00:00+00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Diccionario sencillo inicial para «dirbuster»: rutas típicas de kits de phishing, paneles,
# ficheros de configuración y copias/volcados dejados por error. El analista lo reemplaza subiendo
# su propio .txt en la página de Herramientas.
DEFAULT_WORDLIST = [
    "admin/", "admin.php", "administrator/", "panel/", "cpanel/", "login/", "login.php",
    "signin/", "wp-admin/", "wp-login.php", "manager/", "dashboard/", "controlpanel/",
    "secure/", "account/", "verify/", "verification/", "update/", "confirm/", "validate/",
    "webmail/", "mail/", "office/", "office365/", "owa/",
    "bank/", "banking/", "pay/", "payment/", "checkout/", "billing/",
    "config.php", "configuration.php", "settings.php", "db.php", "database.php",
    ".env", ".env.bak", ".git/", ".git/config", ".svn/", ".htaccess", ".htpasswd",
    "wp-config.php", "wp-config.php.bak", "robots.txt", "sitemap.xml", "phpinfo.php",
    "info.php", "test.php", "shell.php", "cmd.php", "c99.php", "r57.php", "up.php",
    "upload.php", "uploads/", "files/", "file/", "download/", "downloads/", "backup/",
    "backups/", "old/", "temp/", "tmp/", "data/", "logs/", "log/", "log.txt", "error.log",
    "access.log", "debug.log", "result.txt", "results.txt", "victims.txt", "logs.txt",
    "backup.zip", "backup.rar", "backup.tar.gz", "www.zip", "site.zip", "web.zip",
    "public_html.zip", "kit.zip", "scam.zip", "db.sql", "database.sql", "dump.sql",
    "telegram.php", "bot.php", "send.php", "sendmail.php", "mailer.php", "next.php",
    "process.php", "submit.php", "post.php", "gate.php", "antibot.php", "blocker.php",
    "api/", "assets/", "css/", "js/", "img/", "images/", "includes/", "inc/", "vendor/",
]


def upgrade() -> None:
    op.add_column("web_captures", sa.Column("path", sa.Text(), nullable=True))
    op.add_column("web_captures", sa.Column("content_length", sa.Integer(), nullable=True))
    op.add_column(
        "web_captures", sa.Column("content_type", sa.String(length=255), nullable=True)
    )
    op.add_column(
        "tool_runs",
        sa.Column("params", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.create_table(
        "tool_wordlists",
        sa.Column("tool_key", sa.String(length=64), nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("line_count", sa.Integer(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.PrimaryKeyConstraint("tool_key"),
    )
    content = "\n".join(DEFAULT_WORDLIST)
    op.execute(
        sa.text(
            "INSERT INTO tool_wordlists (tool_key, filename, content, line_count) "
            "VALUES ('dirbuster', 'diccionario-basico.txt', :content, :n)"
        ).bindparams(content=content, n=len(DEFAULT_WORDLIST))
    )


def downgrade() -> None:
    op.drop_table("tool_wordlists")
    op.drop_column("tool_runs", "params")
    op.drop_column("web_captures", "content_type")
    op.drop_column("web_captures", "content_length")
    op.drop_column("web_captures", "path")
