// Contratos comunes de la API. Mantener sincronizado con backend/app/schemas/.

/** schemas/health.py → ComponentStatus */
export type ComponentStatus = "ok" | "error";

/** schemas/health.py → HealthResponse */
export interface HealthResponse {
  status: ComponentStatus;
  database: ComponentStatus;
  redis: ComponentStatus;
}
