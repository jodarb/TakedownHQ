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

/**
 * Añade a un proveedor lo descubierto en una vía de takedown: tipos, reglas y canales que no
 * tenga. Conserva su nombre, notas, estado y tipos de activo.
 */
export function mergeProvider(base: ProviderCreate, found: ProviderCreate): ProviderCreate {
  const union = <T>(a: T[], b: T[]) => [...a, ...b.filter((v) => !a.includes(v))];
  const rules = { ...base.match_rules };
  for (const key of Object.keys(rules) as (keyof ProviderMatchRules)[]) {
    (rules[key] as (string | number)[]) = union<string | number>(
      base.match_rules[key],
      found.match_rules[key],
    );
  }
  const known = new Set(base.channels.map((c) => c.value.toLowerCase()));
  return {
    ...base,
    kinds: union(base.kinds, found.kinds),
    match_rules: rules,
    channels: [
      ...base.channels,
      ...found.channels.filter((c) => !known.has(c.value.toLowerCase())),
    ],
  };
}

/** schemas/provider.py → ProviderRead */
export interface ProviderRead extends ProviderCreate {
  id: string;
  created_at: string;
  updated_at: string;
}
