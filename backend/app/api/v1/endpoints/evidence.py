import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.services import evidence_service

router = APIRouter()


@router.get("/{evidence_id}/file", response_class=FileResponse)
async def download_evidence(
    evidence_id: uuid.UUID, db: AsyncSession = Depends(get_db)
) -> FileResponse:
    """Descarga el fichero. Siempre como adjunto y sin tipo ejecutable por el navegador: una
    evidencia puede ser contenido malicioso (HTML de phishing, scripts…)."""
    evidence = await evidence_service.get_evidence(db, evidence_id)
    if evidence is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence not found")
    root = evidence_service.evidence_root()
    path = (root / evidence.storage_path).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence file not found")
    return FileResponse(
        path,
        media_type="application/octet-stream",
        filename=evidence.filename,
        content_disposition_type="attachment",
        headers={
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "sandbox",
            "Cache-Control": "private, no-store",
        },
    )
