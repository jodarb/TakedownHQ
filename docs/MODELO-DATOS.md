# Modelo de datos

PostgreSQL 16, con modelos SQLAlchemy 2 en [backend/app/models/](../backend/app/models) y migraciones Alembic en [backend/alembic/versions/](../backend/alembic/versions) (`0001` a `0029`). Todas las fechas son `timestamptz` en UTC.

## Diagrama

```mermaid
erDiagram
    clients ||--o{ assets : "client_id (opcional)"
    clients ||--o{ watched_variants : "dominios parecidos"
    clients ||--o{ variant_scans : comprobaciones
    assets ||--o{ asset_status_changes : historial
    assets ||--o{ asset_property_changes : "cambios de herramientas"
    assets ||--o{ tool_runs : ejecuciones
    assets ||--o{ asset_tool_schedules : periodicas
    assets ||--o{ web_captures : capturas
    assets ||--o{ evidence : evidencias
    assets ||--o{ ioc_sightings : avistamientos
    assets ||--o{ takedown_cases : casos
    takedown_cases ||--o{ takedown_case_events : cronologia
    takedown_cases ||--o{ evidence : evidencias
    iocs ||--o{ ioc_sightings : avistamientos
    tool_runs ||--o{ asset_property_changes : origen
    tool_runs ||--o{ web_captures : origen
    tool_runs ||--o{ evidence : origen
    tool_runs ||--o{ ioc_sightings : origen
```

`users` se relaciona con `user_sessions` (en cascada) y, sin cascada (`SET NULL`), con `audit_log`, `access_log` y con el autor (`actor_id`) de `asset_status_changes`, `evidence` y `tool_runs`; no se dibuja para no cargar el diagrama.

`tool_configs`, `tool_wordlists`, `legit_domains`, `providers`, `app_settings` y `vps_connection` no tienen claves foráneas: se relacionan con las herramientas por `tool_key` (la clave del catálogo `TOOLS`, que vive en el código).

Al borrar un activo se borra en cascada todo lo que cuelga de él. Los IOCs que se quedan sin avistamientos los borra `bulk_service.delete_assets`.

## Tablas

### Núcleo

| Tabla | Clave | Contenido | Restricciones |
|---|---|---|---|
| `clients` | `id` (UUID) | `name`, `notes`, `official_domains` (JSONB, dominios oficiales de la marca) | `name` único. No se borra si tiene activos |
| `watched_variants` | `id` | Dominio parecido a uno oficial: `client_id` (FK `CASCADE`), `base_domain`, `variant` (ASCII/punycode), `fuzzer` (técnica), `unicode` (IDN), `registered`, `resolves`, `has_mx`, `ips`, `ns`, `mx`, `whois_created_at`, `registrar`, `first_seen_at`, `registered_at`, `last_checked_at`, `changed_at`, `change_summary` | Único `(client_id, variant)`. Se guardan también las no registradas |
| `variant_scans` | `id` | Cada comprobación de los dominios parecidos de un cliente: `status` (`pending`, `running`, `success`, `failed`), `summary` (recuentos), `error`, fechas y autor | Una en marcha por cliente (en el servicio) |
| `client_credits` | `client_id` (FK `clients`, `CASCADE`) | `mode` (`fixed` \| `periodic`), `amount`, `period` (`month` \| `quarter` \| `year`, solo periódica), `carry_over`, `starts_at` | Sin fila, el cliente no tiene créditos. El consumo no se guarda: se cuentan los activos del cliente desde `starts_at` sin `credit_exempt` |
| `assets` | `id` (UUID) | Tipo, valor normalizado, plataforma, notas, cliente, naturaleza, estado y `status_changed_at`, sugerencia de las reglas del ciclo de vida (`status_suggestion`, `status_suggestion_reason`, `status_suggestion_rule_id`, `status_suggestion_rule`, `status_suggestion_at`), fechas (`detected_at`, `requested_at`, `taken_down_at`, `whois_created_at`, `created_at`), `ticket` (texto libre), `credit_exempt` («No consume crédito») y las propiedades que rellenan las herramientas (ver abajo) | Único `(type, value, client_id)` con `NULLS NOT DISTINCT`; `number` identidad `GENERATED ALWAYS`, único e inmutable (trigger `assets_number_immutable`) |
| `asset_status_changes` | `id` | Historial: `field` (`status`, `client`, `nature`, `credit`: `counts` / `exempt`), `from_status`/`to_status` o `from_value`/`to_value`, `note` (≤ 500), autor (`actor_id`, `actor_name`; nulos si fue una herramienta) | — |

Propiedades de `assets` que escriben las herramientas:

