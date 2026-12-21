# Arquitectura

Visión de conjunto de TakedownHQ: qué servicios hay, cómo se comunican, cómo se ejecuta una herramienta y qué garantías de aislamiento hay. La instalación y la configuración están en el [README](../README.md).

## Servicios

Todo se levanta con `docker compose up -d --build`.

| Servicio | Imagen / código | Qué hace |
|---|---|---|
| `db` | `postgres:16-alpine` | Base de datos. Migraciones con Alembic, aplicadas al arrancar el backend |
| `redis` | `redis:7-alpine` | Broker y backend de resultados de Celery |
| `backend` | [backend/](../backend) | API FastAPI (`/api/v1`). Nunca sale a Internet salvo para gestionar el túnel del VPS a través del lanzador |
| `worker` | [backend/](../backend) | Worker de Celery: ejecuta las herramientas (`tools.run`). Consulta servicios públicos (RDAP, DNS, crt.sh) y delega en el lanzador todo lo que toca al objetivo |
| `beat` | [backend/](../backend) | Celery Beat: `tools.schedule_due` cada 5 min, `lifecycle.evaluate_due` (reglas del ciclo de vida con tiempo) cada 15 min y `tools.reap_orphaned` cada 10 min |
| `capture-launcher` | [capture/launcher/](../capture/launcher) | Único servicio con el socket de Docker. Crea un contenedor efímero y endurecido por cada visita, sondeo o descarga, y gestiona la salida por el VPS (gluetun o la pasarela SSH/SOCKS5) |
| `capture-runner` | [capture/runner/](../capture/runner) | Solo construye la imagen de captura (Chromium + Playwright) y crea las redes; termina al momento |
| `vps-gateway` | [capture/gateway/](../capture/gateway) | Solo construye la imagen de la pasarela de salida por SSH o SOCKS5; termina al momento |
| `sandbox-firewall` | [capture/firewall/](../capture/firewall) | Reglas iptables en el host: el sandbox solo llega a IPs públicas. El lanzador no arranca sin él (fail-closed) |
| `frontend` | [frontend/](../frontend) | En desarrollo, el servidor de Vite (React 19); en producción (`docker-compose.prod.yml`), nginx sin privilegios con la UI compilada ([frontend/nginx/](../frontend/nginx)). En los dos casos hace de proxy de `/api` al backend, y en producción es el único servicio publicado en el host (en `127.0.0.1` por defecto) |

Contenedores que crea el lanzador bajo demanda (no están en el compose):
- **Contenedores de captura**, uno por visita, de la imagen `takedownhq-capture-runner`. Se destruyen al terminar.
- **`takedownhq-vps`**: la salida por el VPS, con un proxy HTTP en `:8888`, solo si hay herramientas que salen por él. Según el método: cliente WireGuard (gluetun) o la pasarela `takedownhq-vps-gateway` (Privoxy que reenvía todo a un SOCKS5: el de `ssh -D` al VPS o un proxy SOCKS5). La pasarela no tiene privilegios (`cap_drop ALL`, solo lectura) y no tiene salida directa: si el SOCKS5 cae, Privoxy devuelve un error.

## Redes

```mermaid
flowchart LR
    subgraph default["red default"]
        FE[frontend] --> BE[backend]
        BE --> DB[(db)]
        BE --> R[(redis)]
        W[worker] --> DB
        W --> R
        B[beat] --> R
    end
    subgraph control["capture-control (interna)"]
        W --> L[capture-launcher]
        BE --> L
    end
    L -. socket Docker .-> C1
    L -. socket Docker .-> VPS
    subgraph sandbox["takedownhq-sandbox (puente tdhq-sandbox)"]
        C1[captura directa] --> NET((Internet<br/>solo IPs públicas))
        VPS[takedownhq-vps<br/>gluetun] --> NET
    end
    subgraph egress["takedownhq-egress (interna)"]
        C2[captura por VPS] --> VPS
    end
    FW[sandbox-firewall<br/>red del host] -. iptables .-> sandbox
```

- **`capture-control`** (interna): el worker y el backend hablan con el lanzador. Sin salida a Internet.
- **`takedownhq-sandbox`**: los contenedores de captura en salida directa y el túnel al VPS. Solo tienen salida a Internet. El cortafuegos rechaza destinos no públicos (RFC 1918, CGNAT, loopback, enlace local y metadatos, multicast, ULA IPv6) y todo lo que va al propio host.
- **`takedownhq-egress`** (interna, sin gateway): los contenedores de captura que salen por el VPS. Su único camino es el proxy de `takedownhq-vps`. Si el túnel cae, la visita falla en lugar de salir por la IP del servidor.

## Capas del backend

```text
api/v1/endpoints  →  services  →  models (SQLAlchemy)
                         ↓
                      tools  (sin BD; las llama el worker)
workers/tool_runner  →  tools + services
```

