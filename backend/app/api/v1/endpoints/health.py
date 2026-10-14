from fastapi import APIRouter, Depends
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.schemas.health import ComponentStatus, HealthResponse

router = APIRouter()


@router.get("", response_model=HealthResponse)
async def health(db: AsyncSession = Depends(get_db)) -> HealthResponse:
    database: ComponentStatus = "ok"
    try:
        await db.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001  (cualquier fallo es «error» en el health check)
        database = "error"

    redis_status: ComponentStatus = "ok"
    client = Redis.from_url(settings.redis_url)
    try:
        await client.ping()
    except Exception:  # noqa: BLE001  (cualquier fallo es «error» en el health check)
        redis_status = "error"
    finally:
        await client.aclose()

    overall: ComponentStatus = "ok" if database == redis_status == "ok" else "error"
    return HealthResponse(status=overall, database=database, redis=redis_status)
