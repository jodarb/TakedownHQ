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
| (leer) | ✅ | ✅ | ✅ | Todos los `GET`, exportar IOCs y activos, `POST /vps/check` |
| `asset.write` | — | ✅ | ✅ | Alta, `PATCH` y estado de activos, evidencias, casos y solicitudes de takedown, acciones en masa de estado, cliente, naturaleza, nota y evidencia |
| `tool.run` | — | ✅ | ✅ | Ejecuciones manuales, periódicas del activo, periódicas en masa |
| `ioc.write` | — | ✅ | ✅ | Marcar, editar y desmarcar IOCs; aceptar propuestos |
| `ioc.delete` | — | Si se le da | ✅ | `DELETE /iocs/{id}` y desmarcar el último avistamiento |
| `provider.write` | — | ✅ | ✅ | Alta y edición de proveedores |
| `provider.delete` | — | — | ✅ | Borrar proveedores |
| `asset.delete` | — | — | ✅ | `POST /assets/bulk/delete` |
| `client.manage` | — | — | ✅ | Alta, edición y borrado de clientes |
| `settings.manage` | — | — | ✅ | `PUT /settings`, configuración y diccionario de herramientas, reglas del ciclo de vida, VPS (`PUT`, `DELETE`, `test`), dominios legítimos, `/credits` (también leer) |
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
| GET · POST | `/clients` | Listar · crear. Cada cliente lleva `credits` (créditos y consumo) si la opción general está activada y tiene créditos; si no, `null`. Al crear, recibe la configuración general de créditos si así se indica |
| GET · PUT · DELETE | `/clients/{id}` | Leer · editar · borrar (409 si tiene activos). Lleva `official_domains` |
| PUT | `/clients/{id}/official-domains` | Reemplaza los dominios oficiales (`{domains}`; admite defanged y `www.`; se guarda el dominio registrado; hasta 20; 422 si alguno no vale). `client.manage` |
| GET | `/clients/{id}/variants` | Dominios parecidos vigilados: `total`, `counts` (total, registradas, que resuelven, con MX), `items` (con `asset_id` si ya es un activo de tipo dominio del cliente) y `scan` (la última comprobación). Filtros: `registered`, `q`; `limit` ≤ 5.000 |
| POST | `/clients/{id}/variants/scan` | Lanza la comprobación de los dominios parecidos en el worker (202). 409 sin dominios oficiales o si ya hay una en marcha. `tool.run` |

## Activos

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/assets` | Lista paginada. Filtros: `client_id`, `unassigned`, `type`, `status` (uno o varios separados por comas: `detected,confirmed`; 422 si alguno no existe), `liveness` (`online`, `offline`, `unknown`, `unchecked`), `q` (valor, plataforma, registrador, notas, ticket o `#ID`). Orden: `sort` (`number`, `type`, `value`, `status`, `liveness`, `platform`, `client`, `ticket`, `detected_at`, `requested_at`, `taken_down_at`, `whois_created_at`, `created_at`) y `order`. `limit` ≤ 2.000 |
| POST | `/assets` | Alta (solo `domain` y `url` habilitados). Lanza los disparadores «al registrar». `?allow_direct` |
| GET | `/assets/export` | CSV (adjunto) de los activos filtrados, con los mismos filtros y orden que `GET /assets`. `columns`: claves de las columnas de la lista separadas por comas, en orden (sin él, todas). Auditado |
| GET | `/assets/{id}` | Detalle (incluye `schedules` y la sugerencia de las reglas del ciclo de vida: `status_suggestion`, `_reason`, `_rule`, `_at`) |
| PATCH | `/assets/{id}` | Cliente, naturaleza, notas, ticket y fechas de detección, solicitud (`requested_at`) y retirada (`taken_down_at`) (solo los campos enviados) |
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
| POST | `/assets/{id}/tools/{tool}/runs` | Ejecución manual (202). Cuerpo opcional `{params}` (`dirbuster`: `targets` o `capture_url`; `web`, `liveness` y `dirbuster`: `ua_rotation` = todos los user agents o solo el principal, por defecto el de la configuración) |
| GET | `/assets/{id}/tool-runs` | Ejecuciones (filtro `tool_key`, paginado) |
| GET | `/assets/{id}/property-changes` | Registro de cambios hechos por herramientas |
| PUT | `/assets/{id}/schedules/{tool}` | `{mode: inherit \| interval \| off, interval_hours?}`. `?allow_direct`. 409 si fija un intervalo saliendo directo con `allow_direct_egress` desactivado |
| POST | `/assets/{id}/schedules/stop` | Apaga periódicas (todas o `tool_key`) con `reason` y cancela las pendientes |
| POST | `/assets/{id}/schedules/resume` | Reanuda periódicas apagadas |

### Webs y capturas

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/assets/{id}/web-hosts` | Última captura por host, número de capturas y último cambio |
| GET | `/assets/{id}/web-captures` | Historial de capturas (filtro `host`, paginado) |
| GET | `/assets/{id}/discovered-routes` | Rutas de `dirbuster` (última por host y ruta) |
| GET | `/assets/{id}/web-assets` | Webs del activo que ya son activos URL |
| GET | `/web-captures/{id}/screenshot` | PNG de una captura; con `?variant=N`, la de la visita con otro user agent `ua_variants[N]` |

### Evidencias

| Método | Ruta | Descripción |
|---|---|---|
| GET · POST | `/assets/{id}/evidence` | Listar (con `case_id`: el caso de cada una, o nulo si es del activo) · subir (multipart: `file`, `title`, `note` y `case_id` opcional, un caso del activo; si no, 404). Máximo en Configuración → General |
| GET | `/evidence/{id}/file` | Descarga, siempre como adjunto `application/octet-stream` |

### IOCs del activo

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/assets/{id}/ioc-suggestions` | IOCs propuestos por las herramientas, aún sin marcar |
| POST | `/assets/{id}/ioc-suggestions/accept` | Acepta las indicadas en `items` (o todas si no se envía) |