- **`api/v1/endpoints`**: validación con Pydantic (`schemas/`) y traducción de excepciones a códigos HTTP. Sin lógica de negocio.
- **`services`**: toda la lógica (activos, periódicas, vías de takedown, IOCs, VPS…). Asíncrona.
- **`tools`**: una clase por herramienta. `run(snapshot, settings, params) -> ToolResult` es **síncrono y no toca la BD**. `tools` no importa de `services` (al revés sí).
- **`workers`**: tareas de Celery. Cada tarea abre su propio engine con `NullPool` dentro de `asyncio.run()`.

## Ciclo de una ejecución de herramienta

```mermaid
sequenceDiagram
    participant UI as Frontend
    participant API as backend
    participant Q as Redis/Celery
    participant W as worker
    participant L as lanzador
    participant C as contenedor efímero

    UI->>API: alta, cambio de estado o «Ejecutar»
    API->>API: tool_service.dispatch / run_manually<br/>(¿aplica? ¿permiso para salir directo?)
    API->>Q: tool_runs (pending) + send_task("tools.run")
    Q->>W: tools.run(run_id)
    W->>W: 1. running + AssetSnapshot + config
    opt la herramienta sale por el VPS
        W->>L: POST /vps/ensure (fail-closed)
    end
    W->>W: 2. tool.run() en un hilo
    opt la herramienta toca al objetivo
        W->>L: POST /capture · /check · /dirb · /download
        L->>C: docker run (endurecido)
        C-->>L: una línea JSON en stdout
        L-->>W: resultado
    end
    opt salió por el VPS
        W->>L: GET /vps/status (si cayó, se descarta todo)
    end
    W->>W: 3. aplica changes (solo los de Tool.writes) + log de cambios<br/>capturas, evidencias, cambio de estado
    W->>W: 4. si cambió el estado: dispatch(ON_STATUS_CHANGE)
    UI->>API: polling del detalle
```

Garantías del runner ([workers/tool_runner.py](../backend/app/workers/tool_runner.py)):
- Una ejecución **nunca queda «en curso»** indefinidamente: cualquier fallo la cierra como fallida. Si muere el proceso, `tools.reap_orphaned` la cierra.
- Una herramienta **solo modifica las propiedades que declara** en `Tool.writes`; el resto se ignora con un aviso en el log.
- Un cambio de estado pedido por una herramienta **solo se aplica si el analista no cambió el estado** mientras se ejecutaba.
- Si el túnel al VPS cae durante la ejecución, **los resultados se descartan**: «no responde» sería un fallo nuestro, no del objetivo.

## Periódicas

```mermaid
stateDiagram-v2
    [*] --> EnMarcha: disparador en modo periódico<br/>o intervalo fijado en el activo
    EnMarcha --> EnMarcha: schedule_due (cada 5 min):<br/>encola y programa la siguiente
    EnMarcha --> Apagada: a mano · al cerrar (Retirado/Descartado) ·<br/>N días sin cambio de estado
    Apagada --> EnMarcha: «Reanudar» · siguiente cambio de estado<br/>(solo las apagadas por inactividad)
    EnMarcha --> [*]: «Según configuración general»<br/>(quita el ajuste del activo)
```

Hay una fila por activo y herramienta (`asset_tool_schedules`). Lo fijado en el activo (`source = asset`) tiene prioridad sobre los disparadores. `schedule_due` no lanza nada en activos descartados, con la herramienta inactiva, con una ejecución suya en cola o sin permiso para salir por la IP del servidor.

## Modelo de seguridad operativa

El principio es: **nada toca al objetivo por la IP del servidor sin permiso expreso**.

| Capa | Mecanismo |
|---|---|
| Qué toca al objetivo | Solo `web`, `liveness`, `dirbuster` y `download` (`Tool.supports_vps`). WHOIS, DNS, Hosting y Subdominios consultan servicios públicos |
| Aislamiento | Contenedor efímero por visita: usuario sin privilegios, sistema de archivos de solo lectura, `cap_drop ALL`, `no-new-privileges`, límites de memoria, CPU y procesos |
| Anti-SSRF | El runner bloquea IPs no públicas (también en cada redirección) y los service workers; el cortafuegos del host lo refuerza a nivel de red |
| Salida por VPS | Red interna sin gateway + proxy de `takedownhq-vps` (WireGuard, SSH o SOCKS5). Fail-closed antes, durante y después de la ejecución. DNS resuelto en el otro extremo. SSH solo conecta si el servidor presenta la clave indicada; SOCKS5 no cifra entre el servidor y el proxy |
| Permiso para salir directo | Manual: confirmación en la UI cada vez. Automática: `ToolConfig.allow_direct` o `?allow_direct=true` en la acción del usuario. Por encima de ambos, `AppSettings.allow_direct_egress`: desactivado, nada que toque al objetivo sale directo (API 409, planificador y worker lo rechazan) |
| Secretos | La config del VPS (fichero de WireGuard, clave privada SSH, contraseña SOCKS5) se guarda cifrada con Fernet (`SECRETS_ENCRYPTION_KEY`); nunca sale por la API |
| Evidencias | Se sirven siempre como adjunto `application/octet-stream` con `nosniff` y `CSP: sandbox` |
| Datos en la UI | Dominios y URLs maliciosos siempre *defanged* y nunca como enlaces |

