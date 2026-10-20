"""Visibilidad por cliente (fase B): qué activos ve un usuario.

Admins y masters ven siempre todo. Un lector o un analista ve todos los clientes
(`User.all_clients`) o una selección (`user_clients`), y los activos sin cliente solo si se le
marca (`User.see_unassigned`). Lo que cuelga de un activo (historial, ejecuciones, capturas,
evidencias, avistamientos de IOCs) se ve si se ve el activo; un IOC, si tiene algún avistamiento
visible, y solo esos avistamientos.

Lo que no se ve responde 404, nunca 403: no se revela que existe. Los servicios reciben un
`ClientScope` (por defecto `FULL`: el planificador, el worker y los tests ven todo)."""

import uuid
from dataclasses import dataclass, field

from sqlalchemy import ColumnElement, Select, false, or_, true

from app.models.asset import Asset


@dataclass(frozen=True)
class ClientScope:
    all: bool
    client_ids: frozenset[uuid.UUID] = field(default_factory=frozenset)
    unassigned: bool = False

    def allows(self, client_id: uuid.UUID | None) -> bool:
        """¿Ve los activos de ese cliente (None = sin cliente)?"""
        if self.all:
            return True
        return self.unassigned if client_id is None else client_id in self.client_ids

    def asset_clause(self) -> ColumnElement[bool]:
        """Condición SQL sobre `Asset` (o una consulta que lo incluya)."""
        if self.all:
            return true()
        conditions: list[ColumnElement[bool]] = []
        if self.client_ids:
            conditions.append(Asset.client_id.in_(self.client_ids))
        if self.unassigned:
            conditions.append(Asset.client_id.is_(None))
        return or_(*conditions) if conditions else false()

    def where(self, stmt: Select) -> Select:
        return stmt if self.all else stmt.where(self.asset_clause())


FULL = ClientScope(all=True)
