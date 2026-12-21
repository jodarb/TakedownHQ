// Contratos de las evidencias. Mantener sincronizado con backend/app/schemas/evidence.py.

/** Máximos de título y nota (EVIDENCE_TITLE_MAX / EVIDENCE_NOTE_MAX en el backend). */
export const EVIDENCE_TITLE_MAX = 200;
export const EVIDENCE_NOTE_MAX = 2000;

/** schemas/evidence.py → EvidenceRead. Timestamps en ISO 8601 (UTC). */
export interface Evidence {
  id: string;
  /** Caso al que está anexada; `null` = del activo (p. ej. las que guarda una herramienta). */
  case_id: string | null;
  title: string;
  note: string | null;
  /** Nombre original del fichero (solo para mostrar y descargar). */
  filename: string;
  content_type: string;
  size: number;
  sha256: string;
  uploaded_at: string;
  /** Herramienta que lo guardó (p. ej. «download»); `null` si lo subió el analista. */
  tool_key: string | null;
  /** Usuario que la subió (nombre en ese momento). */
  actor_name: string | null;
  /** Ruta de la API que descarga el fichero (siempre como adjunto). */
  download_url: string;
}
