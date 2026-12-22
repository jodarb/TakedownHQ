"""Configuración general de la aplicación (app_settings, una sola fila). Los servicios la leen con
`get` en cada uso, así que un cambio vale desde la siguiente petición o pasada del planificador."""

from datetime import timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.app_settings import APP_SETTINGS_ID, AppSettings
from app.models.ioc import Tlp
from app.schemas.app_settings import AppSettingsUpdate
from app.tools import user_agents as user_agent_list


async def get(db: AsyncSession) -> AppSettings:
    """La configuración; si aún no existe, la crea con los valores por defecto."""
    row = await db.get(AppSettings, APP_SETTINGS_ID)
    if row is not None:
        return row
    row = AppSettings(id=APP_SETTINGS_ID)
    db.add(row)
    try:
        await db.commit()
    except IntegrityError:  # Otra petición la creó a la vez.
        await db.rollback()
        return await db.get(AppSettings, APP_SETTINGS_ID)  # type: ignore[return-value]
    await db.refresh(row)
    return row


async def update(db: AsyncSession, data: AppSettingsUpdate) -> AppSettings:
    row = await get(db)
    # Un cliente que no envía las columnas de la lista de activos o los user agents no los cambia.
    exclude = {
        f for f in ("asset_list_columns", "extra_user_agents") if f not in data.model_fields_set
    }
    for field, value in data.model_dump(exclude=exclude).items():
        setattr(row, field, value.value if isinstance(value, Tlp) else value)
    await db.commit()
    await db.refresh(row)
    return row


async def schedule_inactivity(db: AsyncSession) -> timedelta:
    return timedelta(days=(await get(db)).schedule_inactivity_days)


async def evidence_max_bytes(db: AsyncSession) -> int:
    return (await get(db)).evidence_max_mb * 1024 * 1024


async def ioc_default_tlp(db: AsyncSession) -> Tlp:
    return Tlp((await get(db)).ioc_default_tlp)


async def user_agents(db: AsyncSession) -> list[dict]:
    """User agents de la rotación de «Webs y capturas»: los de por defecto y los añadidos."""
    return user_agent_list.resolve((await get(db)).extra_user_agents)


async def direct_egress_allowed(db: AsyncSession) -> bool:
    """Si las herramientas que tocan al objetivo pueden salir por la IP del servidor (sin VPS)."""
    return (await get(db)).allow_direct_egress
