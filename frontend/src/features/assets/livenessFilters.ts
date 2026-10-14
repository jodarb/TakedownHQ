// Filtro de la lista de activos por el resultado de «¿Sigue en línea?» (liveness). Valores de
// LIVENESS_FILTERS en backend/app/services/asset_service.py.
import type { LivenessFilter } from "@/types/assets";

export const LIVENESS_FILTERS: { value: LivenessFilter; label: string }[] = [
  { value: "online", label: "En línea" },
  { value: "offline", label: "Fuera de línea" },
  { value: "unknown", label: "No se pudo comprobar" },
  { value: "unchecked", label: "Sin comprobar nunca" },
];

export const LIVENESS_FILTER_VALUES = LIVENESS_FILTERS.map((f) => f.value);
