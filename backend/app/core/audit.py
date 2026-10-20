"""Registro de auditoría (`models/audit.AuditEvent`): un middleware anota, al terminar cada
petición, quién hizo qué, con el código de respuesta. Se anotan:

- todas las peticiones que modifican algo (POST, PUT, PATCH, DELETE) de un usuario con sesión,
  también las rechazadas (403, 409…);
- los intentos de login, con el usuario intentado;
- las lecturas sensibles de `AUDITED_READS` (exportar IOCs, descargar evidencias).

No se anotan las peticiones sin sesión (401) ni las de `SKIPPED` (comprobaciones periódicas de la
UI). El detalle lleva los parámetros de la ruta y de la query y lo que añada el endpoint con
`note()`; nunca el cuerpo (puede llevar contraseñas o la config del VPS)."""

import logging
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import Request, Response

from app.core.database import get_db
from app.models.audit import AuditEvent

logger = logging.getLogger(__name__)

AUDITED_READS = frozenset({"export_iocs", "download_evidence"})
# La UI llama a /vps/check cada minuto para pintar el estado del VPS.
SKIPPED = frozenset({"check_vps"})
_UNSAFE = frozenset({"POST", "PUT", "PATCH", "DELETE"})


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
        method=request.method,
        path=request.url.path[:512],
        status_code=response.status_code,
        ip=client_ip(request),
        detail=detail or None,
    )


async def audit_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    response = await call_next(request)
    try:
        entry = _entry(request, response)
        if entry is not None:
            # La misma BD que los endpoints (en los tests, la que fije `dependency_overrides`).
            factory = request.app.dependency_overrides.get(get_db, get_db)
            async for db in factory():
                db.add(entry)
                await db.commit()
    except Exception:  # La auditoría no debe tumbar la respuesta, pero el fallo queda en el log.
        logger.exception("No se pudo guardar la entrada de auditoría de %s", request.url.path)
    return response
