from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require
from app.core.database import get_db
from app.core.permissions import Perm
from app.models.tool import ToolConfig, ToolWordlist
from app.schemas.tool import (
    ToolConfigRead,
    ToolConfigUpdate,
    ToolRead,
    ToolSettingRead,
    ToolWordlistRead,
)
from app.services import tool_service
from app.tools import TOOLS, Tool

router = APIRouter()

CAN_MANAGE = [Depends(require(Perm.SETTINGS_MANAGE))]

WORDLIST_PREVIEW = 40


def _read(tool: Tool, config: ToolConfig) -> ToolRead:
    return ToolRead(
        key=tool.key,
        name=tool.name,
        description=tool.description,
        asset_types=sorted(tool.asset_types, key=lambda t: t.value),
        writes=list(tool.writes),
        manual_only=tool.manual_only,
        manual_only_types=sorted(tool.manual_only_types, key=lambda t: t.value),
        needs_wordlist=tool.needs_wordlist,
        wordlist_noun=tool.wordlist_noun,
        supports_vps=tool.supports_vps,
        needs_legit_domains=tool.needs_legit_domains,
        needs_user_agents=tool.needs_user_agents,
        legit_domains_usage=tool.legit_domains_usage,
        criteria=list(tool.criteria),
        settings_schema=[
            ToolSettingRead(
                key=s.key,
                label=s.label,
                default=s.default,
                minimum=s.minimum,
                maximum=s.maximum,
                help=s.help,
            )
            for s in tool.settings_schema
        ],
        # Parámetros con sus valores por defecto aplicados.
        config=ToolConfigRead.model_validate(config).model_copy(
            update={"settings": tool.resolve_settings(config.settings)}
        ),
    )


def _wordlist_read(wordlist: ToolWordlist) -> ToolWordlistRead:
    return ToolWordlistRead(
        tool_key=wordlist.tool_key,
        filename=wordlist.filename,
        line_count=wordlist.line_count,
        updated_at=wordlist.updated_at,
        preview=wordlist.content.splitlines()[:WORDLIST_PREVIEW],
    )


@router.get("", response_model=list[ToolRead])
async def list_tools(db: AsyncSession = Depends(get_db)) -> list[ToolRead]:
    """Catálogo de herramientas con su configuración."""
    configs = await tool_service.get_configs(db)
    return [_read(tool, configs[key]) for key, tool in TOOLS.items()]


@router.put("/{tool_key}/config", response_model=ToolRead, dependencies=CAN_MANAGE)
async def update_tool_config(
    tool_key: str, data: ToolConfigUpdate, db: AsyncSession = Depends(get_db)
) -> ToolRead:
    try:
        config = await tool_service.update_config(db, tool_key, data)
    except tool_service.ToolNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tool not found") from e
    except tool_service.ToolSettingsError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e)) from e
    return _read(TOOLS[tool_key], config)


@router.get("/{tool_key}/wordlist", response_model=ToolWordlistRead | None)
async def get_tool_wordlist(
    tool_key: str, db: AsyncSession = Depends(get_db)
) -> ToolWordlistRead | None:
    """Diccionario actual de la herramienta (hoy solo «dirbuster»), o `null` si no hay ninguno."""
    try:
        wordlist = await tool_service.get_wordlist(db, tool_key)
    except tool_service.ToolNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tool not found") from e
    return _wordlist_read(wordlist) if wordlist else None


@router.put("/{tool_key}/wordlist", response_model=ToolWordlistRead, dependencies=CAN_MANAGE)
async def put_tool_wordlist(
    tool_key: str, file: UploadFile = File(...), db: AsyncSession = Depends(get_db)
) -> ToolWordlistRead:
    """Sube un diccionario (.txt, una ruta por línea). Reemplaza por completo el anterior."""
    raw = (await file.read()).decode("utf-8", "replace")
    try:
        wordlist = await tool_service.set_wordlist(
            db, tool_key, file.filename or "diccionario.txt", raw
        )
    except tool_service.ToolNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tool not found") from e
    except tool_service.ToolParamsError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e)) from e
    return _wordlist_read(wordlist)
