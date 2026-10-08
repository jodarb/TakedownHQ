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

- **Activos:** de momento, **dominios y URLs**; el resto de tipos (IPs, perfiles de RRSS, apps, correos, teléfonos, anuncios…) se habilitarán poco a poco. Alta rápida desde la barra lateral, normalización (admite valores *defanged*), clientes, naturaleza y ciclo de vida (detectado → confirmado → solicitado → retirado, con rechazado, reactivado y descartado). Todo cambio de estado, cliente o naturaleza queda en el historial con su timestamp UTC.
- **Herramientas automáticas** (Celery, al registrar, al cambiar de estado, periódicas o a mano):
  - WHOIS (RDAP)
  - Subdominios (Certificate Transparency)
  - Registros DNS
  - Hosting (IP, ASN y abuso por RDAP)
  - Webs y capturas: cada visita se hace en un contenedor efímero y aislado, y detecta cambios en la web.
- **Vías de takedown:** a partir de lo que encuentran las herramientas y de la naturaleza del activo, propone a quién denunciar y en qué orden:
  - Registrador, hosting/CDN, DNS, registro del TLD y listas de bloqueo, con sus canales de abuso.
  - Indica con qué herramienta se identificó cada vía y fusiona las del mismo proveedor.
- **Catálogo de proveedores:** canales de denuncia y reglas para reconocerlos (IANA ID, ASN, sufijos de NS/MX/host, plataforma, TLD). Los proveedores descubiertos se añaden con un clic desde las vías.
- **IOCs:** marca como indicador, con un clic, las IPs (IPv4 e IPv6) y la URL raíz de un dominio. Cada IOC lleva TLP, confianza, etiquetas y en qué activos aparece, y se consultan en la página **IOCs**. La exportación a MISP y OpenCTI está en la hoja de ruta.
- **Evidencias:** ficheros con título y nota por activo (hasta 50 MB, con SHA-256). Se descargan siempre como adjunto, nunca se abren en el navegador.

## Hoja de ruta

El plan de trabajo está en [docs/PLAN.md](docs/PLAN.md):

1. Comprobación de vida periódica, con sugerencia de «Retirado» o «Reactivado».
2. Contacto de abuso del registro del TLD.
3. IOCs con exportación a MISP y OpenCTI.
4. Análisis de formularios y destinos de los datos del phishing.
5. Certificado TLS.
6. Reputación en listas de bloqueo.
7. Descubrimiento de rutas con diccionario editable.
8. Dominios parecidos (typosquatting).
9. Infraestructura relacionada.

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

La herramienta de capturas web crea un contenedor efímero por cada visita. Para ello el servicio `capture-launcher` monta el socket de Docker (`/var/run/docker.sock`), y es el único que lo hace. La primera vez se descarga la imagen de Chromium y Playwright, de alrededor de 2 GB. Más detalles en [CLAUDE.md](CLAUDE.md).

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
docker compose up -d --build backend worker beat  # tras añadir dependencias Python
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

## Convenciones

Las directrices de estilo visual, estructura y desarrollo están en [CLAUDE.md](CLAUDE.md).

## Alcance

El `docker-compose.yml` es **solo para desarrollo**: servidor de desarrollo de Vite, recarga en caliente, credenciales por defecto y puertos de Postgres/Redis expuestos. No incluye autenticación ni configuración de producción; cada proyecto las añade según sus necesidades.
