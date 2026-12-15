# Referencia de la API

Base: `/api/v1`. La documentación interactiva completa (esquemas de entrada y salida) está en Swagger: `http://localhost:${BACKEND_PORT}/docs`. Esta página es el índice, agrupado por área.

**Autenticación:** sesión con cookie HttpOnly (`tdhq_session`, `SameSite=Strict`, ruta `/api/v1`) que se obtiene con `POST /auth/login`. Sin sesión, todo responde 401 salvo `/health` y `/auth/login`. Con contraseña temporal (`must_change_password`), todo responde 403 salvo `/auth/*` hasta cambiarla. Leer solo requiere sesión; lo que modifica algo pide además un permiso del rol (403 si no lo tiene). **Visibilidad por cliente:** un lector o analista restringido solo ve sus clientes (y los activos sin cliente si se le marca). Lo que queda fuera responde **404**; los listados, las acciones en masa (`missing`) y los IOCs (con solo los avistamientos visibles) se filtran. Permisos por rol en [backend/app/core/permissions.py](../backend/app/core/permissions.py) y en la tabla de abajo.

Convenciones:
- Fechas en ISO 8601 UTC.
- Errores: `{"detail": "…"}` o la lista de errores de validación de Pydantic. 404 = no existe; 409 = conflicto (duplicado, ya en ese estado, no aplica); 422 = validación; 413 = fichero demasiado grande; 503 = VPS ilegible (clave de cifrado).
- `allow_direct=true` (query) = permiso del usuario para que las herramientas automáticas que tocan al objetivo sin VPS salgan por la IP del servidor. Sin él, esas herramientas no se lanzan.

## Permisos

| Permiso | Lector | Analista | Admin / Master | Endpoints |
|---|:-:|:-:|:-:|---|
| (leer) | ✅ | ✅ | ✅ | Todos los `GET`, exportar IOCs, `POST /vps/check` |
| `asset.write` | — | ✅ | ✅ | Alta, `PATCH` y estado de activos, evidencias, casos y solicitudes de takedown, acciones en masa de estado, cliente, naturaleza, nota y evidencia |
| `tool.run` | — | ✅ | ✅ | Ejecuciones manuales, periódicas del activo, periódicas en masa |
| `ioc.write` | — | ✅ | ✅ | Marcar, editar y desmarcar IOCs; aceptar propuestos |
| `ioc.delete` | — | Si se le da | ✅ | `DELETE /iocs/{id}` y desmarcar el último avistamiento |
| `provider.write` | — | ✅ | ✅ | Alta y edición de proveedores |
| `provider.delete` | — | — | ✅ | Borrar proveedores |
| `asset.delete` | — | — | ✅ | `POST /assets/bulk/delete` |
| `client.manage` | — | — | ✅ | Alta, edición y borrado de clientes |
| `settings.manage` | — | — | ✅ | `PUT /settings`, configuración y diccionario de herramientas, VPS (`PUT`, `DELETE`, `test`), dominios legítimos |
| `user.manage`, `audit.read` | — | — | ✅ | `/users`, `/audit` |

## Sesión

| Método | Ruta | Descripción |
|---|---|---|
| POST | `/auth/login` | `{username, password}`. Pone la cookie y devuelve el usuario con sus permisos. 401 si falla (o si está bloqueado tras 5 fallos, 15 min) |
| POST | `/auth/logout` | Cierra la sesión |
| GET | `/auth/me` | Usuario de la sesión (`Me`: datos, rol y `permissions`) |
| POST | `/auth/password` | `{current_password, new_password}` (≥ 12). Cierra las demás sesiones del usuario |

## Usuarios y auditoría

