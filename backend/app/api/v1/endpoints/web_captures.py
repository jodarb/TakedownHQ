import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.services import web_capture_service

router = APIRouter()


@router.get("/{capture_id}/screenshot", response_class=FileResponse)
async def get_screenshot(capture_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> FileResponse:
    """Imagen PNG de una captura (volumen de capturas, montado en solo lectura)."""
    capture = await web_capture_service.get_capture(db, capture_id)
    if capture is None or not capture.screenshot_path:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Screenshot not found")
    # Rutas locales del volumen de capturas: operaciones instantáneas, no bloquean en la práctica.
    root = Path(settings.captures_dir).resolve()  # noqa: ASYNC240
    path = (root / capture.screenshot_path).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Screenshot not found")
    return FileResponse(
        path, media_type="image/png", headers={"Cache-Control": "private, max-age=86400"}
    )
