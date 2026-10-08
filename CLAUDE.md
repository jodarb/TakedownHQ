# AJBWebAppTemplate

Plantilla base desacoplada para herramientas web de ciberseguridad, análisis forense y CTI.

## Stack Tecnológico

- **Backend:** Python 3.12+, FastAPI, Pydantic v2, SQLAlchemy 2.0 (async), Alembic, Uvicorn.
- **Workers & Async Tasks:** Redis + Celery.
- **Base de Datos:** PostgreSQL 16+.
- **Frontend:** React 19 / TypeScript, Vite, Tailwind CSS v4, shadcn/ui, Lucide Icons.
- **Orquestación:** Docker Compose para entorno de desarrollo y servicios de soporte.

---

## Estructura del Repositorio

```text
AJBWebAppTemplate/
├── docker-compose.yml
├── .env.example
├── README.md
├── scripts/
│   └── remove-example.sh      # Elimina la vista de ejemplo (y se borra a sí mismo)
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   └── v1/
│   │   │       ├── endpoints/
│   │   │       └── router.py
│   │   ├── core/
│   │   │   ├── config.py
│   │   │   └── database.py
│   │   ├── models/            # Modelos ORM SQLAlchemy
│   │   ├── schemas/           # Esquemas de validación Pydantic
│   │   ├── services/          # Lógica de negocio (parseo, ingestión, etc.)
│   │   ├── workers/           # Tareas en segundo plano (Celery)
│   │   └── main.py
│   ├── alembic/
│   ├── Dockerfile
│   ├── requirements.in        # Dependencias directas (editar aquí)
│   └── requirements.txt       # Lock generado con uv pip compile (no editar a mano)
└── frontend/
    ├── src/
    │   ├── assets/
    │   ├── components/
    │   │   ├── ui/            # Componentes atómicos de shadcn/ui
    │   │   └── common/        # Componentes reutilizables sin layout rígido
    │   ├── hooks/
    │   ├── lib/
    │   │   └── utils.ts       # Reexporta cn() (paquete `cn`) y helpers como formatUtc()
    │   ├── sample/            # Vista de ejemplo (eliminable)
    │   ├── services/          # Clientes API (api.ts: request() + health)
    │   ├── types/             # Tipos TypeScript que reflejan los esquemas Pydantic
    │   ├── App.tsx
    │   ├── globals.css        # Tokens CSS, variables de color y fuentes
    │   └── main.tsx
    ├── Dockerfile
    ├── components.json        # Configuración de shadcn/ui
    ├── vite.config.ts         # Plugin de Tailwind v4, alias @/ y proxy /api
    └── package.json
```

---

## Directrices de Estilo Visual y Consistencia

Para garantizar una identidad visual uniforme entre distintas herramientas sin prefijar la estructura ni el layout:

1. **Tokens de Diseño:**
   - La paleta se define estrictamente mediante variables CSS en `frontend/src/globals.css` (modo oscuro por defecto, optimizado para entornos de análisis técnico y operaciones).
   - Tailwind v4: no existe `tailwind.config.ts`. Los tokens se exponen a Tailwind con `@theme inline` dentro de `globals.css`.
   - Colores semánticos para estados/severidad: `success`, `warning`, `info`, `destructive`.
   - Tipografía principal: sans-serif para UI (`Inter` o sistema) y monospace dedicada para hashes, logs, timestamps y rutas (`JetBrains Mono`).

2. **Componentes UI (shadcn/ui):**
   - Utilizar únicamente componentes atómicos en `src/components/ui`.
   - **Desacoplamiento estructural:** No hay layout global compartido (sidebars, headers, navegación). Cada herramienta define el suyo en `App.tsx` según su caso de uso (lienzos a pantalla completa para grafos, paneles divididos para triage o vistas modulares). Los componentes de `components/common/` no deben asumir un layout concreto.

3. **Formatos de Datos Técnicos:**
   - Fechas y timestamps siempre en formato UTC o ISO 8601 explícito.
   - Textos técnicos (rutas NTFS, valores de registro, hashes SHA256) deben usar clase `font-mono text-xs` o `text-sm`.

---

## Convenciones de Desarrollo

