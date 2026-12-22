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
  /** ISO 8601 (UTC). Se rellena sola con el primer caso si está vacía. */
  requested_at?: string | null;
  /** Texto libre (máx. 500). */
  ticket?: string | null;
  /** ISO 8601 (UTC). Se rellena sola al pasar a «Retirado» si está vacía. */
  taken_down_at?: string | null;
  /** «No consume crédito». */
  credit_exempt?: boolean;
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
  /** Usuario que lo hizo (nombre en ese momento); `null` si fue una herramienta o es anterior a
   *  los usuarios. */
  actor_name: string | null;
}

/** Cambio de estado. `from_status` nulo en el alta. */
export interface AssetStatusChange extends AssetHistoryBase {
  field: "status";
  from_status: AssetStatus | null;
  to_status: AssetStatus;
}

/**
 * Cambio de cliente (nombre que tenía en ese momento), de naturaleza (valor de AssetNature) o de
 * «No consume crédito» (`counts` / `exempt`). Nulo = sin cliente / sin determinar.
 */
export interface AssetValueChange extends AssetHistoryBase {
  field: "client" | "nature" | "credit";
  from_value: string | null;
  to_value: string | null;
}

export type AssetHistoryEntry = AssetStatusChange | AssetValueChange;

/** schemas/asset.py → AssetRead. Timestamps en ISO 8601 (UTC). */
/** models/schedule.py → ScheduleSource / ScheduleStop */
export type ScheduleSource = "trigger" | "asset";
export type ScheduleStop = "manual" | "closure" | "inactivity";

/** schemas/schedule.py → AssetToolScheduleRead */
export interface AssetToolSchedule {
  tool_key: string;
  /** trigger: la arrancó un disparador · asset: fijada en el activo (prioridad). */
  source: ScheduleSource;
  /** Disparador que la arrancó: "create" o el estado (p. ej. "requested"). */
  trigger: string | null;
  /** Nulo con `source = asset`: desactivada en este activo. */
  interval_hours: number | null;
  next_run_at: string | null;
  started_at: string | null;
  /** Permiso dado al arrancarla para salir por la IP del servidor. */
  allow_direct: boolean;
  stopped_at: string | null;
  stopped_reason: ScheduleStop | null;
  active: boolean;
}

/** schemas/schedule.py → AssetScheduleUpdate */
export interface AssetScheduleUpdate {
  mode: "inherit" | "interval" | "off";
  interval_hours?: number | null;
}

/** Un servicio en el que ya aparece el activo (herramienta «reputation»). */
export interface ReputationListing {
  source: string;
  name: string;
  verdict: string | null;
  /** Desde cuándo (ISO, UTC), si el servicio lo dice. */
  since: string | null;
  link: string | null;
  label: string;
  /** Motores de VirusTotal que lo marcan. */
  engines?: string[];
}

export interface AssetRead {
  id: string;
  /** ID visible e incremental (#1, #2…). Lo genera la BD y no cambia nunca. */
  number: number;
  type: AssetType;
  value: string;
  platform: string | null;
  notes: string | null;
  client: ClientRef | null;
  nature: AssetNature | null;
  status: AssetStatus;
  status_changed_at: string;
  detected_at: string | null;
  /** Solicitud de retirada: a mano o la hora del primer caso. */
  requested_at: string | null;
  /** Referencia del ticket, texto libre. */
  ticket: string | null;
  /** Retirada: a mano o la hora del (primer) paso a «Retirado». */
  taken_down_at: string | null;
  /** «No consume crédito»: no gasta un crédito del cliente. */
  credit_exempt: boolean;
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
  /** Herramienta «reputation»: servicios en los que ya aparece como malicioso. `[]` = en
   * ninguno de los consultados; `null` = sin comprobar. */
  reputation: ReputationListing[] | null;
  /** Herramienta «¿Sigue en línea?» (liveness): estado, motivo y hora de la comprobación. */
  liveness_state: LivenessState | null;
  liveness_reason: string | null;
  liveness_checked_at: string | null;
  /** Periódicas de herramientas en este activo (en marcha, apagadas o fijadas en el activo). */
  schedules: AssetToolSchedule[];
  /** Cambio de estado que sugiere una regla del ciclo de vida (el analista lo confirma). */
  status_suggestion: AssetStatus | null;
  status_suggestion_reason: string | null;
  /** Nombre de la regla cuando hizo la sugerencia. */
  status_suggestion_rule: string | null;
  status_suggestion_at: string | null;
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

/** schemas/asset.py → DomainCandidate */
export interface DomainCandidate {
  value: string;
  /** Es el dominio registrado (google.com), no un subdominio (drive.google.com). */
  registrable: boolean;
  /** Activo de tipo dominio que ya lo registra, si existe. */
  asset_id: string | null;
}

/** schemas/asset.py → AssetDomainLink */
export interface AssetDomainLink {
  host: string | null;
  /** Del más específico al más general; vacío si el host es una IP. */
  items: DomainCandidate[];
}

/** schemas/asset.py → WebUrlAsset: web del activo (URL visitada) ya registrada como activo URL. */
export interface WebUrlAsset {
  url: string;
  asset_id: string;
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
/** Columnas por las que se puede ordenar la lista (asset_service.SORT_COLUMNS). */
export type AssetSort =
  | "number"
  | "type"
  | "value"
  | "status"
  | "liveness"
  | "platform"
  | "client"
  | "ticket"
  | "detected_at"
  | "requested_at"
  | "taken_down_at"
  | "whois_created_at"
  | "created_at";
export type SortOrder = "asc" | "desc";

export interface AssetQuery {
  client_id?: string;
  /** Solo activos sin cliente (ignora `client_id`). */
  unassigned?: boolean;
  type?: AssetType;
  /** En cualquiera de estos estados (vacío o sin indicar, todos). */
  status?: AssetStatus[];
  q?: string;
  liveness?: LivenessFilter;
  /** Por defecto, `created_at` descendente (los más recientes primero). */
  sort?: AssetSort;
  order?: SortOrder;
  limit?: number;
  offset?: number;
}
