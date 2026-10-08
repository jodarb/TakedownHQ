# AJBWebAppTemplate

Plantilla base para herramientas web de ciberseguridad, análisis forense y CTI.

- **Backend:** FastAPI · Pydantic v2 · SQLAlchemy 2 (async) · Alembic · PostgreSQL 16
- **Tareas en segundo plano:** Celery + Redis
- **Frontend:** React 19 · TypeScript (strict) · Vite · Tailwind CSS v4 · shadcn/ui
- **Entorno:** Docker Compose

<!-- example:start -->
Incluye una vista de ejemplo (*Timeline Explorer*) que recorre todo el stack y se elimina con un script.
<!-- example:end -->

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

<!-- example:start -->
## Crear un proyecto nuevo

La forma recomendada es el botón **Use this template** del repositorio en GitHub, que crea un repositorio nuevo con historial limpio. Después:

```bash
# 1. Clonar el repositorio creado desde la plantilla
git clone https://github.com/jodarb/mi-herramienta.git ~/Code/mi-herramienta
cd ~/Code/mi-herramienta

# 2. Quitar la vista de ejemplo (opcional: puedes mantenerla como referencia al principio)
./scripts/remove-example.sh

# 3. Configurar y arrancar
cp .env.example .env
docker compose up -d --build

# 4. Commit inicial del proyecto
git add -A && git commit -m "Proyecto inicial desde AJBWebAppTemplate" && git push
```

Sin GitHub (solo en local), sustituye el paso 1 por:

```bash
git clone https://github.com/jodarb/AJBWebAppTemplate.git ~/Code/mi-herramienta
cd ~/Code/mi-herramienta
rm -rf .git && git init
```

El script del paso 2 también limpia las partes de `CLAUDE.md` y `README.md` que solo aplican a la plantilla (incluida esta sección) y se borra a sí mismo. Después, renombra el proyecto en:

- `backend/app/core/config.py` → `project_name` (o la variable `PROJECT_NAME` en `.env`)
- `frontend/index.html` → `<title>`
- `CLAUDE.md` → título y descripción
- `README.md` → título, descripción e introducción

El nombre del proyecto en Docker Compose se toma de la carpeta, así que cada proyecto tiene sus propios contenedores y volúmenes. Si vas a tener varias herramientas en marcha a la vez, cambia los puertos (`FRONTEND_PORT`, `BACKEND_PORT`, `POSTGRES_EXPOSE_PORT`, `REDIS_EXPOSE_PORT`) en su `.env`.
<!-- example:end -->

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
docker compose restart worker             # tras cambiar tareas de Celery
docker compose up -d --build backend worker  # tras añadir dependencias Python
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
