// Contratos de la API de clientes. Mantener sincronizado con backend/app/schemas/client.py.
import type { ClientCreditStatus } from "./credits";

/** schemas/client.py → ClientCreate */
export interface ClientCreate {
  name: string;
  notes: string | null;
}

/** schemas/client.py → ClientRef */
export interface ClientRef {
  id: string;
  name: string;
}

/** schemas/client.py → ClientRead. Timestamps en ISO 8601 (UTC). */
export interface ClientRead {
  id: string;
  name: string;
  notes: string | null;
  /** Dominios oficiales de la marca: de ellos salen los dominios parecidos vigilados. */
  official_domains: string[];
  asset_count: number;
  /** Créditos y consumo; `null` si no tiene o la opción general está desactivada. */
  credits: ClientCreditStatus | null;
  created_at: string;
  updated_at: string;
}

/** schemas/variant.py → WatchedVariantRead: un dominio parecido a uno oficial. */
export interface WatchedVariant {
  id: string;
  base_domain: string;
  variant: string;
  fuzzer: string;
  /** Forma Unicode de un IDN (homoglifos); `null` si es ASCII. */
  unicode: string | null;
  registered: boolean;
  resolves: boolean;
  has_mx: boolean;
  ips: string[];
  ns: string[];
  mx: string[];
  whois_created_at: string | null;
  registrar: string | null;
  first_seen_at: string;
  registered_at: string | null;
  last_checked_at: string | null;
  changed_at: string | null;
  change_summary: string | null;
  /** Activo de tipo dominio del mismo cliente que ya la registra. */
  asset_id: string | null;
}

export type VariantScanStatus = "pending" | "running" | "success" | "failed";

/** schemas/variant.py → VariantScanRead */
export interface VariantScan {
  id: string;
  status: VariantScanStatus;
  summary: {
    generated: number;
    checked: number;
    failed: number;
    registered: number;
    new_registered: number;
    changed: number;
  } | null;
  error: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  actor_name: string | null;
}

/** schemas/variant.py → VariantPage */
export interface VariantPage {
  total: number;
  counts: { total: number; registered: number; resolves: number; has_mx: number };
  items: WatchedVariant[];
  scan: VariantScan | null;
}