| Columna | Tipo | Herramienta |
|---|---|---|
| `registrar`, `registrar_iana_id`, `registrar_abuse_email`, `registrar_abuse_phone`, `registry_name`, `registry_url`, `whois_created_at` | texto / fecha | `whois` |
| `dns_records` | JSONB `{tipo: [valores]}`; `{}` = NXDOMAIN | `dns` |
| `hosting` | JSONB, lista de IPs con ASN, red, organización, país, abuso y CDN; `[]` = no resuelve | `hosting` |
| `subdomain_count`, `subdomains` | entero, JSONB | `subdomains` |
| `websites` | JSONB, hosts con web | `web` |
| `liveness_state`, `liveness_reason`, `liveness_checked_at` | `online` \| `offline` \| `unknown`, texto, fecha | `liveness` |
| `reputation` | JSONB, servicios en los que aparece (`source`, `name`, `verdict`, `since`, `link`, `label`, `engines`); `[]` = en ninguno | `reputation` |

### Herramientas

| Tabla | Clave | Contenido |
|---|---|---|
| `tool_configs` | `tool_key` | `enabled`, `trigger_on_create`, `create_interval_hours`, `trigger_statuses`, `status_intervals` (estado → horas), `settings` (JSONB), `use_vps`, `allow_direct`, `ua_rotation` (todos los user agents o solo el principal; `true`), `api_keys` (JSONB, nombre → clave de API cifrada con Fernet; `0041`) |
| `tool_runs` | `id` | `tool_key`, `asset_id`, `trigger` (`on_create`, `on_status_change`, `scheduled`, `manual`), `status` (`pending`, `running`, `success`, `failed`), `params`, `output`, `error`, fechas y autor de las manuales (`actor_id`, `actor_name`) |
| `asset_tool_schedules` | `id` | Periódica por `(asset_id, tool_key)` (única): `source` (`trigger` \| `asset`), `trigger`, `interval_hours` (nulo = desactivada), `next_run_at`, `started_at`, `allow_direct`, `stopped_at`, `stopped_reason` (`manual`, `closure`, `inactivity`) |
| `asset_property_changes` | `id` | Log: `field` (`dns_records.MX`, `web.<host>`…), `old_value`, `new_value`, `tool_key`, `tool_run_id` |
| `tool_wordlists` | `tool_key` | Diccionario editable: `filename`, `content`, `line_count` (rutas de `dirbuster`, acortadores de `shortener`) |
| `web_captures` | `id` | Una visita: `host`, `path` (nulo = raíz; no nulo = ruta de `dirbuster`), `reachable`, URLs pedida y final, código, título, `redirect_chain`, huellas (`text_hash`, `visual_hash`), `screenshot_path`, `changed` y `change_summary`, `analysis` (phishing), `tls` y la rotación de user agents: `user_agent` (el principal), `user_agents_checked` (todos los probados) y `ua_variants` (JSONB: las visitas con otro user agent que vieron un contenido distinto, cada una con su captura, análisis y `differences`) |
| `legit_domains` | `domain` | Dominios legítimos comunes y su nota |

### Evidencias e IOCs

| Tabla | Clave | Contenido | Restricciones |
|---|---|---|---|
| `evidence` | `id` | `title`, `note`, `filename` (solo para mostrar), `content_type`, `size`, `sha256`, `storage_path` (`<activo>/<evidencia>`), `case_id` (`SET NULL`: su caso; nulo = del activo), `tool_key` y `tool_run_id` si la guardó una herramienta; autor (`actor_id`, `actor_name`) si la subió un usuario | — |
| `iocs` | `id` | `type` (texto), `value` normalizado, `tlp` (`clear`, `green`, `amber`, `red`), `confidence`, `tags`, `notes`, `shareable`, `first_seen`, `last_seen` | Único `(type, value)` |
| `ioc_sightings` | `id` | Aparición en un activo: `source` (`manual` o clave de herramienta), `tool_run_id`, `context`, primera y última vez | Único `(ioc_id, asset_id)` |

### Casos de takedown

| Tabla | Clave | Contenido | Restricciones |
|---|---|---|---|
| `takedown_cases` | `id` | Una petición de retirada a una vía: `asset_id`, `number` (dentro del activo: 1, 2, 3…), `status` (texto: `pending`, `sent` —abiertos—, `succeeded`, `failed` —resueltos—), `notes`, `opened_at`, `closed_at` (cuándo se resolvió), `provider_id` (`SET NULL`), copia de la vía (`route_kind`, `provider_name`, `route_reason`), canal (`channel_kind`, `channel_value`), `subject`, `body`, `reference`, `sent_at`, `email_evidence_id` (`SET NULL`), `last_activity_at`, autor | Varios por activo; `(asset_id, number)` único. En cascada con el activo. Las columnas de la vía son nulas solo en casos anteriores a la `0033` sin solicitud |
| `takedown_case_events` | `id` | `case_id`, `kind` (`created`, `status`, `reply`, `note`), `from_status`/`to_status`, `note`, `occurred_at`, autor | En cascada con el caso |

### Usuarios y auditoría

