<div align="center">

<img src="docs/LogoTakedownHQ.png" alt="TakedownHQ" width="260" />

# TakedownHQ

**Plataforma centralizada de gestión de takedowns**

Detecta, documenta y derriba dominios, URLs, perfiles y apps fraudulentas,<br />
con las vías de retirada adecuadas para cada activo.

![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)
![React 19](https://img.shields.io/badge/React_19-20232A?style=flat-square&logo=react&logoColor=61DAFB)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?style=flat-square&logo=typescript&logoColor=white)
![PostgreSQL 16](https://img.shields.io/badge/PostgreSQL_16-4169E1?style=flat-square&logo=postgresql&logoColor=white)
![Celery + Redis](https://img.shields.io/badge/Celery_+_Redis-37814A?style=flat-square&logo=celery&logoColor=white)
![Docker Compose](https://img.shields.io/badge/Docker_Compose-2496ED?style=flat-square&logo=docker&logoColor=white)

</div>

---

Aplicación web para gestionar takedowns de dominios, URLs, perfiles de redes sociales y otros activos online: registro de activos, evidencias, solicitudes a proveedores y seguimiento de su estado.

Construida sobre la plantilla [AJBWebAppTemplate](https://github.com/jodarb/AJBWebAppTemplate).

## Qué hace

- **Activos:** de momento, **dominios y URLs**; el resto de tipos (IPs, perfiles de RRSS, apps, correos, teléfonos, anuncios…) se habilitarán poco a poco. Alta rápida desde la barra lateral, normalización (admite valores *defanged*), clientes, naturaleza y ciclo de vida (detectado → confirmado → solicitado → retirado, con rechazado, reactivado y descartado). Todo cambio de estado, cliente o naturaleza queda en el historial con su timestamp UTC. Cada activo tiene un **ID visible incremental** (`#12`) que la base de datos genera y no deja cambiar.
- **URLs con datos de dominio:** las herramientas de dominio se ejecutan también sobre las URLs (WHOIS, DNS y hosting sobre su host; subdominios sobre su dominio registrado; la captura, sobre la propia URL), así que el detalle de una URL muestra casi lo mismo que el de un dominio, además de si redirige y por dónde. Desde la URL se puede dar de alta su dominio como activo.
- **Lista de activos:** filtros y orden por cualquier columna (en la URL, para compartirlos), anchos ajustados al contenido, marca de herramientas periódicas por activo y **acciones en masa**: cambiar estado, asignar cliente, cambiar naturaleza, añadir una nota, adjuntar una evidencia, apagar o reanudar periódicas y eliminar.
- **Herramientas automáticas** (Celery). Cada disparador (al registrar, al cambiar a un estado) las ejecuta **una vez** o **arranca una periódica en el activo**; en cada activo se puede fijar otra periodicidad, que manda. Una periódica no se apaga sola: se apaga a mano, al cerrar el activo (pregunta) o tras 30 días sin cambio de estado (medida de seguridad, configurable en **Configuración → General**). Siempre se pueden lanzar a mano:
  - WHOIS (RDAP), con el operador del registro del TLD
  - Subdominios (Certificate Transparency)
  - Registros DNS
  - Hosting (IP, ASN y abuso por RDAP)
  - Webs y capturas: cada visita se hace en un contenedor efímero y aislado, y detecta cambios en la web. Analiza el phishing (qué datos pide, adónde los envía, indicadores de kit) y el certificado TLS (con los dominios hermanos del certificado).
  - ¿Sigue en línea?: comprobación (DNS, suspensión en el registro y HTTP) que sugiere «Retirado» y pasa sola a «Reactivado» un activo retirado que vuelve a estar en línea (la lista lo resalta en rojo); por defecto, periódica cada 6 h desde que el activo pasa a «Solicitado».
  - Descubrimiento de rutas (estilo dirbuster): solo a mano, sobre una web ya identificada, con un diccionario editable. Las rutas que responden aparecen como webs nuevas, con captura bajo demanda.
  - Contenido descargable (solo URLs): si la URL sirve un fichero (APK, ejecutable, ZIP, PDF, documento con macros…), lo descarga en el contenedor aislado con un tope de tamaño y sin abrirlo, identifica su tipo real, lo guarda como evidencia y propone su SHA-256 como IOC. Los enlaces de Google Drive y Dropbox se convierten en descarga directa. Por defecto, al registrar la URL.
- **De dominio a URL:** cada web de un dominio y cada ruta descubierta (también las de una URL) tienen un botón «+ Activo» en la caja «Webs» que la da de alta como activo de tipo URL, con el mismo cliente, para seguir analizándola con las herramientas de URL.
- **Salida por VPS:** las herramientas que tocan al objetivo (webs, comprobación de vida, descubrimiento de rutas y contenido descargable) pueden salir por un VPS propio con WireGuard, para no revelar la IP del servidor. Se pega el `.conf` del cliente en **Configuración → VPS de salida** y se activa «Salir por el VPS» en cada herramienta. Si el túnel no está disponible, la ejecución falla: nunca sale por la IP del servidor. En el detalle del activo cada herramienta indica por dónde sale y si el VPS está disponible.
- **Nada toca al objetivo por la IP del servidor sin permiso expreso:** cada acción manual que saldría por ella pide confirmación; al dar de alta o cambiar de estado se pregunta si lanzar las herramientas automáticas que saldrían por ella (o hacerlo sin ellas); y las automáticas sin VPS solo se lanzan con ese permiso o con el de la herramienta. Si el VPS cae o deja de estar configurado, un aviso deja desactivar las herramientas que salen por él.
- **Dominios legítimos:** lista común (Google, Microsoft, GitHub, Netlify…) que las herramientas no tratan como sospechosos: Subdominios no los consulta y el análisis TLS no los muestra como dominios hermanos ni los propone como IOC.
- **Vías de takedown:** a partir de lo que encuentran las herramientas y de la naturaleza del activo, propone a quién denunciar y en qué orden:
  - Registrador, hosting/CDN, DNS, registro del TLD y listas de bloqueo, con sus canales de abuso.
  - Indica con qué herramienta se identificó cada vía y fusiona las del mismo proveedor.
- **Catálogo de proveedores:** canales de denuncia y reglas para reconocerlos (IANA ID, ASN, sufijos de NS/MX/host, plataforma, TLD). Los proveedores descubiertos se añaden con un clic desde las vías.
- **IOCs:** marca como indicador, con un clic, las IPs (IPv4 e IPv6) y la URL raíz de un dominio, los hallazgos del análisis de phishing, los dominios hermanos del certificado y el SHA-256 de los ficheros que sirve una URL. Lo que encuentran las herramientas aparece como **IOCs propuestos** en el detalle del activo, para aceptarlo con un clic (nunca se marcan solos). Cada IOC lleva TLP, confianza, etiquetas y en qué activos aparece, y se consultan en la página **IOCs**, desde donde se **exportan** a CSV, STIX 2.1 (OpenCTI) o MISP: solo los compartibles y con TLP que lo permita. El envío directo a MISP y OpenCTI está en la hoja de ruta.
- **Evidencias:** ficheros con título y nota por activo (hasta 50 MB por defecto, configurable; con SHA-256), subidos a mano o guardados por una herramienta («Contenido descargable»), que se indica en cada uno. Se descargan siempre como adjunto, nunca se abren en el navegador.

## Documentación

| Documento | Contenido |
|---|---|
| [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md) | Servicios, redes, capas del backend, ciclo de una ejecución de herramienta y modelo de seguridad operativa |
| [docs/HERRAMIENTAS.md](docs/HERRAMIENTAS.md) | Catálogo de herramientas: tipos de activo, disparadores, parámetros por defecto y cómo añadir una |
| [docs/API.md](docs/API.md) | Índice de endpoints por área (el detalle, en Swagger) |
| [docs/MODELO-DATOS.md](docs/MODELO-DATOS.md) | Tablas, relaciones, restricciones y enums |
| [docs/PLAN.md](docs/PLAN.md) | Plan de trabajo de herramientas e IOCs |
| [docs/REVISION-2026-10-20.md](docs/REVISION-2026-10-20.md) | Última revisión de código: errores abiertos, pendientes y huecos de tests |
| [CLAUDE.md](CLAUDE.md) | Referencia detallada de cada funcionalidad, decisiones de diseño y convenciones |

## Estado

- **Hecho:** activos (dominios y URLs) con su ciclo de vida, 8 herramientas automáticas, periódicas por activo, salida por VPS, vías de takedown, catálogo de proveedores, IOCs con exportación, evidencias y acciones en masa.
- **Aún no:** casos (las solicitudes de takedown como entidad con su seguimiento), alta masiva, el resto de tipos de activo y el envío directo de IOCs a MISP/OpenCTI.
- **Errores conocidos:** ver [docs/REVISION-2026-10-20.md](docs/REVISION-2026-10-20.md). Por ejemplo, con 500 periódicas o más descartadas a la vez, el planificador deja de lanzar el resto, y el sandbox de captura no tiene IPv6.

## Hoja de ruta

El plan de trabajo está en [docs/PLAN.md](docs/PLAN.md):

1. ✅ Comprobación de vida periódica, con sugerencia de «Retirado» o «Reactivado».
2. ✅ Operador del registro del TLD.
3. IOCs: ✅ marcado, vista, propuestas de las herramientas y exportación (CSV, STIX 2.1, MISP); pendiente el envío directo a MISP y OpenCTI.
4. ✅ Análisis de formularios y destinos de los datos del phishing (en parte).
5. ✅ Certificado TLS.
6. Reputación en listas de bloqueo.
7. ✅ Descubrimiento de rutas con diccionario editable.
8. Dominios parecidos (typosquatting).
9. Infraestructura relacionada.

Herramientas para URLs (CLAUDE.md → Pendiente): ✅ contenido descargable; después, detección de plataforma, reputación, Wayback Machine, acortadores y urlscan.io.

## Stack

- **Backend:** FastAPI · Pydantic v2 · SQLAlchemy 2 (async) · Alembic · PostgreSQL 16
- **Tareas en segundo plano:** Celery + Redis
- **Frontend:** React 19 · TypeScript (strict) · Vite · Tailwind CSS v4 · shadcn/ui
- **Entorno:** Docker Compose

## Requisitos

- Docker Desktop (o Docker Engine + Compose v2)
- Opcional, para desarrollo fuera de Docker: Python 3.12+, Node 22+, [uv](https://docs.astral.sh/uv/)

## Arranque rápido

```bash
cp .env.example .env
docker compose up -d --build
```

| Servicio | URL |
|---|---|
| Frontend | http://localhost:5173 |
| API | http://localhost:8000/api/v1 |
| Documentación de la API (Swagger) | http://localhost:8000/docs |

Las migraciones se aplican solas al arrancar el backend.

El catálogo de proveedores se precarga con 30 proveedores conocidos en una base de datos nueva (migración `0008`); se edita en **Proveedores**.

Las evidencias se guardan en el volumen `evidence` y las capturas web en `captures`; `docker compose down -v` los borra junto con la base de datos.

La herramienta de capturas web crea un contenedor efímero por cada visita. Para ello el servicio `capture-launcher` monta el socket de Docker (`/var/run/docker.sock`), y es el único que lo hace. La primera vez se descarga la imagen de Chromium y Playwright, de alrededor de 2 GB. El servicio `sandbox-firewall` (red del host, `NET_ADMIN`) aplica reglas iptables para que esos contenedores solo lleguen a IPs públicas: ni a la red local ni a los servicios del host.

> **Instalaciones anteriores:** la red `takedownhq-sandbox` tiene ahora un nombre de puente fijo. Si Compose avisa de que la red no coincide, recréala: `docker compose down && docker compose up -d --build` (sin `-v`, no se borran datos). Más detalles en [CLAUDE.md](CLAUDE.md).

### Salida por VPS

Para que las herramientas salgan por tu VPS en vez de por la IP del servidor:

1. En el VPS, un servidor WireGuard con reenvío y NAT hacia Internet. Recomendado: un firewall que impida reenviar el tráfico del túnel a redes privadas y a `169.254.0.0/16` (metadatos del proveedor).
2. En `.env`, una clave para cifrar la config (lleva la clave privada de WireGuard) en `SECRETS_ENCRYPTION_KEY`; `.env.example` explica cómo generarla. Guárdala con los backups de la BD.
3. En **Configuración → VPS de salida**, pega el fichero del cliente (formato wg-quick: `[Interface]` y un `[Peer]`) y pulsa «Probar conexión»: muestra la IP de salida.
4. Activa «Salir por el VPS» en las herramientas que quieras.

El túnel lo levanta el lanzador bajo demanda, con [gluetun](https://github.com/qdm12/gluetun) (contenedor `takedownhq-vps`). Los contenedores de captura que salen por él van en una red interna sin Internet: si el túnel cae, la ejecución falla y no hay fuga de IP.

## Modelos y migraciones

Crea los modelos en `backend/app/models/`, impórtalos en `models/__init__.py` y genera la migración:

```bash
docker compose up -d
docker compose exec backend alembic revision --autogenerate -m "descripción del cambio"
docker compose restart backend   # aplica la migración al arrancar
```

`docker compose exec backend alembic check` confirma que modelos y migraciones están sincronizados.

## Comandos habituales

```bash
docker compose logs -f backend worker     # logs
docker compose restart frontend           # tras añadir dependencias npm
docker compose restart worker beat        # tras cambiar tareas de Celery o herramientas
docker compose up -d --build capture-runner capture-launcher sandbox-firewall  # tras cambiar el contenedor de captura, el lanzador o el cortafuegos
docker compose up -d --build backend worker beat  # tras añadir dependencias Python
docker compose exec backend pytest        # tests del backend
docker compose exec backend ruff check app tests  # lint del backend (Ruff)
docker compose exec frontend npm run lint # lint del frontend (Oxlint)
docker compose exec frontend npm run typecheck  # typecheck del frontend (tsc)
docker compose down                       # parar
docker compose down -v                    # parar y borrar la base de datos
```

### Dependencias de Python

Las dependencias directas están en `backend/requirements.in`. `requirements.txt` es un lock generado; no se edita a mano:

```bash
cd backend
uv pip compile requirements.in --python-version 3.12 -o requirements.txt
```

### Componentes de shadcn/ui

```bash
cd frontend
npx shadcn@latest add dialog table tabs
```

## Integración continua

Cada push a `main` y cada pull request pasan por GitHub Actions (`.github/workflows/ci.yml`): lint, comprobación de migraciones y tests del backend, y lint, typecheck y build del frontend.

## Convenciones

Las directrices de estilo visual, estructura y desarrollo están en [CLAUDE.md](CLAUDE.md).

## Alcance

El `docker-compose.yml` es **solo para desarrollo**: servidor de desarrollo de Vite, recarga en caliente, credenciales por defecto y puertos de Postgres/Redis expuestos. No incluye autenticación ni configuración de producción; cada proyecto las añade según sus necesidades.

> **Importante:** sin autenticación, cualquiera que llegue a la API puede borrar activos, cambiar el VPS de salida o lanzar herramientas contra objetivos. No lo expongas fuera de tu equipo o de una red de confianza.