### Casos de takedown del activo

Cada caso es una petición de retirada a una vía; un activo tiene varios, abiertos a la vez si se pide a varias vías en paralelo, numerados dentro del activo (`number`). El caso se busca dentro del activo de la ruta (de otro activo, 404). El envío es manual: la API solo registra. Lo que cambia un caso devuelve el caso entero.

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/assets/{id}/cases` | Los casos con su cronología (abiertos primero y, dentro, el más reciente). `status_suggestion` de cada uno: «Solicitado» si se envió después del último cambio de estado del activo |
| POST | `/assets/{id}/cases` | Abre un caso: vía (`provider_id`, `route_kind`, `provider_name`, `route_reason`), canal (`channel_kind`, `channel_value`), `subject`, `body`, `reference`, `notes`, `status` (`pending` o `sent`), `sent_at`, `evidence_ids` y `email_evidence_id` (evidencias del activo sin caso que pasan al caso). 422 si el proveedor o alguna evidencia no son válidos (de otro activo o ya de otro caso) |
| POST | `/assets/{id}/cases/parse-email` | Lee un correo ya enviado (`.eml`, multipart `file`, máx. 25 MB) para rellenar un caso: `from_address`, `to`, `cc`, `subject`, `date` (UTC), `message_id`, `body` (texto; el HTML se pasa a texto) y `attachments` (nombre, tipo, tamaño y SHA-256). No guarda nada; 422 si no es un correo |
| PATCH | `/assets/{id}/cases/{case_id}` | Canal, asunto, texto, referencia, `status` (`pending`, `sent`, `succeeded`, `failed`; con `note` para el evento; pasar a enviado o resuelto fija `sent_at` si no lo tenía, resolverlo fija `closed_at` y volver a pendiente borra `sent_at`), `sent_at`, `email_evidence_id`, `notes`. `note` sin cambio de estado añade una nota |
| POST | `/assets/{id}/cases/{case_id}/evidence/attach` | Anexa al caso evidencias del activo que aún no son de ningún caso (`{evidence_ids}`) |
| POST | `/assets/{id}/cases/{case_id}/events` | Respuesta del proveedor (`reply`) o nota (`note`), con fecha opcional |
| DELETE | `/assets/{id}/cases/{case_id}` | Solo los pendientes de enviar (409 si no); sus evidencias vuelven al activo |

## Casos

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/cases` | Casos visibles: `status` (uno de los cuatro), `open` (`true`: pendientes de enviar y enviados; `false`: resueltos), `client_id`, `provider_id`, `q` (activo, proveedor o referencia), `limit`, `offset`. Abiertos primero y, dentro, por actividad reciente. Cada fila: número, estado, activo, vía, canal, referencia y fechas |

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
| GET · PUT | `/settings` | Configuración general (`schedule_inactivity_days`, `recent_registration_days`, `evidence_max_mb`, `ioc_default_tlp`, `access_log_days`, `allow_direct_egress`, `asset_list_columns`: columnas de la lista de activos en orden; `extra_user_agents`: user agents añadidos a la rotación de las capturas; sin enviarlos no cambian. La lectura lleva además `default_user_agents` y `client_credits_enabled`, que se cambia en `/credits`) |
| GET · PUT | `/credits` | Clientes con créditos (solo `settings.manage`, también leer): opción general (`enabled`), configuración general (`defaults`: `mode`, `amount`, `period`, `carry_over`, `apply_to_new`; sin enviarla no cambia, `null` la borra) y cada cliente con sus créditos y consumo |
| POST | `/credits/apply` | Aplica la configuración general guardada a todos los clientes (sustituye lo que tengan) o, con `only_missing`, solo a los que no tienen (409 si no hay configuración general) |
| PUT · DELETE | `/credits/clients/{client_id}` | Créditos de un cliente (`mode`, `amount`, `period`, `carry_over`, `starts_at` opcional) · quitárselos |
| GET | `/tools` | Catálogo de herramientas con su configuración, parámetros y criterios |
| PUT | `/tools/{tool}/config` | Activa, disparadores y modo, parámetros, `use_vps`, `allow_direct` |
| PUT | `/tools/{tool}/api-keys` | Claves de API (`{keys: {nombre: valor \| null}}`): guarda cifradas o quita (`null`). Nunca devuelve los valores; `ToolRead.api_keys` dice de dónde sale cada una (`web`, `env` o nada). `settings.manage` |
| GET · PUT | `/tools/{tool}/wordlist` | Diccionario (`dirbuster`). PUT con un `.txt` multipart que reemplaza el anterior |
| GET · POST | `/legit-domains` | Dominios legítimos: lista · alta |
| DELETE | `/legit-domains/{dominio}` | Baja |
| GET | `/lifecycle/signals` | Señales que pueden usar las reglas (las de «¿Sigue en línea?») con sus valores |
| GET · POST | `/lifecycle/rules` | Reglas del ciclo de vida, por orden · alta (al final). Al guardar, recalcula las sugerencias en el worker |
| PUT | `/lifecycle/rules/order` | Nuevo orden (`{ids}`, todas las reglas una vez) |
| PUT · DELETE | `/lifecycle/rules/{id}` | Editar · borrar (borra también sus sugerencias) |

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
