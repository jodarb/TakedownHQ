from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require
from app.core.database import get_db
from app.core.permissions import Perm
from app.schemas.legit_domain import LegitDomainCreate, LegitDomainRead
from app.services import legit_domain_service
from app.services.exceptions import ConflictError

router = APIRouter()

CAN_MANAGE = [Depends(require(Perm.SETTINGS_MANAGE))]


@router.get("", response_model=list[LegitDomainRead])
async def list_legit_domains(db: AsyncSession = Depends(get_db)) -> list[LegitDomainRead]:
    """Dominios legítimos (por orden alfabético)."""
    return [LegitDomainRead.model_validate(d) for d in await legit_domain_service.list_domains(db)]


@router.post(
    "",
    response_model=LegitDomainRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=CAN_MANAGE,
)
async def add_legit_domain(
    data: LegitDomainCreate, db: AsyncSession = Depends(get_db)
) -> LegitDomainRead:
    try:
        return LegitDomainRead.model_validate(await legit_domain_service.add(db, data))
    except ConflictError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e)) from e


@router.delete("/{domain}", status_code=status.HTTP_204_NO_CONTENT, dependencies=CAN_MANAGE)
async def remove_legit_domain(domain: str, db: AsyncSession = Depends(get_db)) -> Response:
    if not await legit_domain_service.remove(db, domain):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No está en la lista")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
