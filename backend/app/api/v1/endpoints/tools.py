from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.tool import ToolConfig
from app.schemas.tool import ToolConfigRead, ToolConfigUpdate, ToolRead, ToolSettingRead
from app.services import tool_service
from app.tools import TOOLS, Tool

router = APIRouter()


def _read(tool: Tool, config: ToolConfig) -> ToolRead:
    return ToolRead(
        key=tool.key,
        name=tool.name,
        description=tool.description,
        asset_types=sorted(tool.asset_types, key=lambda t: t.value),
        writes=list(tool.writes),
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


@router.get("", response_model=list[ToolRead])
async def list_tools(db: AsyncSession = Depends(get_db)) -> list[ToolRead]:
    """Catálogo de herramientas con su configuración."""
    configs = await tool_service.get_configs(db)
    return [_read(tool, configs[key]) for key, tool in TOOLS.items()]


@router.put("/{tool_key}/config", response_model=ToolRead)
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
