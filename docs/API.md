# Referencia de la API

Base: `/api/v1`. La documentación interactiva completa (esquemas de entrada y salida) está en Swagger: `http://localhost:${BACKEND_PORT}/docs`. Esta página es el índice, agrupado por área.

**No hay autenticación.** Todos los endpoints están abiertos a quien llegue al backend.

Convenciones:
- Fechas en ISO 8601 UTC.
- Errores: `{"detail": "…"}` o la lista de errores de validación de Pydantic. 404 = no existe; 409 = conflicto (duplicado, ya en ese estado, no aplica); 422 = validación; 413 = fichero demasiado grande; 503 = VPS ilegible (clave de cifrado).
- `allow_direct=true` (query) = permiso del usuario para que las herramientas automáticas que tocan al objetivo sin VPS salgan por la IP del servidor. Sin él, esas herramientas no se lanzan.

## Salud

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/health` | Estado de PostgreSQL y Redis |

## Clientes

| Método | Ruta | Descripción |
|---|---|---|
| GET · POST | `/clients` | Listar · crear |
| GET · PUT · DELETE | `/clients/{id}` | Leer · editar · borrar (409 si tiene activos) |

## Activos

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/assets` | Lista paginada. Filtros: `client_id`, `unassigned`, `type`, `status`, `liveness` (`online`, `offline`, `unknown`, `unchecked`), `q` (valor, plataforma, registrador, notas o `#ID`). Orden: `sort` (`number`, `type`, `value`, `status`, `liveness`, `platform`, `client`, `detected_at`, `whois_created_at`, `created_at`) y `order`. `limit` ≤ 2.000 |
| POST | `/assets` | Alta (solo `domain` y `url` habilitados). Lanza los disparadores «al registrar». `?allow_direct` |
| GET | `/assets/{id}` | Detalle (incluye `schedules` y `status_suggestion`) |
| PATCH | `/assets/{id}` | Cliente, naturaleza, notas y fecha de detección (solo los campos enviados) |
| POST | `/assets/{id}/status` | Cambio de estado con nota. Lanza los disparadores de ese estado. `?allow_direct` |
| GET | `/assets/{id}/history` | Historial de estado, cliente y naturaleza |
| GET | `/assets/{id}/subdomains` | Subdominios guardados |
| GET | `/assets/{id}/domain` | Solo URLs: host, dominio registrado y si ya son activos |
| GET | `/assets/{id}/takedown-routes` | Vías de takedown (se calculan al pedirlas) |

### Acciones en masa

Máximo 2.000 activos por petición. Respuesta `BulkResult`: `applied`, `skipped`, `failed`, `missing` y `cancelled_runs`.

| Método | Ruta | Descripción |
|---|---|---|
| POST | `/assets/bulk/status` | Cambio de estado. `?allow_direct` |
| POST | `/assets/bulk/patch` | Cliente, naturaleza o nota añadida |
| POST | `/assets/bulk/periodic` | Apagar (`enabled: false`) o reanudar periódicas |
| POST | `/assets/bulk/evidence` | El mismo fichero como evidencia de cada activo (multipart, `asset_ids` repetido) |
| POST | `/assets/bulk/delete` | Borrado en cascada, con los IOCs que se queden sin avistamientos. Irreversible |

### Herramientas y periódicas de un activo

| Método | Ruta | Descripción |
|---|---|---|
| POST | `/assets/{id}/tools/{tool}/runs` | Ejecución manual (202). Cuerpo opcional `{params}` (`dirbuster`: `targets` o `capture_url`) |
| GET | `/assets/{id}/tool-runs` | Ejecuciones (filtro `tool_key`, paginado) |
| GET | `/assets/{id}/property-changes` | Registro de cambios hechos por herramientas |
| PUT | `/assets/{id}/schedules/{tool}` | `{mode: inherit \| interval \| off, interval_hours?}`. `?allow_direct` |
| POST | `/assets/{id}/schedules/stop` | Apaga periódicas (todas o `tool_key`) con `reason` y cancela las pendientes |
| POST | `/assets/{id}/schedules/resume` | Reanuda periódicas apagadas |

