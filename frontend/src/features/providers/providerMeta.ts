// Etiquetas del catálogo de proveedores. Valores de ProviderKind en backend/app/models/provider.py.
import type { ProviderKind, ProviderMatchRules } from "@/types/providers";
import type { ChannelKind } from "@/types/takedown";

export const PROVIDER_KIND_LABELS: Record<ProviderKind, string> = {
  registrar: "Registrador",
  registry: "Registro (TLD)",
  hosting: "Hosting",
  cdn: "CDN",
  dns: "DNS",
  mail: "Correo",
  platform: "Plataforma",
  blocklist: "Bloqueo",
};

export const PROVIDER_KINDS = Object.keys(PROVIDER_KIND_LABELS) as ProviderKind[];

export const CHANNEL_KIND_LABELS: Record<ChannelKind, string> = {
  form: "Formulario",
  email: "Email",
  phone: "Teléfono",
  web: "Web",
};

/** Reglas de reconocimiento, en el orden en que se muestran en el formulario. */
export const MATCH_RULE_FIELDS: {
  key: keyof ProviderMatchRules;
  label: string;
  placeholder: string;
  help: string;
}[] = [
  {
    key: "iana_ids",
    label: "IANA Registrar ID",
    placeholder: "p. ej. 1910",
    help: "Registradores: lo obtiene la herramienta WHOIS.",
  },
  {
    key: "asns",
    label: "ASN",
    placeholder: "p. ej. 13335",
    help: "Hosting y CDN: lo obtiene la herramienta Hosting.",
  },
  {
    key: "ns_suffixes",
    label: "Sufijos de nameservers",
    placeholder: "p. ej. ns.cloudflare.com",
    help: "Proveedores DNS: se comparan con los registros NS.",
  },
  {
    key: "mx_suffixes",
    label: "Sufijos de servidores de correo",
    placeholder: "p. ej. google.com",
    help: "Proveedores de correo: se comparan con los registros MX.",
  },
  {
    key: "host_suffixes",
    label: "Dominios del servicio",
    placeholder: "p. ej. drive.google.com",
    help: "Para URLs, perfiles y correos que estén en el servicio (incluye subdominios).",
  },
  {
    key: "platforms",
    label: "Nombres de plataforma",
    placeholder: "p. ej. instagram",
    help: "Se comparan con el campo «Plataforma» del activo (sin distinguir mayúsculas).",
  },
  {
    key: "tlds",
    label: "TLDs",
    placeholder: "p. ej. es",
    help: "Operadores de registro: TLDs que gestionan.",
  },
];

export const EMPTY_RULES: ProviderMatchRules = {
  iana_ids: [],
  asns: [],
  ns_suffixes: [],
  mx_suffixes: [],
  host_suffixes: [],
  platforms: [],
  tlds: [],
};

/** Resumen de una línea de las reglas de reconocimiento. */
export function rulesSummary(rules: ProviderMatchRules): string {
  const parts = [
    ...rules.iana_ids.map((v) => `IANA ${v}`),
    ...rules.asns.map((v) => `AS${v}`),
    ...rules.ns_suffixes.map((v) => `NS ${v}`),
    ...rules.mx_suffixes.map((v) => `MX ${v}`),
    ...rules.host_suffixes,
    ...rules.platforms.map((v) => `«${v}»`),
    ...rules.tlds.map((v) => `.${v}`),
  ];
  return parts.join(" · ");
}
