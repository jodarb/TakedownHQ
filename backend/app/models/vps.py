from sqlalchemy import Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin

# Única fila de la tabla: de momento hay un solo VPS de salida.
VPS_ID = 1


class VpsConnection(TimestampMixin, Base):
    """VPS de salida: por él salen las herramientas que tocan al objetivo cuando tienen activado
    «Salir por el VPS» (ToolConfig.use_vps). Una sola fila (`id` = VPS_ID).

    `protocol` es el método: "wireguard" (`config` = el fichero de wg-quick tal cual), "ssh" o
    "socks5" (`config` = JSON; ver vps_service). La config es secreta: se guarda cifrada y la API
    nunca la devuelve."""

    __tablename__ = "vps_connection"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=VPS_ID)
    name: Mapped[str] = mapped_column(String(100))
    protocol: Mapped[str] = mapped_column(String(32), default="wireguard")
    config: Mapped[str] = mapped_column(Text)
