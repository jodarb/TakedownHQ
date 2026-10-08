#!/usr/bin/env bash
# Elimina la vista de ejemplo (Timeline Explorer: jobs + timeline) y deja el esqueleto limpio.
# Conserva: /api/v1/health, configuración, Celery, tema claro/oscuro, componentes UI y utilidades.
#
# Uso (desde la raíz del proyecto):  ./scripts/remove-example.sh
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if [[ ! -d frontend/src/sample ]]; then
  echo "El ejemplo ya no está presente. Nada que hacer."
  exit 0
fi

echo "→ Backend: eliminando modelos, esquemas, servicios, endpoints y migraciones del ejemplo"
rm -f \
  backend/app/models/job.py \
  backend/app/models/timeline_event.py \
  backend/app/schemas/job.py \
  backend/app/schemas/timeline.py \
  backend/app/services/job_service.py \
  backend/app/services/timeline_service.py \
  backend/app/services/sample_data.py \
  backend/app/api/v1/endpoints/jobs.py \
  backend/alembic/versions/0001_create_jobs.py \
  backend/alembic/versions/0002_create_timeline_events.py

cat > backend/app/models/__init__.py <<'EOF'
# Importar aquí todos los modelos para que Alembic los detecte (autogenerate).
from app.models.base import Base, TimestampMixin

__all__ = ["Base", "TimestampMixin"]
EOF

cat > backend/app/schemas/__init__.py <<'EOF'
from app.schemas.health import HealthResponse

__all__ = ["HealthResponse"]
EOF

cat > backend/app/api/v1/router.py <<'EOF'
from fastapi import APIRouter

from app.api.v1.endpoints import health

api_router = APIRouter()
api_router.include_router(health.router, prefix="/health", tags=["health"])
EOF

cat > backend/app/workers/tasks.py <<'EOF'
# Tareas Celery del proyecto. Ejemplo:
#
#   @celery_app.task(name="evidence.parse_mft")
#   def parse_mft(evidence_id: str) -> None:
#       asyncio.run(_parse_mft(uuid.UUID(evidence_id)))
#
# Ver workers/celery_app.py. Para acceder a la BD desde una tarea, crear un engine con
# NullPool dentro de asyncio.run() (las conexiones asyncpg no se comparten entre event loops).
from app.workers.celery_app import celery_app  # noqa: F401
EOF

echo "→ Frontend: eliminando src/sample y los tipos/servicios del ejemplo"
rm -rf frontend/src/sample
rm -f frontend/src/types/jobs.ts frontend/src/services/jobs.ts

cat > frontend/src/App.tsx <<'EOF'
// Punto de entrada de la UI. Cada herramienta define aquí su propio layout.
import { ThemeToggle } from "@/components/common/ThemeToggle";

export default function App() {
  return (
    <main className="flex h-dvh flex-col items-center justify-center gap-4">
      <h1 className="text-2xl font-semibold tracking-tight">Nuevo proyecto</h1>
      <p className="text-sm text-muted-foreground">Edita src/App.tsx para empezar.</p>
      <ThemeToggle />
    </main>
  );
}
EOF

echo "→ Docs: eliminando las secciones solo de plantilla de CLAUDE.md y README.md"
for doc in CLAUDE.md README.md; do
  # Bloques <!-- example:start --> … <!-- example:end --> y líneas del árbol que ya no existen
  perl -0pi -e 's/<!-- example:start.*?<!-- example:end -->\n\n?//gs' "$doc"
  perl -ni -e 'print unless /# Vista de ejemplo \(eliminable\)|^├── scripts\/$|remove-example\.sh/' "$doc"
done

echo "→ Eliminando este script (ya no es necesario)"
rm -f "$ROOT/scripts/remove-example.sh"
rmdir "$ROOT/scripts" 2>/dev/null || true

cat <<'EOF'

✔ Ejemplo eliminado. Siguientes pasos:
  1. Si la base de datos ya tenía las tablas del ejemplo:  docker compose down -v
  2. Define tus modelos en backend/app/models/ (e impórtalos en models/__init__.py)
  3. Genera la migración inicial:
       docker compose up -d
       docker compose exec backend alembic revision --autogenerate -m "initial schema"
       docker compose restart backend
  4. Renombra el proyecto en:
       - backend/app/core/config.py → project_name (o PROJECT_NAME en .env)
       - frontend/index.html → <title>
       - CLAUDE.md y README.md → título y descripción
  5. Si vas a tener varias herramientas en marcha a la vez, cambia los puertos en .env
     (FRONTEND_PORT, BACKEND_PORT, POSTGRES_EXPOSE_PORT, REDIS_EXPOSE_PORT)
EOF
