// Contratos de la API del ejemplo (jobs + timeline). Mantener sincronizado con
// backend/app/schemas/job.py y backend/app/schemas/timeline.py.

/** models/job.py → JobStatus */
export type JobStatus = "pending" | "running" | "success" | "failed";

/** schemas/job.py → JobCreate */
export interface JobCreate {
  name: string;
}

/** schemas/job.py → JobRead. Timestamps en ISO 8601 (UTC). */
export interface JobRead {
  id: string;
  name: string;
  status: JobStatus;
  result: string | null;
  event_count: number;
  created_at: string;
  updated_at: string;
}

/** schemas/timeline.py → EventSource */
export type EventSource = "MFT" | "EVTX" | "Prefetch" | "Registry";

/** schemas/timeline.py → TimelineEventRead. `timestamp` en ISO 8601 (UTC). */
export interface TimelineEvent {
  id: number;
  timestamp: string;
  source: EventSource;
  action: string;
  artifact: string;
  size: number | null;
  sha256: string | null;
}

/** schemas/timeline.py → TimelineEventPage */
export interface TimelineEventPage {
  total: number;
  items: TimelineEvent[];
}

/** Parámetros de GET /jobs/{id}/events */
export interface TimelineQuery {
  q?: string;
  source?: EventSource;
  limit?: number;
  offset?: number;
}