| Tabla | Clave | Contenido | Restricciones |
|---|---|---|---|
| `users` | `id` | `username` (minúsculas), `display_name`, `role` (texto: `reader`, `analyst`, `admin`, `master`), `extra_permissions` (JSONB), `password_hash` (argon2id), `is_active`, `must_change_password`, `failed_logins`, `locked_until`, `last_login_at`, `password_changed_at`, `created_by_id`, visibilidad (`all_clients`, `see_unassigned`) | `username` único. No se borran: se desactivan |
| `user_clients` | `(user_id, client_id)` | Clientes que ve un usuario sin `all_clients` | En cascada con el usuario y con el cliente |
| `user_sessions` | `id` | `user_id`, `token_hash` (SHA-256 del token de la cookie), `created_at`, `last_seen_at`, `expires_at`, `ip`, `user_agent` | `token_hash` único |
| `access_log` | `id` | `at`, `ip`, `user_id` (`SET NULL`), `username` (nulo = sin sesión), `method`, `path` (con query), `http_version`, `status_code`, `size`, `duration_ms`, `referer`, `user_agent` | Una fila por petición a la API; se borra lo que tenga más de `app_settings.access_log_days` |
| `audit_log` | `id` | `at`, `user_id`, `username` (en ese momento o el intentado), `action` (endpoint), `category` (`activity`, `admin`, `users`), `method`, `path`, `status_code`, `ip`, `detail` (JSONB: parámetros de ruta y query, y lo que añada el endpoint; nunca el cuerpo) | Solo se añaden filas |

### Configuración y catálogo

| Tabla | Clave | Contenido |
|---|---|---|
| `lifecycle_rules` | `id` | Reglas del ciclo de vida: `name`, `enabled`, `position` (orden de evaluación), `from_statuses` (JSONB), `to_status`, `action` (`suggest`, `apply`), `match` (`all`, `any`), `conditions` y `previous` (JSONB `[{signal, values}]`), `consecutive`, `min_days_in_status` |
| `app_settings` | `id` (una sola fila) | `schedule_inactivity_days` (30), `recent_registration_days` (90), `evidence_max_mb` (50), `ioc_default_tlp` (`amber`), `access_log_days` (30), `allow_direct_egress` (`true`), `asset_list_columns` (JSONB, columnas de la lista de activos en orden; todas por defecto), `extra_user_agents` (JSONB, user agents añadidos a los de por defecto: `{label, user_agent, mobile}`), `client_credits_enabled` (`false`), `credit_defaults` (JSONB, configuración general de créditos: `{mode, amount, period, carry_over, apply_to_new}`; nula hasta guardarla). La fila se crea al primer uso |
| `providers` | `id` | `name` (único), `kinds`, `asset_types`, `match_rules` (`iana_ids`, `asns`, `ns_suffixes`, `mx_suffixes`, `host_suffixes`, `platforms`, `tlds`), `channels`, `notes`, `active` |
| `vps_connection` | `id` (una sola fila) | `name`, `protocol` (`wireguard`, `ssh` o `socks5`), `config` cifrada (`enc:v1:…`): el fichero de wg-quick o, en SSH y SOCKS5, un JSON |

## Enumeraciones

| Enum | Valores |
|---|---|
| `AssetType` | `domain`, `url` (habilitados); `ip`, `social_profile`, `social_post`, `mobile_app`, `email`, `phone`, `marketplace_listing`, `other` (ocultos) |
| `AssetStatus` | `detected` → `confirmed` → `requested` → `taken_down`; ramas `rejected`, `reactivated`, `discarded`. Transiciones libres |
| `AssetNature` | `malicious_registration`, `compromised`, `platform_abuse` (o sin fijar) |
| `CreditMode` · `CreditPeriod` | `fixed`, `periodic` · `month`, `quarter`, `year` (texto: se añaden sin migración) |
| `UserRole` | `reader`, `analyst`, `admin`, `master` (texto: se añaden sin migración) |
| `CaseStatus` | `pending` (pendiente de enviar) → `sent` (enviado) → `succeeded` (resuelto con éxito) o `failed` (resuelto sin éxito). Transiciones libres (texto: se añaden sin migración) |
| `IocType` | `domain`, `url`, `ip`, `email`, `hash_sha256`, `telegram_bot`, `telegram_chat`, `webhook`, `wallet`, `phone`, `other` (texto: se añaden sin migración) |

## Migraciones

- Se aplican solas al arrancar el backend (`alembic upgrade head`).
- `docker compose exec backend alembic check` comprueba que los modelos y las migraciones están sincronizados (también en el CI).
- Un tipo de activo nuevo necesita `ALTER TYPE asset_type ADD VALUE` en una migración.
- `0008` precarga 30 proveedores en una base de datos nueva y `0042` añade 154 más (`alembic/seed/providers_0042.json`; completa los que ya existan sin pisarlos); `0017` siembra el diccionario de `dirbuster`; `0020`, 37 dominios legítimos; `0034`, como reglas del ciclo de vida, las dos que antes estaban en el código («Vuelve tras retirada» y «Posible caída»); `0040`, la lista de acortadores de `shortener`.
