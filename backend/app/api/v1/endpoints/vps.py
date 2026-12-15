"""VPS de salida (WireGuard, SSH o SOCKS5), configurable en Configuración → VPS de salida."""

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require
from app.core import secrets
from app.core.database import get_db
from app.core.permissions import Perm
from app.schemas.vps import VpsCheckRead, VpsRead, VpsTestRead, VpsUpdate
from app.services import vps_service

router = APIRouter()

CAN_MANAGE = [Depends(require(Perm.SETTINGS_MANAGE))]


@router.get("", response_model=VpsRead)
async def get_vps(db: AsyncSession = Depends(get_db)) -> VpsRead:
    try:
        return VpsRead.model_validate(vps_service.summary(await vps_service.get(db)))
    except secrets.SecretsError as e:
        # Config guardada pero ilegible (falta la clave o cambió): se puede borrar o reemplazar.
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(e)) from e


@router.put("", response_model=VpsRead, dependencies=CAN_MANAGE)
async def put_vps(data: VpsUpdate, db: AsyncSession = Depends(get_db)) -> VpsRead:
    """Guarda (o reemplaza) la config con el método elegido. El túnel se rehace en la siguiente
    ejecución o al probar la conexión."""
    try:
        conn = await vps_service.save(
            db,
            data.name,
            data.config,
            protocol=data.protocol,
            **data.model_dump(include={"host", "port", "username", "password", "private_key",
                                       "host_key"}),
        )
    except vps_service.VpsConfigError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e)) from e
    return VpsRead.model_validate(vps_service.summary(conn))


@router.delete("", status_code=status.HTTP_204_NO_CONTENT, dependencies=CAN_MANAGE)
async def delete_vps(db: AsyncSession = Depends(get_db)) -> Response:
    """Borra la config y retira el túnel. Las herramientas con «Salir por el VPS» fallarán hasta
    que se configure otro."""
    await vps_service.delete(db)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/check", response_model=VpsCheckRead)
async def check_vps(db: AsyncSession = Depends(get_db)) -> VpsCheckRead:
    """¿Disponible? Levanta el túnel si hace falta y comprueba que está sano (lo mismo que hace el
    worker antes de una ejecución por el VPS). Lo usa la marca «VPS» del detalle del activo."""
    return VpsCheckRead.model_validate(await vps_service.check(db))


@router.post("/test", response_model=VpsTestRead, dependencies=CAN_MANAGE)
async def test_vps(db: AsyncSession = Depends(get_db)) -> VpsTestRead:
    """Levanta el túnel si hace falta y devuelve la IP pública de salida."""
    return VpsTestRead.model_validate(await vps_service.test(db))