| Método | Ruta | Descripción |
|---|---|---|
| GET · POST | `/users` | Listar · alta con contraseña temporal (`role`, `extra_permissions`) |
| PATCH | `/users/{id}` | Nombre, rol, permisos adicionales, `is_active`, visibilidad (`all_clients`, `see_unassigned`, `client_ids`). Solo un master gestiona masters; nadie cambia su rol ni se desactiva; siempre queda un master activo |
| POST | `/users/{id}/password` | Contraseña temporal; desbloquea y cierra sus sesiones |
| GET | `/audit` | Registro de auditoría paginado. `category` (`activity`, `admin`, `users`) y filtros `user_id`, `action`, `ip` (prefijo), `q` (usuario o ruta), `since`, `until`, `failed` |
| GET | `/audit/actions` | Acciones que aparecen en un registro (`category`), para filtrar |
| GET | `/audit/access` | Registro de acceso (cada petición a la API) paginado, cada entrada también como línea de Apache (`line`). Filtros: `user_id`, `anonymous`, `ip`, `method`, `status` (`404` o `4xx`), `q` (ruta o user-agent), `since`, `until` |
| GET | `/audit/access/export` | Lo mismo filtrado como texto en formato *combined* de Apache (+ duración en ms), adjunto `access-<fecha>.log`; hasta 100.000 líneas |
| GET | `/audit/download` | Un registro entero o un rango (`log`: `activity`, `admin`, `users`, `access` o `all`; `since` incluido, `until` excluido), sin los demás filtros ni límite y en orden cronológico: acceso en formato de Apache (`.log`), los demás en JSON Lines (`.jsonl`), `all` en un ZIP con los cuatro |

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
| GET | `/assets/{id}/domain` | URLs y dominios: host (en un dominio, él mismo), intermedios ya registrados, dominio registrado y si ya son activos |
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

### Caso de takedown del activo

Un caso por activo (se cierra y se reabre, no se crea otro). El envío es manual: la API solo registra.

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/assets/{id}/case` | El caso con sus solicitudes y eventos, o `null`. `status_suggestion`: «Solicitado» si ya se envió alguna solicitud desde el último cambio de estado del activo |
| POST | `/assets/{id}/case` | Abre el caso (`{notes}`). 409 si ya tiene uno |
| PATCH | `/assets/{id}/case` | Cerrar o reabrir (`status`), `notes`, `close_reason` |
| POST | `/assets/{id}/case/requests` | Nueva solicitud a una vía, como `draft` o `sent`. Abre el caso si no hay; 409 si está cerrado; 422 si el proveedor o alguna evidencia no son válidos |
| POST | `/assets/{id}/case/parse-email` | Lee un correo ya enviado (`.eml`, multipart `file`, máx. 25 MB) para rellenar una solicitud: `from_address`, `to`, `cc`, `subject`, `date` (UTC), `message_id`, `body` (texto; el HTML se pasa a texto) y `attachments` (nombre, tipo, tamaño y SHA-256). No guarda nada; 422 si no es un correo |
| PATCH | `/assets/{id}/case/requests/{request_id}` | Canal, asunto, cuerpo, evidencias, referencia, estado (con `note` para el evento) y `sent_at` |
| POST | `/assets/{id}/case/requests/{request_id}/events` | Respuesta del proveedor (`reply`) o nota (`note`), con fecha opcional |
| DELETE | `/assets/{id}/case/requests/{request_id}` | Solo borradores (409 si no) |

## Casos

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/cases` | Casos visibles: `status` (`open`, `closed`), `request_status`, `client_id`, `provider_id`, `q` (activo, proveedor o referencia), `limit`, `offset`. Abiertos primero y, dentro, por actividad reciente |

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
| GET | `/vps` | Resumen (nunca claves privadas ni contraseñas; en SSH, la clave pública del cliente y las huellas de las del servidor). 503 si no se puede descifrar |
| PUT | `/vps` | `{name, protocol, …}`. `wireguard`: `config` (fichero de wg-quick). `ssh`: `host`, `port` (22), `username`, `private_key` (sin frase de paso) y `host_key` (claves públicas del servidor). `socks5`: `host`, `port` (1080) y, opcionales, `username` y `password`. Reemplaza la anterior. Requiere `SECRETS_ENCRYPTION_KEY` |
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
| POST | `/vps/ensure` · `/vps/down` | Levantar (gluetun o la pasarela, según las variables) o retirar la salida por el VPS |
| GET | `/vps/status` · `/health` | Estado del túnel y del lanzador |
