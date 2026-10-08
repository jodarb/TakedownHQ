// Contratos de la API de activos. Mantener sincronizado con backend/app/schemas/asset.py
// y backend/app/models/asset.py.
import type { ClientRef } from "./clients";

/** models/asset.py → AssetType */
export type AssetType =
  | "domain"
  | "url"
  | "ip"
  | "social_profile"
  | "social_post"
  | "mobile_app"
  | "email"
  | "phone"
  | "marketplace_listing"
  | "other";

/** models/asset.py → AssetStatus */
export type AssetStatus =
  | "detected"
  | "confirmed"
  | "requested"
  | "taken_down"
  | "rejected"
  | "reactivated"
  | "discarded";

/** schemas/asset.py → AssetUpdate (edición completa con PUT; el estado va aparte). */
export interface AssetUpdate {
  type: AssetType;
  value: string;
  platform: string | null;
  client_id: string | null;
  notes: string | null;
  /** ISO 8601 con zona horaria (UTC). */
  detected_at: string | null;
  /** ISO 8601 con zona horaria (UTC). Solo para dominios. */
  whois_created_at: string | null;
}

/** schemas/asset.py → AssetCreate */
export interface AssetCreate extends AssetUpdate {
  status: AssetStatus;
}

/** schemas/asset.py → AssetStatusUpdate */
export interface AssetStatusUpdate {
  status: AssetStatus;
  note: string | null;
}

/** schemas/asset.py → AssetStatusChangeRead. `from_status` nulo en el alta. */
export interface AssetStatusChange {
  id: string;
  from_status: AssetStatus | null;
  to_status: AssetStatus;
  note: string | null;
  changed_at: string;
}

/** schemas/asset.py → AssetRead. Timestamps en ISO 8601 (UTC). */
export interface AssetRead {
  id: string;
  type: AssetType;
  value: string;
  platform: string | null;
  notes: string | null;
  client: ClientRef | null;
  status: AssetStatus;
  status_changed_at: string;
  detected_at: string | null;
  whois_created_at: string | null;
  created_at: string;
  updated_at: string;
}

/** schemas/asset.py → AssetPage */
export interface AssetPage {
  total: number;
  items: AssetRead[];
}

/** Parámetros de GET /assets */
export interface AssetQuery {
  client_id?: string;
  /** Solo activos sin cliente (ignora `client_id`). */
  unassigned?: boolean;
  type?: AssetType;
  status?: AssetStatus;
  q?: string;
  limit?: number;
  offset?: number;
}
