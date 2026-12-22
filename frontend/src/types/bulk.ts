// Acciones en masa sobre activos. Mantener sincronizado con backend/app/schemas/bulk.py.
import type { AssetNature, AssetStatus } from "./assets";

/** schemas/bulk.py → BULK_MAX */
export const BULK_MAX = 2000;
/** schemas/bulk.py → BULK_NOTE_MAX */
export const BULK_NOTE_MAX = 2000;

/** schemas/bulk.py → BulkStatus */
export interface BulkStatus {
  ids: string[];
  status: AssetStatus;
  note: string | null;
}

/** schemas/bulk.py → BulkPatch. Solo se aplican los campos enviados; `note` se añade. */
export interface BulkPatch {
  ids: string[];
  client_id?: string | null;
  nature?: AssetNature | null;
  /** «No consume crédito». */
  credit_exempt?: boolean;
  note?: string;
}

/** schemas/bulk.py → BulkItem */
export interface BulkItem {
  id: string;
  value: string;
  detail: string;
}

/** schemas/bulk.py → BulkResult */
export interface BulkResult {
  applied: number;
  skipped: BulkItem[];
  failed: BulkItem[];
  missing: string[];
  /** Ejecuciones pendientes canceladas (al desactivar las periódicas). */
  cancelled_runs: number;
}
