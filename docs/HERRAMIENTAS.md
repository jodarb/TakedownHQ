# Catálogo de herramientas

Las herramientas son subclases de `Tool` en [backend/app/tools/](../backend/app/tools), registradas en `TOOLS` ([tools/\_\_init\_\_.py](../backend/app/tools/__init__.py)). Se ejecutan siempre en el worker de Celery. La configuración de cada una se edita en **Configuración → Herramientas** y se guarda en `tool_configs`.

Los valores de esta página son los **por defecto** del código (`default_config` y `settings_schema`). Pueden haber cambiado en la configuración de tu instalación.

## Resumen

| Clave | Nombre | Tipos | ¿Toca al objetivo? | Por defecto se lanza… | Escribe en el activo |
|---|---|---|---|---|---|
| `whois` | WHOIS (RDAP) | dominio, URL | No | al registrar | `whois_created_at`, `registrar`, `registrar_iana_id`, `registrar_abuse_email`, `registrar_abuse_phone`, `registry_name`, `registry_url` |
| `dns` | Registros DNS | dominio, URL | No | al registrar | `dns_records` |
| `hosting` | Hosting (IP/ASN) | dominio, URL, IP | No | al registrar | `hosting` |
| `subdomains` | Subdominios (CT) | dominio, URL (en URL, solo a mano) | No | al registrar | `subdomain_count`, `subdomains` |
| `web` | Webs y capturas | dominio, URL | **Sí** | solo a mano | `websites` (+ filas en `web_captures`) |
| `liveness` | ¿Sigue en línea? | dominio, URL | **Sí** | al registrar (una vez) y al pasar a Solicitado (cada 6 h) | `liveness_state`, `liveness_reason`, `liveness_checked_at`. Sus señales alimentan las reglas del ciclo de vida |
| `dirbuster` | Descubrimiento de rutas | dominio, URL | **Sí** | solo a mano, por web | — (filas en `web_captures` con `path`) |
| `download` | Contenido descargable | URL | **Sí** | al registrar | — (evidencias + IOC propuesto) |
| `platform` | Detección de plataforma | Dominio, URL | No (sin red) | al registrar | `platform` (solo si está vacía) |
| `reputation` | Reputación | dominio, URL | No (consulta a terceros) | al registrar (una vez) y al pasar a Solicitado (cada 24 h) | `reputation` |
| `shortener` | Expansión de acortadores | URL | No (sin red) | solo a mano | — (destino en la ejecución) |
| `wayback` | Wayback Machine | dominio, URL | No (archive.org visita la página) | al pasar a Confirmado | — (copia y fechas en la ejecución) |

Los **dominios parecidos** (typosquatting) no son una herramienta de activo: se comprueban por cliente desde su ficha (`/clients/:id`), a partir de sus dominios oficiales. Ver «Dominios parecidos» en CLAUDE.md.

