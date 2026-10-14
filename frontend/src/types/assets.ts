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

/** models/asset.py → AssetNature. Nula = sin determinar. */
export type AssetNature = "malicious_registration" | "compromised" | "platform_abuse";

/** schemas/asset.py → AssetUpdate: campos comunes al alta. */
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
  /** Solo para dominios. */
  registrar: string | null;
  nature: AssetNature | null;
}

/** schemas/asset.py → AssetCreate */
export interface AssetCreate extends AssetUpdate {
  status: AssetStatus;
}

/** schemas/asset.py → AssetPatch: lo único editable tras el alta (solo los campos enviados). */
export interface AssetPatch {
  client_id?: string | null;
  nature?: AssetNature | null;
  notes?: string | null;
  /** ISO 8601 (UTC). */
  detected_at?: string | null;
}

/** schemas/asset.py → AssetStatusUpdate */
export interface AssetStatusUpdate {
  status: AssetStatus;
  note: string | null;
}

/** schemas/asset.py → AssetStatusChangeRead: entrada del historial del activo, según `field`. */
interface AssetHistoryBase {
  id: string;
  note: string | null;
  changed_at: string;
}

/** Cambio de estado. `from_status` nulo en el alta. */
export interface AssetStatusChange extends AssetHistoryBase {
  field: "status";
  from_status: AssetStatus | null;
  to_status: AssetStatus;
}

/**
 * Cambio de cliente (nombre que tenía en ese momento) o de naturaleza (valor de AssetNature).
 * Nulo = sin cliente / sin determinar.
 */
export interface AssetValueChange extends AssetHistoryBase {
  field: "client" | "nature";
  from_value: string | null;
  to_value: string | null;
}

export type AssetHistoryEntry = AssetStatusChange | AssetValueChange;

/** schemas/asset.py → AssetRead. Timestamps en ISO 8601 (UTC). */
export interface AssetRead {
  id: string;
  type: AssetType;
  value: string;
  platform: string | null;
  notes: string | null;
  client: ClientRef | null;
  nature: AssetNature | null;
  status: AssetStatus;
  status_changed_at: string;
  detected_at: string | null;
  whois_created_at: string | null;
  registrar: string | null;
  registrar_iana_id: string | null;
  registrar_abuse_email: string | null;
  registrar_abuse_phone: string | null;
  /** Solo para dominios; operador del registro del TLD (WHOIS, vía IANA). Sin contacto de abuso. */
  registry_name: string | null;
  registry_url: string | null;
  /** Solo para dominios; lo rellena la herramienta «subdomains». */
  subdomain_count: number | null;
  /** Solo para dominios; herramienta «dns». Tipo → valores. `{}` = no resuelve. */
  dns_records: Record<string, string[]> | null;
  /** Solo para dominios; herramienta «hosting». `[]` = sin IPs. */
  hosting: HostingEntry[] | null;
  /** Solo para dominios; herramienta «web»: hosts con web en la última ejecución. */
  websites: string[] | null;
  /** Herramienta «¿Sigue en línea?» (liveness): estado, motivo y hora de la comprobación. */
  liveness_state: LivenessState | null;
  liveness_reason: string | null;
  liveness_checked_at: string | null;
  /** Cambio de estado que sugiere la comprobación de vida (el analista lo confirma). */
  status_suggestion: AssetStatus | null;
  created_at: string;
  updated_at: string;
}

/** models/asset.py → Liveness */
export type LivenessState = "online" | "offline" | "unknown";

/** Filtro de la lista: un estado de vida o «unchecked» (nunca comprobado). */
export type LivenessFilter = LivenessState | "unchecked";

/** schemas/asset.py → HostingEntry: una IP del dominio. */
export interface HostingEntry {
  ip: string;
  asn: number | null;
  as_name: string | null;
  network: string | null;
  org: string | null;
  country: string | null;
  cidr: string | null;
  abuse_email: string | null;
  rir: string | null;
  cdn: string | null;
  label: string | null;
}

/** schemas/asset.py → AssetSubdomains */
export interface AssetSubdomains {
  count: number | null;
  items: string[];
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
  liveness?: LivenessFilter;
  limit?: number;
  offset?: number;
}
