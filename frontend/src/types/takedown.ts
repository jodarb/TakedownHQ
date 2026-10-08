// Contratos de las vías de takedown. Mantener sincronizado con backend/app/schemas/takedown.py.
import type { AssetNature } from "./assets";
import type { ProviderCreate } from "./providers";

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

/** schemas/provider.py → ChannelKind */
export type ChannelKind = "email" | "form" | "phone" | "web";

/** schemas/takedown.py → TakedownChannel */
export interface TakedownChannel {
  kind: ChannelKind;
  value: string;
  label: string;
  /** Canal preferido según el catálogo de proveedores. */
  preferred: boolean;
  /** Enlace de referencia, no de denuncia (ficha del TLD en IANA, web del operador del registro). */
  informational: boolean;
}

/** schemas/takedown.py → TakedownRoute */
export interface TakedownRoute {
  kind: RouteKind;
  /** 1 = la más recomendable; las complementarias (bloqueo) van al final. */
  priority: number;
  /** Otros servicios del mismo proveedor fusionados en esta vía (p. ej. hosting que también da DNS). */
  also_kinds: RouteKind[];
  /** Con qué se identificó: claves de herramienta («whois», «dns», «hosting»…) o «catalog». */
  found_by: string[];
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
  /**
   * Proveedor descubierto que no está en el catálogo: datos para darlo de alta (nombre, tipo,
   * regla para reconocerlo y canales conocidos). Solo cuando `provider_id` es null.
   */
  suggest_provider: ProviderCreate | null;
  /** Proveedor del catálogo con nombre equivalente: se propone añadirle lo descubierto. */
  suggest_existing_provider_id: string | null;
  suggest_existing_provider: string | null;
}

/** schemas/takedown.py → TakedownContext */
export interface TakedownContext {
  /** La que fijó el analista; nunca se deduce (null = indeterminada). */
  nature: AssetNature | null;
  domain_age_days: number | null;
  recently_registered: boolean | null;
  resolves: boolean | null;
  behind_cdn: string[];
}

/** schemas/takedown.py → TakedownRoutes */
export interface TakedownRoutes {
  applicable: boolean;
  context: TakedownContext | null;
  /** Solo las vías con al menos un canal de reporte del proveedor (catálogo o herramientas). */
  routes: TakedownRoute[];
  /** Proveedores identificados sin canal de reporte: no se proponen, solo se pueden catalogar. */
  without_channel: TakedownRoute[];
  /** Claves de herramientas que conviene ejecutar para completar las vías. */
  missing_tools: string[];
}
