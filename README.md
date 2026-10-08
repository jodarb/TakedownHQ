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

La herramienta de capturas web crea un contenedor efímero por cada visita. Para ello el servicio `capture-launcher` monta el socket de Docker (`/var/run/docker.sock`), y es el único que lo hace. La primera vez se descarga la imagen de Chromium y Playwright, de alrededor de 2 GB. Más detalles en [CLAUDE.md](CLAUDE.md).

## Modelos y migraciones

Crea los modelos en `backend/app/models/`, impórtalos en `models/__init__.py` y genera la migración:

```bash
docker compose up -d
docker compose exec backend alembic revision --autogenerate -m "descripción del cambio"
docker compose restart backend   # aplica la migración al arrancar
``` `docker compose exec backend alembic check` confirma que modelos y migraciones están sincronizados.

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