## Usuarios y permisos

- **Autenticación local** (sin MFA de momento): usuario y contraseña (argon2id, mínimo 12 caracteres). El login abre una sesión en `user_sessions` y pone una cookie HttpOnly y `SameSite=Strict` con un token aleatorio, del que la BD solo guarda el SHA-256. La sesión caduca tras 8 h sin actividad o a los 7 días (`SESSION_IDLE_HOURS`, `SESSION_MAX_DAYS`). Desactivar un usuario, cambiarle la contraseña o resetearla cierra sus sesiones al momento. Tras 5 fallos seguidos, el usuario queda bloqueado 15 minutos.
- **Roles** (`core/permissions.py`): lector (solo lee y exporta IOCs), analista (activos, herramientas, IOCs y proveedores, sin borrar ni configurar), admin (además clientes, borrados, configuración, usuarios y auditoría) y master (como admin y, además, gestiona a otros masters). Los endpoints comprueban **permisos**, no roles (`api/deps.require`). Algunos permisos se pueden dar uno a uno: hoy, «borrar IOCs» a un analista.
- **Master inicial:** en cada arranque del backend, `python -m app.cli ensure-master` lo crea si no hay ningún master activo (`MASTER_USERNAME`, `MASTER_PASSWORD`; sin contraseña, `admin` / `admin`, con aviso en la web y en el log de cada arranque hasta que se cambie; con contraseña, hay que cambiarla al entrar). Recuperación: `python -m app.cli reset-password <usuario> [--master]`.
- **Auditoría** (`core/audit.py`): un middleware anota cada petición que modifica algo (también las rechazadas), los logins (también los fallidos) y las exportaciones y descargas en `audit_log`, repartidas en tres registros (actividad, administración y usuarios), y cada petición a la API en `access_log`, como el `access.log` de Apache (se guarda 30 días por defecto). Además, el historial del activo, las evidencias y las ejecuciones manuales guardan su autor.
- **Visibilidad por cliente** (`core/scope.py`): un lector o analista ve todos los clientes o una selección, en la que «sin cliente» es una opción más; admins y masters ven siempre todo. `ensure_visible` responde 404 (no 403) a cualquier ruta que nombre un cliente, activo, evidencia, captura o IOC fuera de su alcance, y los listados, las acciones en masa y los IOCs (y sus avistamientos, también al exportar) se filtran.

**Lo que sigue haciendo falta por fuera:** HTTPS (la cookie de sesión es `Secure`), con un proxy inverso o una VPN delante de la web. Postgres y Redis escuchan solo en `127.0.0.1` en desarrollo y no se publican en producción. La IP del cliente que guarda la auditoría la da el proxy de fuera (`X-Forwarded-For`): el nginx del frontend la toma de redes privadas (`real_ip`) y uvicorn la acepta con `--proxy-headers`. Ver [Antes de instalar](INSTALACION.md#antes-de-instalar).

## Almacenamiento

| Dónde | Qué | Quién escribe |
|---|---|---|
| PostgreSQL (`pgdata`) | Todo el modelo de datos ([MODELO-DATOS.md](MODELO-DATOS.md)) | backend, worker |
| Volumen `captures` (`/data/captures/<activo>/<host>/<ts>.png`) | Capturas de pantalla | worker (el backend lo monta en solo lectura) |
| Volumen `evidence` (`/data/evidence/<activo>/<evidencia>`) | Evidencias, sin el nombre original | backend (subidas) y worker (ficheros de herramientas) |

`docker compose down -v` borra los tres.

## Frontend

- **React 19 + TypeScript estricto**, Vite, Tailwind v4 y shadcn/ui. Router: `react-router`.
- **Rutas:** `/` (lista de activos), `/assets/:assetId` (detalle), `/iocs`, `/providers`, `/settings?seccion=…`. `/tools` redirige a Configuración.
- **Organización:** `features/<área>/` para cada funcionalidad, `services/` para los clientes de la API (`request()` de `services/api.ts`) y `types/` para los contratos (reflejo de `schemas/` del backend; se sincronizan a mano).
- **Estado del servidor:** sin librería de caché. Hooks propios (`useAssets`, `useAppSettings`, `usePolling`…) y contadores `version`/`refreshKey` para forzar recargas.
- **Listas grandes:** virtualizadas con TanStack Virtual (activos, IOCs).
- **Proveedores globales** montados en `App.tsx`: `DirectEgressProvider` (avisos de salida por la IP del servidor) y el aviso de VPS caído.
