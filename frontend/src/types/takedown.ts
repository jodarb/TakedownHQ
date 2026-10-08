// Contratos de las vías de takedown. Mantener sincronizado con backend/app/schemas/takedown.py.
import type { AssetNature } from "./assets";

/** schemas/takedown.py → RouteKind */
export type RouteKind =
  | "registrar"
  | "registry"
  | "cdn"
  | "hosting"
  | "dns"
  | "mail"
  | "platform"
  | "domain"
  | "blocklist";

/** schemas/takedown.py → ChannelKind */
export type ChannelKind = "email" | "form" | "phone" | "web";

/** schemas/takedown.py → TakedownChannel */
export interface TakedownChannel {
  kind: ChannelKind;
  value: string;
  label: string;
  /** Canal preferido según el catálogo de proveedores. */
  preferred: boolean;
}

/** schemas/takedown.py → TakedownRoute */
export interface TakedownRoute {
  kind: RouteKind;
  /** 1 = la más recomendable; las complementarias (bloqueo) van al final. */
  priority: number;
  provider: string | null;
  /** Proveedor reconocido en el catálogo. */
  provider_id: string | null;
  reason: string;
  channels: TakedownChannel[];
  complementary: boolean;
  notes: string[];
  /** Vía heredada de otro activo (p. ej. el dominio de una URL). */
  via_asset_id: string | null;
  via_asset_value: string | null;
  /** Dominio que conviene registrar como activo (kind «domain»). */
  suggest_domain: string | null;
}

/** schemas/takedown.py → TakedownContext */
export interface TakedownContext {
  nature: AssetNature | null;
  /** La naturaleza no la fijó el analista: se deduce de la antigüedad del dominio. */
  nature_inferred: boolean;
  domain_age_days: number | null;
  recently_registered: boolean | null;
  resolves: boolean | null;
  behind_cdn: string[];
}

/** schemas/takedown.py → TakedownRoutes */
export interface TakedownRoutes {
  applicable: boolean;
  context: TakedownContext | null;
  routes: TakedownRoute[];
  /** Claves de herramientas que conviene ejecutar para completar las vías. */
  missing_tools: string[];
}