«Toca al objetivo» = `Tool.supports_vps`. Estas herramientas van siempre por el contenedor aislado, admiten «Salir por el VPS» y **no se lanzan solas por la IP del servidor sin permiso** (ver [ARQUITECTURA.md](ARQUITECTURA.md#modelo-de-seguridad-operativa)).

En URLs, las herramientas de dominio trabajan sobre el **host** de la URL (WHOIS sube al dominio registrado) y Subdominios, sobre su **dominio registrado**. Si el host es una IP, WHOIS, DNS y Subdominios terminan sin cambios. Hosting analiza esa IP y `liveness` decide solo por la web (una IPv6 sin respuesta queda como «No se pudo comprobar», porque el sandbox no tiene IPv6). Las herramientas del contenedor aislado aceptan IPs públicas como host de una URL.

## Parámetros configurables

| Herramienta | Parámetro | Por defecto | Rango | Para qué |
|---|---|---|---|---|
| `subdomains` | `max_subdomains` | 500 | 10–5.000 | Cuántos subdominios se guardan (se cuentan todos) |
| `web` | `max_hosts` | 50 | 1–500 | Hosts (dominio + subdominios) que se visitan por ejecución |
| `dirbuster` | `max_requests` | 500 | 1–5.000 | Peticiones máximas por web |
| `dirbuster` | `concurrency` | 8 | 1–30 | Peticiones simultáneas |
| `dirbuster` | `timeout_ms` | 8000 | 1.000–30.000 | Tiempo de espera por petición |
| `download` | `max_mb` | 25 | 1–100 | Tamaño máximo del fichero. Por encima no hay hash ni evidencia |
| `reputation` | `openphish_cache_hours` | 6 | 1–48 | Horas que se guarda en caché el feed de OpenPhish (se descarga entero) |
| `wayback` | `save_page` | 1 | 0–1 | 1 = guarda la página en archive.org; 0 = solo consulta las fechas de archivado |

**User agents** (`web`, `liveness` y la captura de rutas de `dirbuster`): cada web se visita con los cuatro de por defecto (Chrome · Windows, el principal; Safari · iPhone y Chrome · Android, como móviles; Googlebot) y con los que se añadan en Configuración → General (hasta 10). `web` y «Capturar» guardan aparte la visita de cada user agent que ve un contenido distinto del principal; `liveness` los prueba por orden hasta que uno ve la web en línea (basta con uno). «Rotar el user agent» (`ua_rotation`, activado por defecto) en la configuración de cada una decide si las automáticas usan todos o solo el principal; a mano, lo elige el analista en cada ejecución (ver «Capturas web» en CLAUDE.md).

Además, en cada herramienta:
- **Activa** (`enabled`).
- **Disparadores:** al registrar y al pasar a ciertos estados, cada uno **una vez** o **periódico cada N horas**.
- **Rotar el user agent** (`ua_rotation`), solo en las que visitan con user agents.
- **Salir por el VPS** (`use_vps`) y **permitir ejecuciones automáticas por la IP del servidor** (`allow_direct`), solo en las que tocan al objetivo. Si Configuración → General no permite salir por la IP del servidor (`AppSettings.allow_direct_egress`), las que no salen por el VPS no se ejecutan de ninguna forma y `allow_direct` no cuenta.

## Recursos compartidos

| Recurso | Lo usan | Cómo llega a la herramienta |
|---|---|---|
| Dominios legítimos (`legit_domains`) | `subdomains` (no los consulta), `web` (resumen sin hermanos legítimos) | `params["legit_domains"]` (`Tool.needs_legit_domains`) |
| User agents de la rotación (por defecto + `AppSettings.extra_user_agents`) | `web`, `liveness`, `dirbuster` (solo «Capturar») | `params["user_agents"]` (`Tool.needs_user_agents`): todos o solo el principal según `params["ua_rotation"]` o `ToolConfig.ua_rotation` |
| Diccionario (`tool_wordlists`) | `dirbuster` (rutas), `shortener` (acortadores; la `0040` siembra unos 60) | `params["paths"]` (`Tool.needs_wordlist`; `Tool.wordlist_noun` da el texto de la UI) |
| Última captura de la propia URL (raíz del host, sin ruta) | `shortener` | `params["capture"]` (`Tool.needs_last_capture`) |
| Dominios de servicio del catálogo (`host_suffixes` de los proveedores activos) | `platform` | `params["platform_catalog"]` = `[{name, host_suffixes}]` (`Tool.needs_platform_catalog`) |
| Salida por el VPS | `web`, `liveness`, `dirbuster`, `download` | `params["egress"]` (`proxy`, `net`, `name`) |
| Resolvers DNS públicos (`DNS_RESOLVERS`) | `dns`, `hosting`, `liveness` | `settings.dns_resolvers` (por defecto 1.1.1.1 y 8.8.8.8) |

## Fuentes externas

| Herramienta | Consulta | Clave de API |
|---|---|---|
| `whois` | Bootstrap RDAP de IANA, RDAP del registro, `rdap.iana.org` (operador del TLD) | No |
| `subdomains` | crt.sh y, si falla, Cert Spotter (≈10 peticiones/h sin clave) | No |
| `hosting` | DNS de Team Cymru (ASN) y RDAP del RIR | No |
| `dns` | Resolvers públicos | No |
| `platform` | Nada: el catálogo y la lista integrada `KNOWN_PLATFORMS` ([tools/platforms.py](../backend/app/tools/platforms.py)) | No |
| `reputation` | Feed de OpenPhish (en caché), URLhaus, Google Safe Browsing (Lookup API v4), VirusTotal (API v3, 4 consultas/min) y búsqueda de urlscan.io | URLhaus: `URLHAUS_AUTH_KEY`; Safe Browsing: `GOOGLE_SAFE_BROWSING_KEY`; VirusTotal: `VIRUSTOTAL_API_KEY`; urlscan.io: opcional (`URLSCAN_API_KEY`). Sin su clave, la fuente no se consulta ni sale en el resultado, y el resto funciona. Todas se pueden guardar también en su tarjeta de Configuración → Herramientas |
| `shortener` | Nada: la cadena de redirecciones de la última captura y la lista de acortadores | No |
| `wayback` | «Save Page Now» y CDX de archive.org | Opcional: `ARCHIVE_ORG_ACCESS_KEY` y `ARCHIVE_ORG_SECRET_KEY` (API autenticada, más margen) |
| Dominios parecidos (por cliente) | Resolvers públicos (NS, A, AAAA, MX) y RDAP de las registradas | No |
| `web`, `liveness`, `dirbuster`, `download` | El propio objetivo, desde el contenedor aislado | — |

## Qué devuelve una herramienta

`Tool.run(asset, settings, params) -> ToolResult` ([tools/base.py](../backend/app/tools/base.py)):

| Campo | Uso |
|---|---|
| `changes` | Propiedades del activo que cambiar. Solo se aplican las de `Tool.writes`; cada cambio queda en `asset_property_changes`, salvo las de `Tool.unlogged` |
| `output` | Resumen para la UI (`tool_runs.output`) |
| `captures` | Visitas web → filas de `web_captures` + PNG en el volumen `captures` |
| `files` | Ficheros → evidencias (con su SHA-256 verificado y sin repetir) |
| `status_change` | `(estado, nota)` que el runner aplica si el analista no cambió el estado mientras tanto |

`run` es síncrono, no toca la BD y lanza `ToolError` para un fallo esperado (mensaje para el analista).

## Añadir una herramienta

1. Subclase de `Tool` en `backend/app/tools/<clave>.py` con `key`, `name`, `description`, `asset_types`, `writes`, `default_config` y `run`. Si toca al objetivo: `supports_vps = True` y todo el acceso al sitio a través del lanzador.
2. Registrarla en `TOOLS` (`backend/app/tools/__init__.py`).
3. Icono y etiquetas en `frontend/src/features/tools/toolMeta.ts`.
4. Si escribe una propiedad nueva del activo: columna + migración, `FIELD_META` en el frontend y, si otra herramienta la necesita, `AssetSnapshot`.
5. Si sus criterios no son obvios, rellenar `Tool.criteria` (se muestran en Configuración → Herramientas).
6. Tests de la lógica sin red en `backend/tests/`.
