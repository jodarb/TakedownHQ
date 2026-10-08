// Contratos de los IOCs. Mantener sincronizado con backend/app/schemas/ioc.py y models/ioc.py.
import type { AssetType } from "./assets";

/** models/ioc.py → IocType */
export type IocType =
  | "domain"
  | "url"
  | "ip"
  | "email"
  | "hash_sha256"
  | "telegram_bot"
  | "telegram_chat"
  | "webhook"
  | "wallet"
  | "phone"
  | "other";

/** models/ioc.py → Tlp (TLP 2.0) */
export type Tlp = "clear" | "green" | "amber" | "red";

/** models/ioc.py → Confidence */
export type Confidence = "low" | "medium" | "high";

/** schemas/ioc.py → IocCreate */
export interface IocCreate {
  type: IocType;
  value: string;
  tlp?: Tlp;
  confidence?: Confidence;
  tags?: string[];
  notes?: string | null;
  shareable?: boolean;
  asset_id?: string | null;
  /** Dónde se vio en el activo: «Hosting», «DNS · NS»… */
  context?: string | null;
}

/** schemas/ioc.py → IocUpdate (solo los campos enviados) */
export interface IocUpdate {
  tlp?: Tlp;
  confidence?: Confidence;
  tags?: string[];
  notes?: string | null;
  shareable?: boolean;
}

/** schemas/ioc.py → IocSightingRead */
export interface IocSighting {
  asset_id: string;
  asset_type: AssetType;
  asset_value: string;
  client_name: string | null;
  /** «manual» o la clave de la herramienta que lo encontró. */
  source: string;
  context: string | null;
  first_seen: string;
  last_seen: string;
}

/** schemas/ioc.py → IocRead. Timestamps en ISO 8601 (UTC). */
export interface Ioc {
  id: string;
  type: IocType;
  value: string;
  tlp: Tlp;
  confidence: Confidence;
  tags: string[];
  notes: string | null;
  shareable: boolean;
  first_seen: string;
  last_seen: string;
  created_at: string;
  updated_at: string;
  sightings: IocSighting[];
}

/** schemas/ioc.py → IocPage */
export interface IocPage {
  total: number;
  items: Ioc[];
}

export interface IocQuery {
  type?: IocType;
  tlp?: Tlp;
  shareable?: boolean;
  client_id?: string;
  asset_id?: string;
  q?: string;
  limit?: number;
  offset?: number;
}
