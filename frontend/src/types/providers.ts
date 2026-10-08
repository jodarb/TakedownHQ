// Contratos del catálogo de proveedores. Mantener sincronizado con backend/app/schemas/provider.py
// y backend/app/models/provider.py.
import type { AssetType } from "./assets";
import type { ChannelKind } from "./takedown";

/** models/provider.py → ProviderKind */
export type ProviderKind =
  | "registrar"
  | "registry"
  | "hosting"
  | "cdn"
  | "dns"
  | "mail"
  | "platform"
  | "blocklist";

/** schemas/provider.py → ProviderChannel */
export interface ProviderChannel {
  kind: ChannelKind;
  value: string;
  label: string;
  preferred: boolean;
}

/** schemas/provider.py → ProviderMatchRules */
export interface ProviderMatchRules {
  iana_ids: string[];
  asns: number[];
  ns_suffixes: string[];
  mx_suffixes: string[];
  host_suffixes: string[];
  platforms: string[];
  tlds: string[];
}

/** schemas/provider.py → ProviderCreate */
export interface ProviderCreate {
  name: string;
  kinds: ProviderKind[];
  /** Vacío = aplica a todos los tipos de activo. */
  asset_types: AssetType[];
  match_rules: ProviderMatchRules;
  channels: ProviderChannel[];
  notes: string | null;
  active: boolean;
}

/** schemas/provider.py → ProviderRead */
export interface ProviderRead extends ProviderCreate {
  id: string;
  created_at: string;
  updated_at: string;
}
