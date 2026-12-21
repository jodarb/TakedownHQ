import base64
import binascii
import hashlib
import uuid
from pathlib import Path, PurePath
from typing import Any

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.evidence import Evidence
from app.models.user import User, actor_fields
from app.services import settings_service

_CHUNK = 1024 * 1024


class EvidenceTooLargeError(Exception):
    """El fichero supera el máximo de la configuración general (`evidence_max_mb`). Se traduce a
    413."""


class EmptyEvidenceError(Exception):
    """Fichero vacío. Se traduce a 422."""


def evidence_root() -> Path:
    return Path(settings.evidence_dir).resolve()


def _clean_filename(name: str | None) -> str:
    # Solo el nombre (sin rutas) y sin caracteres de control; se usa para mostrar y descargar.
    base = PurePath((name or "").replace("\\", "/")).name
    base = "".join(ch for ch in base if ch.isprintable()).strip()
    return base[:255] or "fichero"


async def create_evidence(
    db: AsyncSession,
    asset_id: uuid.UUID,
    file: UploadFile,
    title: str,
    note: str | None,
    actor: User | None = None,
    case_id: uuid.UUID | None = None,
) -> Evidence:
    """Guarda el fichero en disco (calculando SHA-256 y tamaño) y registra la evidencia, con el
    usuario que la sube como autor, en el caso `case_id` (ya comprobado que es del activo) o, sin
    él, en el activo."""
    max_bytes = await settings_service.evidence_max_bytes(db)
    evidence_id = uuid.uuid4()
    relative = f"{asset_id}/{evidence_id}"
    path = evidence_root() / relative
    path.parent.mkdir(parents=True, exist_ok=True)

    digest = hashlib.sha256()
    size = 0
    try:
        with path.open("wb") as out:
            while chunk := await file.read(_CHUNK):
                size += len(chunk)
                if size > max_bytes:
                    raise EvidenceTooLargeError(
                        f"El fichero supera el máximo de {max_bytes // 2**20} MB"
                    )
                digest.update(chunk)
                out.write(chunk)
        if size == 0:
            raise EmptyEvidenceError("El fichero está vacío")
    except BaseException:
        path.unlink(missing_ok=True)
        raise

    evidence = Evidence(
        id=evidence_id,
        asset_id=asset_id,
        case_id=case_id,
        title=title.strip(),
        note=(note or "").strip() or None,
        filename=_clean_filename(file.filename),
        content_type=(file.content_type or "application/octet-stream")[:255],
        size=size,
        sha256=digest.hexdigest(),
        storage_path=relative,
        **actor_fields(actor),
    )
    db.add(evidence)
    try:
        await db.commit()
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    await db.refresh(evidence)
    return evidence


async def store_tool_file(
    db: AsyncSession, asset_id: uuid.UUID, tool_key: str, run_id: uuid.UUID, file: dict[str, Any]
) -> str:
    """Guarda como evidencia un fichero que devuelve una herramienta (`ToolResult.files`), sin
    hacer commit. Comprueba que el contenido coincide con el SHA-256 declarado y no repite un
    fichero que el activo ya tenga. Devuelve qué ha pasado, para el resumen de la ejecución."""
    try:
        data = base64.b64decode(file.get("content_b64") or "", validate=True)
    except (binascii.Error, ValueError):
        return "No se guardó: el contenido no es válido"
    if not data:
        return "No se guardó: el fichero está vacío"
    digest = hashlib.sha256(data).hexdigest()
    if file.get("sha256") and file["sha256"] != digest:
        return "No se guardó: el contenido no coincide con su SHA-256"
    max_bytes = await settings_service.evidence_max_bytes(db)
    if len(data) > max_bytes:
        return (
            f"No se guardó: supera el máximo de las evidencias ({max_bytes // 2**20} MB, "
            "Configuración → General)"
        )
    existing = await db.scalar(
        select(Evidence.id).where(Evidence.asset_id == asset_id, Evidence.sha256 == digest).limit(1)
    )
    if existing is not None:
        return "Ya estaba guardado como evidencia"

    evidence_id = uuid.uuid4()
    relative = f"{asset_id}/{evidence_id}"
    path = evidence_root() / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    db.add(
        Evidence(
            id=evidence_id,
            asset_id=asset_id,
            title=str(file.get("title") or "Fichero de la herramienta")[:200],
            note=(str(file.get("note") or "").strip() or None),
            filename=_clean_filename(file.get("filename")),
            content_type=str(file.get("content_type") or "application/octet-stream")[:255],
            size=len(data),
            sha256=digest,
            storage_path=relative,
            tool_key=tool_key,
            tool_run_id=run_id,
        )
    )
    return "Guardado como evidencia"


async def list_evidence(db: AsyncSession, asset_id: uuid.UUID) -> list[Evidence]:
    result = await db.execute(
        select(Evidence)
        .where(Evidence.asset_id == asset_id)
        .order_by(Evidence.uploaded_at.desc(), Evidence.id)
    )
    return list(result.scalars().all())


async def get_evidence(db: AsyncSession, evidence_id: uuid.UUID) -> Evidence | None:
    return await db.get(Evidence, evidence_id)
