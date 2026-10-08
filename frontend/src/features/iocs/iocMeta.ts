// Etiquetas y estilos de los IOCs para la UI. Valores de backend/app/models/ioc.py.
import type { Confidence, IocType, Tlp } from "@/types/iocs";

export const IOC_TYPE_LABELS: Record<IocType, string> = {
  domain: "Dominio",
  url: "URL",
  ip: "IP",
  email: "Correo",
  hash_sha256: "Hash SHA-256",
  telegram_bot: "Bot de Telegram",
  telegram_chat: "Chat de Telegram",
  webhook: "Webhook",
  wallet: "Cartera cripto",
  phone: "Teléfono",
  other: "Otro",
};

export const IOC_TYPES = Object.keys(IOC_TYPE_LABELS) as IocType[];

/** Tipos cuyo valor se muestra defanged (nunca como enlace). */
export const IOC_DEFANG_TYPES = new Set<IocType>(["domain", "url", "ip", "email", "webhook"]);

/** TLP 2.0: etiqueta y colores oficiales aproximados con los tokens del tema. */
export const TLP_META: Record<Tlp, { label: string; className: string; description: string }> = {
  clear: {
    label: "TLP:CLEAR",
    className: "border-border bg-background text-foreground",
    description: "Sin restricciones de difusión",
  },
  green: {
    label: "TLP:GREEN",
    className: "border-transparent bg-success/20 text-success",
    description: "Comunidad: se puede compartir con organizaciones del sector",
  },
  amber: {
    label: "TLP:AMBER",
    className: "border-transparent bg-warning/20 text-warning",
    description: "Limitado: solo a quien lo necesite en su organización y clientes",
  },
  red: {
    label: "TLP:RED",
    className: "border-transparent bg-destructive/20 text-destructive",
    description: "Solo para los destinatarios: no se comparte",
  },
};

export const TLPS = Object.keys(TLP_META) as Tlp[];

export const CONFIDENCE_LABELS: Record<Confidence, string> = {
  low: "Baja",
  medium: "Media",
  high: "Alta",
};

export const CONFIDENCES = Object.keys(CONFIDENCE_LABELS) as Confidence[];

/** Clave para saber si un valor ya está marcado (mismo criterio que la normalización básica). */
export function iocKey(type: IocType, value: string): string {
  const v = value.trim().replace(/\.$/, "");
  return `${type}|${type === "domain" || type === "email" ? v.toLowerCase() : v}`;
}