### Webs y capturas

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/assets/{id}/web-hosts` | Última captura por host, número de capturas y último cambio |
| GET | `/assets/{id}/web-captures` | Historial de capturas (filtro `host`, paginado) |
| GET | `/assets/{id}/discovered-routes` | Rutas de `dirbuster` (última por host y ruta) |
| GET | `/assets/{id}/web-assets` | Webs del activo que ya son activos URL |
| GET | `/web-captures/{id}/screenshot` | PNG de una captura |

### Evidencias

| Método | Ruta | Descripción |
|---|---|---|
| GET · POST | `/assets/{id}/evidence` | Listar · subir (multipart: `file`, `title`, `note`). Máximo en Configuración → General |
| GET | `/evidence/{id}/file` | Descarga, siempre como adjunto `application/octet-stream` |

### IOCs del activo

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/assets/{id}/ioc-suggestions` | IOCs propuestos por las herramientas, aún sin marcar |
| POST | `/assets/{id}/ioc-suggestions/accept` | Acepta las indicadas en `items` (o todas si no se envía) |

## IOCs

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/iocs` | Lista. Filtros: `type`, `tlp`, `shareable`, `client_id`, `asset_id`, `q` |
| POST | `/iocs` | Marca un valor en un activo (crea el IOC o reutiliza el existente) |
| GET · PATCH · DELETE | `/iocs/{id}` | Leer · editar (TLP, confianza, etiquetas, notas, compartible) · borrar |
| DELETE | `/iocs/{id}/sightings/{asset_id}` | Desmarcar en un activo (si se queda sin avistamientos, se borra) |
| GET | `/iocs/export` | `format=csv\|stix\|misp`, `max_tlp` (TLP:RED nunca) y los mismos filtros de la lista |
| GET | `/iocs/export/summary` | Cuántos saldrían y por qué se quedan fuera los demás |

## Proveedores

| Método | Ruta | Descripción |
|---|---|---|
| GET · POST | `/providers` | Catálogo · alta |
| GET · PUT · DELETE | `/providers/{id}` | Leer · editar · borrar |

## Configuración

| Método | Ruta | Descripción |
|---|---|---|
| GET · PUT | `/settings` | Configuración general (`schedule_inactivity_days`, `recent_registration_days`, `evidence_max_mb`, `ioc_default_tlp`) |
| GET | `/tools` | Catálogo de herramientas con su configuración, parámetros y criterios |
| PUT | `/tools/{tool}/config` | Activa, disparadores y modo, parámetros, `use_vps`, `allow_direct` |
| GET · PUT | `/tools/{tool}/wordlist` | Diccionario (`dirbuster`). PUT con un `.txt` multipart que reemplaza el anterior |
| GET · POST | `/legit-domains` | Dominios legítimos: lista · alta |
| DELETE | `/legit-domains/{dominio}` | Baja |

## VPS de salida

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/vps` | Resumen (nunca la config). 503 si no se puede descifrar |
| PUT | `/vps` | `{name, config}` con el fichero de wg-quick. Requiere `SECRETS_ENCRYPTION_KEY` |
| DELETE | `/vps` | Borra la config y retira el túnel |
| POST | `/vps/check` | ¿Disponible? Levanta el túnel si hace falta |
| POST | `/vps/test` | Además, la IP pública de salida |

## API interna del lanzador

No la expone el backend. Solo es accesible desde la red `capture-control` (worker y backend). Ver la cabecera de [capture/launcher/app.py](../capture/launcher/app.py).

| Método | Ruta | Uso |
|---|---|---|
| POST | `/capture` | Captura completa de un host o URL (`web`, captura bajo demanda de `dirbuster`) |
| POST | `/check` | Comprobación ligera sin captura (`liveness`) |
| POST | `/dirb` | Descubrimiento de rutas |
| POST | `/download` | Descarga del fichero que sirve una URL |
| POST | `/whoami` | IP pública de salida |
| POST | `/vps/ensure` · `/vps/down` | Levantar o retirar el túnel |
| GET | `/vps/status` · `/health` | Estado del túnel y del lanzador |
