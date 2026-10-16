"""Contenido descargable, solo para URLs.

Si la URL sirve un fichero (APK, EXE, ZIP, PDF, documentos con macros…), el contenedor aislado lo
descarga (lanzador `POST /download`, runner en modo `--download`) con un tope de tamaño y devuelve
su nombre, su tipo real (por la firma de sus bytes, no por lo que declara el servidor), su tamaño y
sus hashes. El worker nunca se conecta al sitio ni abre el fichero: lo recibe en base64 y el runner
lo guarda como evidencia del activo (`ToolResult.files`). El SHA-256 se propone como IOC
(ioc_suggestion_service); nada se marca solo.

Los enlaces de Google Drive y Dropbox se convierten en su enlace de descarga directa. Las páginas
web no se guardan: de eso se encarga «Webs y capturas».
"""

from typing import Any

import httpx

from app.core.config import settings as app_settings
from app.models.asset import AssetType
from app.tools.base import AssetSnapshot, DefaultConfig, Tool, ToolError, ToolResult, ToolSetting

LAUNCHER_TIMEOUT = httpx.Timeout(240.0, connect=10.0)
MB = 2**20


def _format_size(size: int | None) -> str | None:
    if size is None:
        return None
    if size < 1024:
        return f"{size} B"
    if size < MB:
        return f"{size / 1024:.1f} KB"
    return f"{size / MB:.1f} MB"


class DownloadTool(Tool):
    key = "download"
    name = "Contenido descargable"
    description = (
        "Comprueba si la URL sirve un fichero (APK, ejecutable, ZIP, PDF, documento con macros…). "
        "Si es así, lo descarga en un contenedor aislado, con un tope de tamaño y sin abrirlo ni "
        "ejecutarlo, lo guarda como evidencia y propone su SHA-256 como IOC. Convierte los "
        "enlaces de Google Drive y Dropbox en descarga directa."
    )
    asset_types = frozenset({AssetType.URL})
    writes = ()
    supports_vps = True
    default_config = DefaultConfig(enabled=True, trigger_on_create=True)
    settings_schema = (
        ToolSetting(
            key="max_mb",
            label="Tamaño máximo del fichero (MB)",
            default=25,
            minimum=1,
            maximum=100,
            help="Los ficheros más grandes no se descargan: se informa de su tamaño y tipo.",
        ),
    )

    def run(
        self, asset: AssetSnapshot, settings: dict[str, Any], params: dict[str, Any]
    ) -> ToolResult:
        egress = params.get("egress") or {}
        body = {
            "target": asset.value,
            "max_bytes": settings["max_mb"] * MB,
            "proxy": egress.get("proxy"),
        }
        try:
            with httpx.Client(timeout=LAUNCHER_TIMEOUT) as client:
                res = client.post(f"{app_settings.capture_launcher_url}/download", json=body)
            data = res.json()
        except (httpx.HTTPError, ValueError) as e:
            raise ToolError(f"El lanzador de capturas no responde: {e}") from e
        if res.status_code != 200:
            raise ToolError(data.get("error") or f"El lanzador respondió HTTP {res.status_code}")
        return self.result_from(data, settings["max_mb"])

    @staticmethod
    def result_from(data: dict[str, Any], max_mb: int) -> ToolResult:
        """Resumen de la ejecución y fichero a guardar como evidencia, a partir de la respuesta del
        contenedor (separado de `run` para probarlo sin red)."""
        output: dict[str, Any] = {"checked_url": data.get("target")}
        if data.get("platform"):
            output["platform"] = data["platform"]
        if data.get("final_url") and data.get("final_url") != data.get("target"):
            output["final_url"] = data["final_url"]
        if data.get("status") is not None:
            output["http_status"] = data["status"]
        if data.get("error"):
            # Sin respuesta (o un 4xx/5xx): no es un fallo de la herramienta, es el resultado.
            output.update(is_file=False, note=f"No se pudo descargar: {data['error']}")
            return ToolResult(output=output)
        if not data.get("is_file"):
            output.update(is_file=False, note=data.get("reason") or "No sirve un fichero")
            if data.get("declared_type"):
                output["declared_type"] = data["declared_type"]
            return ToolResult(output=output)

        output.update(
            is_file=True,
            filename=data.get("filename"),
            mime=data.get("mime"),
            kind=data.get("kind"),
            declared_type=data.get("declared_type"),
            size=data.get("size"),
            size_label=_format_size(data.get("size")),
        )
        if data.get("macros"):
            output["macros"] = True
        if data.get("executable"):
            output["executable"] = True
        entries = data.get("zip_entries")
        if entries:
            output["zip_entries"] = entries.get("count")
            output["zip_sample"] = (entries.get("sample") or [])[:20]
        if data.get("too_large"):
            output["note"] = (
                f"Supera el máximo de {max_mb} MB: no se ha descargado entero, así que no hay "
                "hash ni evidencia"
            )
            return ToolResult(output=output)

        output.update(sha256=data.get("sha256"), sha1=data.get("sha1"), md5=data.get("md5"))
        what = data.get("kind") or data.get("mime") or "Fichero"
        name = data.get("filename") or "sin nombre"
        notes = [f"Descargado de {data.get('final_url') or data.get('target')}"]
        if data.get("macros"):
            notes.append("Contiene macros.")
        file = {
            "content_b64": data.get("content_b64") or "",
            "sha256": data.get("sha256"),
            "size": data.get("size"),
            "filename": data.get("filename") or "descarga",
            "content_type": data.get("mime") or "application/octet-stream",
            "title": f"Contenido descargable: {what} ({name})"[:200],
            "note": " ".join(notes),
        }
        return ToolResult(output=output, files=[file])
