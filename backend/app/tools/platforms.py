"""Detección de plataforma, solo para URLs y sin red.

Rellena «Plataforma» del activo a partir del host de la URL, con dos fuentes en este orden:

1. **Catálogo de proveedores:** los `host_suffixes` de los proveedores activos. El worker los pasa en
   `params["platform_catalog"]` (las herramientas no tocan la BD). Si coincide, manda el catálogo,
   para que el nombre de la plataforma sea el del proveedor que usan las vías de takedown.
2. **Lista integrada** (`KNOWN_PLATFORMS`): servicios que se usan a menudo para alojar phishing o
   repartir contenido malicioso. Sirve aunque el catálogo no los tenga, y el motor de vías la usa
   para proponer el alta con el sufijo correcto (`drive.google.com`, no `google.com`).

Dentro de cada fuente gana el sufijo más largo (`sites.google.com` antes que `google.com`). Nunca
cambia una plataforma ya puesta en el activo: si detecta otra, lo dice en la salida.
"""

from dataclasses import dataclass
from typing import Any

from app.models.asset import AssetType
from app.tools.base import AssetSnapshot, DefaultConfig, Tool, ToolResult
from app.tools.domains import is_ip, target_host

# (sufijo del host, nombre de la plataforma). Solo por host: la ruta no se mira. No es el catálogo
# de proveedores (no tiene canales): solo identifica el servicio. Se puede ampliar.
KNOWN_PLATFORMS: tuple[tuple[str, str], ...] = (
    # Google
    ("drive.google.com", "Google Drive"),
    ("docs.google.com", "Google Docs"),
    ("sites.google.com", "Google Sites"),
    ("script.google.com", "Google Apps Script"),
    ("forms.gle", "Google Forms"),
    ("storage.googleapis.com", "Google Cloud Storage"),
    ("firebaseapp.com", "Firebase"),
    ("web.app", "Firebase"),
    ("blogspot.com", "Blogger"),
    ("play.google.com", "Google Play"),
    ("youtube.com", "YouTube"),
    ("youtu.be", "YouTube"),
    # Microsoft
    ("forms.office.com", "Microsoft Forms"),
    ("sharepoint.com", "SharePoint"),
    ("onedrive.live.com", "OneDrive"),
    ("1drv.ms", "OneDrive"),
    ("azurewebsites.net", "Azure App Service"),
    ("azurestaticapps.net", "Azure Static Web Apps"),
    ("blob.core.windows.net", "Azure Blob Storage"),
    ("web.core.windows.net", "Azure Blob Storage"),
    # Amazon
    ("s3.amazonaws.com", "Amazon S3"),
    ("amplifyapp.com", "AWS Amplify"),
    # Alojamiento de webs y apps
    ("github.io", "GitHub Pages"),
    ("raw.githubusercontent.com", "GitHub"),
    ("github.com", "GitHub"),
    ("gitlab.io", "GitLab Pages"),
    ("netlify.app", "Netlify"),
    ("vercel.app", "Vercel"),
    ("pages.dev", "Cloudflare Pages"),
    ("workers.dev", "Cloudflare Workers"),
    ("r2.dev", "Cloudflare R2"),
    ("onrender.com", "Render"),
    ("herokuapp.com", "Heroku"),
    ("fly.dev", "Fly.io"),
    ("glitch.me", "Glitch"),
    ("replit.app", "Replit"),
    ("replit.dev", "Replit"),
    ("repl.co", "Replit"),
    ("000webhostapp.com", "000webhost"),
    ("wixsite.com", "Wix"),
    ("weebly.com", "Weebly"),
    ("webflow.io", "Webflow"),
    ("square.site", "Square Online"),
    ("jimdosite.com", "Jimdo"),
    ("wordpress.com", "WordPress.com"),
    ("mystrikingly.com", "Strikingly"),
    ("carrd.co", "Carrd"),
    ("notion.site", "Notion"),
    ("canva.site", "Canva"),
    ("typeform.com", "Typeform"),
    ("jotform.com", "Jotform"),
    ("linktr.ee", "Linktree"),
    ("ipfs.io", "IPFS"),
    ("dweb.link", "IPFS"),
    # Ficheros
    ("dropbox.com", "Dropbox"),
    ("dropboxusercontent.com", "Dropbox"),
    ("wetransfer.com", "WeTransfer"),
    ("we.tl", "WeTransfer"),
    ("mega.nz", "MEGA"),
    ("mediafire.com", "MediaFire"),
    # Mensajería y redes sociales
    ("t.me", "Telegram"),
    ("telegram.me", "Telegram"),
    ("telegra.ph", "Telegraph"),
    ("wa.me", "WhatsApp"),
    ("chat.whatsapp.com", "WhatsApp"),
    ("discord.gg", "Discord"),
    ("discord.com", "Discord"),
    ("discordapp.com", "Discord"),
    ("facebook.com", "Facebook"),
    ("fb.com", "Facebook"),
    ("fb.me", "Facebook"),
    ("instagram.com", "Instagram"),
    ("x.com", "X"),
    ("twitter.com", "X"),
    ("tiktok.com", "TikTok"),
    ("linkedin.com", "LinkedIn"),
    ("apps.apple.com", "App Store"),
    # Acortadores (la expansión del destino es otra herramienta; aquí solo se identifica el servicio)
    ("bit.ly", "Bitly"),
    ("tinyurl.com", "TinyURL"),
)


