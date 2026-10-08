// Catálogo de tipos de activo para la UI. Los valores deben coincidir con
// AssetType en backend/app/models/asset.py.
import {
  AtSign,
  Globe,
  Link,
  MessageSquareText,
  Phone,
  Server,
  ShoppingBag,
  Smartphone,
  Tag,
  UserRound,
  type LucideIcon,
} from "lucide-react";

import type { AssetType } from "@/types/assets";

interface AssetTypeMeta {
  label: string;
  icon: LucideIcon;
  placeholder: string;
  /** Mostrar el valor defanged (hxxps://ejemplo[.]com) en la UI. */
  defang: boolean;
  /** Sugerencias para el campo plataforma. `null` = el tipo no usa plataforma. */
  platforms: string[] | null;
}

const SOCIAL = ["Instagram", "Facebook", "X", "TikTok", "LinkedIn", "YouTube", "Telegram", "Threads"];

export const ASSET_TYPE_META: Record<AssetType, AssetTypeMeta> = {
  domain: {
    label: "Dominio",
    icon: Globe,
    placeholder: "ejemplo-falso.com",
    defang: true,
    platforms: null,
  },
  url: {
    label: "URL",
    icon: Link,
    placeholder: "https://ejemplo-falso.com/login",
    defang: true,
    platforms: null,
  },
  ip: {
    label: "Dirección IP",
    icon: Server,
    placeholder: "203.0.113.10",
    defang: true,
    platforms: null,
  },
  social_profile: {
    label: "Perfil de RRSS",
    icon: UserRound,
    placeholder: "https://instagram.com/perfil_falso o @perfil_falso",
    defang: false,
    platforms: SOCIAL,
  },
  social_post: {
    label: "Publicación de RRSS",
    icon: MessageSquareText,
    placeholder: "https://x.com/usuario/status/123…",
    defang: false,
    platforms: SOCIAL,
  },
  mobile_app: {
    label: "App móvil",
    icon: Smartphone,
    placeholder: "com.ejemplo.falsa o URL de la ficha",
    defang: false,
    platforms: ["Google Play", "App Store", "APK (fuera de tiendas)"],
  },
  email: {
    label: "Correo electrónico",
    icon: AtSign,
    placeholder: "soporte@ejemplo-falso.com",
    defang: true,
    platforms: null,
  },
  phone: {
    label: "Teléfono / mensajería",
    icon: Phone,
    placeholder: "+34600123456",
    defang: false,
    platforms: ["WhatsApp", "Telegram", "Signal", "SMS", "Llamada"],
  },
  marketplace_listing: {
    label: "Anuncio en marketplace",
    icon: ShoppingBag,
    placeholder: "https://es.wallapop.com/item/…",
    defang: false,
    platforms: ["Wallapop", "Amazon", "eBay", "Vinted", "Milanuncios", "Facebook Marketplace"],
  },
  other: {
    label: "Otro",
    icon: Tag,
    placeholder: "Identificador del objeto",
    defang: false,
    platforms: [],
  },
};

/**
 * Tipos que se pueden dar de alta y filtrar (ENABLED_ASSET_TYPES en backend/app/models/asset.py).
 * El resto conservan su entrada en ASSET_TYPE_META, ocultos hasta habilitarlos uno a uno.
 */
export const ASSET_TYPES: AssetType[] = ["domain", "url"];
