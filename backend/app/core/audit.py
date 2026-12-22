"""Registros de auditoría y de acceso, que escribe un middleware al terminar cada petición.

**Auditoría** (`models/audit.AuditEvent`): quién hizo qué, con el código de respuesta. Se anotan:

- todas las peticiones que modifican algo (POST, PUT, PATCH, DELETE) de un usuario con sesión,
  también las rechazadas (403, 409…);
- los intentos de login, con el usuario intentado;
- las lecturas sensibles de `AUDITED_READS` (exportar IOCs o activos, descargar evidencias, exportar o descargar
registros).

Cada acción va a un registro (`category_for`): **administración** (configuración), **usuarios**
(cuentas y sesiones) o **actividad** (el resto: activos, herramientas, casos, IOCs…). No se anotan
las peticiones sin sesión (401) ni las de `SKIPPED` (comprobaciones periódicas de la UI). El detalle
lleva los parámetros de la ruta y de la query y lo que añada el endpoint con `note()`; nunca el
cuerpo (puede llevar contraseñas o la config del VPS).

**Acceso** (`models/audit.AccessLogEntry`): una línea por petición a la API, como el `access.log`
de Apache, también las de lectura y las rechazadas sin sesión. Se borra lo que tenga más de
`AppSettings.access_log_days` (tarea `audit.purge_access_log`)."""

import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import Request, Response

from app.core.config import settings
from app.core.database import get_db
from app.models.audit import AccessLogEntry, AuditCategory, AuditEvent

logger = logging.getLogger(__name__)

AUDITED_READS = frozenset(
    {
        "export_iocs",
        "export_assets",
        "download_evidence",
        "export_access_log",
        "download_audit_log",
    }
)
# La UI llama a /vps/check cada minuto para pintar el estado del VPS.
SKIPPED = frozenset({"check_vps"})
_UNSAFE = frozenset({"POST", "PUT", "PATCH", "DELETE"})

# Registro de cada acción (nombre del endpoint). Lo que no está aquí es actividad.
_CATEGORIES: dict[str, AuditCategory] = {
    **dict.fromkeys(
        (
            "login",
            "logout",
            "change_password",
            "create_user",
            "update_user",
            "reset_user_password",
        ),
        AuditCategory.USERS,
    ),
    **dict.fromkeys(
        (
            "put_settings",
            "put_credit_settings",
            "apply_credit_defaults",
            "put_client_credits",
            "delete_client_credits",
            "update_tool_config",
            "put_tool_wordlist",
            "put_tool_api_keys",
            "put_vps",
            "delete_vps",
            "test_vps",
            "add_legit_domain",
            "remove_legit_domain",
            "create_lifecycle_rule",
            "update_lifecycle_rule",
            "reorder_lifecycle_rules",
            "delete_lifecycle_rule",
            "create_provider",
            "update_provider",
            "delete_provider",
            "create_client",
            "update_client",
            "delete_client",
            "set_official_domains",
            "export_access_log",
            "download_audit_log",
        ),
        AuditCategory.ADMIN,
    ),
}


def category_for(action: str) -> AuditCategory:
    return _CATEGORIES.get(action, AuditCategory.ACTIVITY)


def actions_in(category: AuditCategory) -> list[str]:
    """Acciones fijas de un registro (para actividad, la lista está vacía: es «el resto»)."""
    return sorted(a for a, c in _CATEGORIES.items() if c == category)


def note(request: Request, **detail: Any) -> None:
    """Añade datos al detalle de la entrada de auditoría de esta petición."""
    if not hasattr(request.state, "audit_detail"):
        request.state.audit_detail = {}
    request.state.audit_detail.update(detail)


def client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _entry(request: Request, response: Response) -> AuditEvent | None:
    route = request.scope.get("route")
    action = getattr(route, "name", None)
    if not action or action in SKIPPED:
        return None
    if request.method not in _UNSAFE and action not in AUDITED_READS:
        return None
    user = getattr(request.state, "user", None)
    username = user.username if user else getattr(request.state, "audit_username", None)
    if username is None:
        return None
    detail: dict[str, Any] = {k: str(v) for k, v in request.scope.get("path_params", {}).items()}
    if request.query_params:
        detail["query"] = dict(request.query_params)
    detail.update(getattr(request.state, "audit_detail", {}))
    return AuditEvent(
        user_id=user.id if user else None,
        username=username[:64],
        action=action[:64],
        category=category_for(action).value,
        method=request.method,
        path=request.url.path[:512],
        status_code=response.status_code,
        ip=client_ip(request),
        detail=detail or None,
    )


def _access(request: Request, response: Response, duration: float) -> AccessLogEntry | None:
    """Línea del registro de acceso: toda petición a la API."""
    if not request.url.path.startswith(settings.api_v1_prefix):
        return None
    user = getattr(request.state, "user", None)
    path = request.url.path + (f"?{request.url.query}" if request.url.query else "")
    length = response.headers.get("content-length")
    return AccessLogEntry(
        ip=client_ip(request),
        user_id=user.id if user else None,
        username=user.username[:64] if user else None,
        method=request.method[:10],
        path=path[:2048],
        http_version=str(request.scope.get("http_version", "1.1"))[:8],
        status_code=response.status_code,
        size=int(length) if length and length.isdigit() else None,
        duration_ms=round(duration * 1000),
        referer=(request.headers.get("referer") or "")[:512] or None,
        user_agent=(request.headers.get("user-agent") or "")[:512] or None,
    )


async def audit_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    started = time.perf_counter()
    response = await call_next(request)
    try:
        rows = [
            row
            for row in (
                _entry(request, response),
                _access(request, response, time.perf_counter() - started),
            )
            if row is not None
        ]
        if rows:
            # La misma BD que los endpoints (en los tests, la que fije `dependency_overrides`).
            factory = request.app.dependency_overrides.get(get_db, get_db)
            async for db in factory():
                db.add_all(rows)
                await db.commit()
    except Exception:  # La auditoría no debe tumbar la respuesta, pero el fallo queda en el log.
        logger.exception("No se pudo guardar la auditoría de %s", request.url.path)
    return response
