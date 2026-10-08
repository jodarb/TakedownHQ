# AJBWebAppTemplate

Plantilla base para herramientas web de ciberseguridad, análisis forense y CTI.

- **Backend:** FastAPI · Pydantic v2 · SQLAlchemy 2 (async) · Alembic · PostgreSQL 16
- **Tareas en segundo plano:** Celery + Redis
- **Frontend:** React 19 · TypeScript (strict) · Vite · Tailwind CSS v4 · shadcn/ui
- **Entorno:** Docker Compose

Incluye una vista de ejemplo (*Timeline Explorer*) que recorre todo el stack y se elimina con un script.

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

## Crear un proyecto nuevo

```bash
# 1. Copiar la plantilla con un historial git limpio
git clone ~/Code/AJBWebAppTemplate ~/Code/mi-herramienta
cd ~/Code/mi-herramienta
rm -rf .git && git init

# 2. Quitar la vista de ejemplo (opcional: puedes mantenerla como referencia al principio)
./scripts/remove-example.sh

# 3. Configurar y arrancar
cp .env.example .env
docker compose up -d --build
```

Después, renombra el proyecto en:

- `backend/app/core/config.py` → `project_name` (o la variable `PROJECT_NAME` en `.env`)
- `frontend/index.html` → `<title>`
- `CLAUDE.md` → título y descripción

El nombre del proyecto en Docker Compose se toma de la carpeta, así que cada proyecto tiene sus propios contenedores y volúmenes.

Tras eliminar el ejemplo, crea tus modelos en `backend/app/models/`, impórtalos en `models/__init__.py` y genera la migración inicial:

```bash
docker compose up -d
docker compose exec backend alembic revision --autogenerate -m "initial schema"
docker compose restart backend   # aplica la migración al arrancar
```

El mismo comando sirve para cada cambio posterior de modelos. `docker compose exec backend alembic check` confirma que modelos y migraciones están sincronizados.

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