@dataclass(frozen=True)
class PlatformMatch:
    name: str
    suffix: str
    source: str  # "catalog" | "builtin"


def _covers(host: str, suffix: str) -> bool:
    return host == suffix or host.endswith(f".{suffix}")


def _longest(host: str, candidates: list[tuple[str, str]]) -> tuple[str, str] | None:
    matches = [(s, n) for s, n in candidates if s and _covers(host, s)]
    return max(matches, key=lambda m: len(m[0]), default=None)


def _clean(suffix: str) -> str:
    return suffix.strip().lower().lstrip("*.").rstrip(".")


def known_platform(host: str | None) -> PlatformMatch | None:
    """Plataforma de la lista integrada que cubre `host`, si la hay."""
    if not host:
        return None
    found = _longest(host.lower().rstrip("."), list(KNOWN_PLATFORMS))
    return PlatformMatch(name=found[1], suffix=found[0], source="builtin") if found else None


def detect(host: str | None, catalog: list[dict[str, Any]]) -> PlatformMatch | None:
    """Plataforma del host: primero el catálogo (`[{name, host_suffixes}]`), luego la lista integrada."""
    if not host or is_ip(host):
        return None
    host = host.lower().rstrip(".")
    pairs = [
        (_clean(s), p["name"])
        for p in catalog
        for s in p.get("host_suffixes") or []
        if isinstance(s, str)
    ]
    found = _longest(host, pairs)
    if found:
        return PlatformMatch(name=found[1], suffix=found[0], source="catalog")
    return known_platform(host)


SOURCE_LABELS = {"catalog": "Catálogo de proveedores", "builtin": "Lista integrada"}


class PlatformTool(Tool):
    key = "platform"
    name = "Detección de plataforma"
    description = (
        "Rellena «Plataforma» de una URL o un dominio a partir de su host (p. ej. un sitio en "
        "netlify.app): primero con los dominios de los "
        "proveedores del catálogo y, si no, con una lista integrada de servicios conocidos (Google "
        "Drive, Firebase, GitHub Pages, Netlify, Telegram…). No sale a la red y nunca cambia una "
        "plataforma ya puesta."
    )
    asset_types = frozenset({AssetType.URL, AssetType.DOMAIN})
    writes = ("platform",)
    default_config = DefaultConfig(enabled=True, trigger_on_create=True)
    needs_platform_catalog = True
    criteria = (
        "Compara el host de la URL (sin mirar la ruta) o el dominio con los dominios del servicio "
        "(«host_suffixes») de los proveedores activos del catálogo.",
        "Si ninguno coincide, usa la lista integrada de plataformas conocidas.",
        "Dentro de cada fuente gana el dominio más largo: sites.google.com antes que google.com.",
        "Solo rellena «Plataforma» si está vacía; si ya tiene otra, la deja y lo indica.",
        "Las URLs con una IP como host no tienen plataforma.",
    )

    def run(
        self, asset: AssetSnapshot, settings: dict[str, Any], params: dict[str, Any]
    ) -> ToolResult:
        host = target_host(asset.type, asset.value)
        output: dict[str, Any] = {"host": host}
        if host and is_ip(host):
            output["note"] = "El host es una IP: no hay plataforma que detectar"
            return ToolResult(output=output)
        match = detect(host, params.get("platform_catalog") or [])
        if match is None:
            output["note"] = "El host no es de ninguna plataforma conocida ni del catálogo"
            return ToolResult(output=output)
        output.update(
            detected_platform=match.name,
            platform_source=SOURCE_LABELS[match.source],
            matched_suffix=match.suffix,
        )
        current = (asset.platform or "").strip()
        if not current:
            return ToolResult(changes={"platform": match.name}, output=output)
        if current.lower() != match.name.lower():
            output["note"] = (
                f"El activo ya tiene la plataforma «{current}»: no se cambia. Si la detectada es "
                "la correcta, cámbiala a mano."
            )
        return ToolResult(output=output)
