"""IOCs propuestos de un activo: valores técnicos que han encontrado las herramientas y que aún no
están marcados en él. Se calculan al consultarlos (no se guardan) y nunca se marcan solos: el
analista los acepta, uno a uno o todos (ver «IOCs» en CLAUDE.md).

Fuentes, con el mismo contexto que los botones «IOC» del detalle del activo:
- DNS: IPs de los registros A y AAAA.
- Web: URL raíz del dominio (en URLs, la URL final), indicadores de kit y destinos de los datos
  del análisis de phishing, y dominios hermanos del certificado TLS (de la última captura de cada
  web y ruta), salvo los dominios legítimos (legit_domain_service).
- Dirbuster: archivos (posibles kits) y paneles encontrados.
- Contenido descargable: SHA-256 de los ficheros que ha descargado.
No se proponen los dominios de terceros a los que llama la página: casi siempre son CDNs y
servicios legítimos (siguen pudiéndose marcar a mano).
"""

import uuid

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.asset import Asset, AssetType
from app.models.ioc import Ioc, IocSighting, IocType
from app.models.tool import ToolRun, ToolRunStatus
from app.models.web_capture import WebCapture
from app.schemas.ioc import IocCreate, IocSuggestion, normalize_ioc
from app.services import ioc_service, legit_domain_service
from app.tools.domains import target_host

# Indicador de kit (clave del contenedor de captura) → tipo de IOC.
INDICATOR_IOC = {
    "telegram_bot": IocType.TELEGRAM_BOT,
    "telegram_chat": IocType.TELEGRAM_CHAT,
    "webhook": IocType.WEBHOOK,
    "form_service": IocType.URL,
    "backend_service": IocType.URL,
}
DIRBUSTER_RUNS = 20
DOWNLOAD_RUNS = 20
CONTEXT_MAX = 255


async def _latest_run_id(db: AsyncSession, asset_id: uuid.UUID, tool_key: str) -> uuid.UUID | None:
    return await db.scalar(
        select(ToolRun.id)
        .where(
            ToolRun.asset_id == asset_id,
            ToolRun.tool_key == tool_key,
            ToolRun.status == ToolRunStatus.SUCCESS,
        )
        .order_by(ToolRun.finished_at.desc())
        .limit(1)
    )


async def _latest_captures(db: AsyncSession, asset_id: uuid.UUID) -> list[WebCapture]:
    """Última captura de cada web (host) y de cada ruta descubierta."""
    result = await db.execute(
        select(WebCapture)
        .where(WebCapture.asset_id == asset_id)
        .ext(distinct_on(WebCapture.host, WebCapture.path))
        .order_by(WebCapture.host, WebCapture.path, WebCapture.captured_at.desc())
    )
    return list(result.scalars().all())