### Backend (FastAPI / Python)
- Rutas tipadas estrictamente mediante esquemas de entrada y salida de Pydantic.
- Operaciones asíncronas (`async def`) para llamadas a base de datos y endpoints I/O.
- Procesamiento intensivo de archivos (MFT, EVTX, volcados de memoria) delegado siempre a tareas en segundo plano (`backend/app/workers/`).
- Migraciones gestionadas siempre con Alembic; evitar creación directa de esquemas sin control de versiones. Todo modelo nuevo debe importarse en `models/__init__.py` para que `alembic revision --autogenerate` lo detecte.
- Dependencias: añadir en `requirements.in` y regenerar el lock con `uv pip compile requirements.in --python-version 3.12 -o requirements.txt`. Nunca editar `requirements.txt` a mano.

### Frontend (React / TypeScript)
- TypeScript en modo estricto (`strict: true`). Sin uso de `any`.
- Los tipos que reflejen contratos de la API deben mantenerse sincronizados con los esquemas Pydantic del backend.
- Para datasets masivos (ej. MFT parseadas), utilizar virtualización de filas (TanStack Virtual / Table).

---

## Piezas reutilizables

Se conservan al eliminar el ejemplo:

- `GET /api/v1/health`: estado de PostgreSQL y Redis.
- `hooks/useTheme.ts` + `components/common/ThemeToggle.tsx`: botón que alterna claro/oscuro (oscuro por defecto, persistido en `localStorage`, script anti-parpadeo en `index.html`).
- `components/common/StatusBadge.tsx`: badge de estado con los colores semánticos.
- `hooks/usePolling.ts`, `hooks/useDebouncedValue.ts`.
- `lib/utils.ts`: `cn`, `formatUtc`, `formatBytes`.

---

<!-- example:start — scripts/remove-example.sh elimina este bloque -->
## Ejemplo incluido (eliminable)

La plantilla trae una vista de ejemplo, **Timeline Explorer**, que recorre todo el stack y sirve de patrón:

- **Backend:** modelos `Job` y `TimelineEvent` (migraciones `0001`, `0002`), endpoints `/api/v1/jobs` y `/api/v1/jobs/{id}/events` (paginación, búsqueda `q`, filtro `source`).
- **Worker:** `jobs.run_example` (`workers/tasks.py`) ingiere ~25.000 eventos sintéticos (`services/sample_data.py`) por lotes.
- **Frontend:** `src/sample/` (paneles divididos, tabla virtualizada con scroll infinito), `types/jobs.ts` y `services/jobs.ts`. `App.tsx` solo monta `<SamplePage />`.

Para eliminarlo: `./scripts/remove-example.sh`. El script indica los pasos siguientes (migración inicial, etc.).

---
<!-- example:end -->

## Comandos Habituales

### Entorno Docker (Local completo)
```bash
# Iniciar servicios (FastAPI, React, Postgres, Redis, Celery)
docker compose up -d

# Ver logs del backend y workers
docker compose logs -f backend worker

# Tras añadir dependencias npm (el contenedor ejecuta npm install al arrancar)
docker compose restart frontend

# Tras crear migraciones nuevas (se aplican al arrancar el backend)
docker compose restart backend

# Tras cambiar tareas de Celery (el worker no recarga en caliente)
docker compose restart worker

# Tras añadir dependencias Python
docker compose up -d --build backend worker
```

### Backend (Desarrollo local sin contenedor de app)
```bash
# Requiere Postgres y Redis: docker compose up -d db redis
cp .env.example .env
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
# Nueva migración tras cambiar modelos:
#   alembic revision --autogenerate -m "descripción"
uvicorn app.main:app --reload --port 8000
# En otra terminal:
celery -A app.workers.celery_app worker --loglevel=info
```

### Frontend (Desarrollo local)
```bash
cd frontend
npm install
npm run dev
```

### Componentes UI
```bash
# Añadir nuevos componentes atómicos de shadcn al frontend
cd frontend
npx shadcn@latest add button card dialog table input dropdown-menu
```

> Los componentes de shadcn importan `cn` desde el paquete `cn` (oficial de shadcn, sustituye a clsx + tailwind-merge). En el código propio, importar desde `@/lib/utils`, que lo reexporta.