async def suggestions(db: AsyncSession, asset: Asset) -> list[IocSuggestion]:
    found: dict[tuple[str, str], IocSuggestion] = {}

    def add(type_: IocType, raw: str, context: str, source: str, run_id: uuid.UUID | None) -> None:
        try:
            value = normalize_ioc(type_, str(raw))
        except ValueError:
            return
        found.setdefault(
            (type_.value, value),
            IocSuggestion(
                type=type_,
                value=value,
                context=context[:CONTEXT_MAX],
                source=source,
                tool_run_id=run_id,
            ),
        )

    records = asset.dns_records or {}
    if records:
        dns_run = await _latest_run_id(db, asset.id, "dns")
        for rtype in ("A", "AAAA"):
            for ip in records.get(rtype, []):
                add(IocType.IP, ip, f"DNS · {rtype}", "dns", dns_run)

    # La web propia del activo: la raíz del dominio o, en URLs, la captura de la propia URL.
    own_host = target_host(asset.type, asset.value)
    own_label = "URL final de la URL" if asset.type == AssetType.URL else "URL raíz del dominio"
    legit = await legit_domain_service.domains(db)
    for cap in await _latest_captures(db, asset.id):
        root = cap.path is None
        source = "web" if root else "dirbuster"
        place = cap.host if root else f"{cap.host}{cap.path}"
        # La visita principal y las de otros user agents que vieron un contenido distinto (un kit
        # que solo se enseña a móviles tiene sus indicadores en la variante).
        visits = [(None, cap.reachable, cap.final_url, cap.analysis)] + [
            (v.get("label"), v.get("reachable"), v.get("final_url"), v.get("analysis"))
            for v in cap.ua_variants or []
        ]
        for ua_label, reachable, final_url, analysis_data in visits:
            where = f"{place} · {ua_label}" if ua_label else place
            if root and cap.host == own_host and reachable and final_url:
                label = f"{own_label} · {ua_label}" if ua_label else own_label
                add(IocType.URL, final_url, label, source, cap.tool_run_id)
            analysis = analysis_data or {}
            for ind in analysis.get("indicators") or []:
                add(
                    INDICATOR_IOC.get(str(ind.get("kind")), IocType.OTHER),
                    ind.get("value") or "",
                    f"Web · {where} · {ind.get('label') or ind.get('kind')}",
                    source,
                    cap.tool_run_id,
                )
            for dest in analysis.get("data_destinations") or []:
                add(
                    IocType.URL,
                    dest.get("url") or "",
                    f"Web · {where} · destino de datos",
                    source,
                    cap.tool_run_id,
                )
        tls = legit_domain_service.filter_tls(cap.tls, cap.host, legit) or {}
        for san in tls.get("foreign_sans") or []:
            add(IocType.DOMAIN, san, f"Certificado TLS de {cap.host}", source, cap.tool_run_id)

    runs = await db.execute(
        select(ToolRun)
        .where(
            ToolRun.asset_id == asset.id,
            ToolRun.tool_key == "dirbuster",
            ToolRun.status == ToolRunStatus.SUCCESS,
        )
        .order_by(ToolRun.finished_at.desc())
        .limit(DIRBUSTER_RUNS)
    )
    for run in runs.scalars():
        output = run.output or {}
        for url in output.get("archives") or []:
            add(IocType.URL, url, "Rutas descubiertas · archivo", "dirbuster", run.id)
        for url in output.get("admin_panels") or []:
            add(IocType.URL, url, "Rutas descubiertas · panel", "dirbuster", run.id)

    # Ficheros descargados: cada hash distinto que ha servido la URL (puede cambiar con el tiempo).
    downloads = await db.execute(
        select(ToolRun)
        .where(
            ToolRun.asset_id == asset.id,
            ToolRun.tool_key == "download",
            ToolRun.status == ToolRunStatus.SUCCESS,
        )
        .order_by(ToolRun.finished_at.desc())
        .limit(DOWNLOAD_RUNS)
    )
    for run in downloads.scalars():
        output = run.output or {}
        if output.get("is_file") and output.get("sha256"):
            what = output.get("filename") or output.get("kind") or "fichero"
            add(
                IocType.HASH_SHA256,
                output["sha256"],
                f"Contenido descargable · {what}",
                "download",
                run.id,
            )

    marked = await db.execute(
        select(Ioc.type, Ioc.value)
        .join(IocSighting, IocSighting.ioc_id == Ioc.id)
        .where(IocSighting.asset_id == asset.id)
    )
    already = {(t, v) for t, v in marked.all()}
    return [s for key, s in found.items() if key not in already]


async def accept(db: AsyncSession, asset: Asset, keys: set[tuple[str, str]] | None) -> int:
    """Marca como IOC las propuestas indicadas (tipo y valor), o todas si `keys` es None, con su
    herramienta y ejecución de origen. Se recalculan aquí: el cliente no fija el origen."""
    chosen = [
        s for s in await suggestions(db, asset) if keys is None or (s.type.value, s.value) in keys
    ]
    for s in chosen:
        await ioc_service.mark(
            db,
            IocCreate(type=s.type, value=s.value, asset_id=asset.id, context=s.context),
            source=s.source,
            tool_run_id=s.tool_run_id,
            commit=False,
        )
    await db.commit()
    return len(chosen)
