// Metadatos de UI para herramientas: iconos, etiquetas de disparadores, estados de ejecución
// y formato de las propiedades que modifican.
import {
  Activity,
  AppWindow,
  Camera,
  FileDown,
  FolderSearch,
  History,
  Link2,
  Network,
  ScanSearch,
  ServerCog,
  ShieldAlert,
  Signpost,
  Wrench,
  type LucideIcon,
} from "lucide-react";

import { defangText, formatUtc } from "@/lib/utils";
import type { ToolRunStatus, ToolTrigger } from "@/types/tools";

/** Icono por herramienta (clave del catálogo en backend/app/tools). */
const TOOL_ICONS: Record<string, LucideIcon> = {
  whois: ScanSearch,
  subdomains: Network,
  dns: Signpost,
  hosting: ServerCog,
  web: Camera,
  liveness: Activity,
  dirbuster: FolderSearch,
  download: FileDown,
  platform: AppWindow,
  reputation: ShieldAlert,
  shortener: Link2,
  wayback: History,
};

export function toolIcon(key: string): LucideIcon {
  return TOOL_ICONS[key] ?? Wrench;
}

export const TRIGGER_LABELS: Record<ToolTrigger, string> = {
  manual: "Manual",
  on_create: "Al registrar",
  on_status_change: "Cambio de estado",
  scheduled: "Periódica",
};

export const RUN_STATUS_META: Record<ToolRunStatus, { label: string; className: string }> = {
  pending: { label: "En cola", className: "bg-warning/15 text-warning" },
  running: { label: "En curso", className: "bg-info/15 text-info" },
  success: { label: "Correcta", className: "bg-success/15 text-success" },
  failed: { label: "Fallida", className: "bg-destructive/15 text-destructive" },
};

export function isActiveRun(status: ToolRunStatus): boolean {
  return status === "pending" || status === "running";
}

/** Propiedades del activo que pueden modificar las herramientas. */
const FIELD_META: Record<string, { label: string; datetime?: boolean }> = {
  whois_created_at: { label: "Creación WHOIS", datetime: true },
  registrar: { label: "Registrador" },
  registrar_iana_id: { label: "IANA ID del registrador" },
  registrar_abuse_email: { label: "Email de abuso del registrador" },
  registrar_abuse_phone: { label: "Teléfono de abuso del registrador" },
  hosting: { label: "Hosting" },
  websites: { label: "Hosts con web" },
  // Cambios de una web concreta (herramienta «web»): «web.<host>».
  web: { label: "Web" },
  subdomain_count: { label: "Subdominios" },
  // El log guarda un resumen del diff («142 elementos · +3: a, b, c»), no la lista completa.
  subdomains: { label: "Listado de subdominios" },
  // Diccionario de listas: el log registra cada clave por separado («dns_records.MX»).
  dns_records: { label: "DNS" },
  registry_name: { label: "Registro del TLD" },
  registry_url: { label: "Web del registro del TLD" },
  liveness_state: { label: "En línea" },
  liveness_reason: { label: "Motivo de la comprobación de vida" },
  platform: { label: "Plataforma" },
  // Lista de servicios en los que aparece; el log guarda el resumen del diff por su `label`.
  reputation: { label: "Reputación" },
};

export function fieldLabel(field: string): string {
  const [base = field, key] = field.split(".", 2);
  const label = FIELD_META[base]?.label ?? base;
  return key ? `${label} · ${key}` : label;
}

/** Valor de una propiedad en el registro de cambios. Los vacíos (`null`) los pinta la UI aparte
 * como «VACÍO» (ver AssetChangeLog), así que aquí solo llegan valores. */
export function formatFieldValue(field: string, value: string): string {
  // Los valores pueden contener dominios, subdominios o URLs del activo: siempre defanged.
  return FIELD_META[field]?.datetime ? formatUtc(value) : defangText(value);
}

/** Etiquetas de las claves de `output` de las ejecuciones. */
const OUTPUT_LABELS: Record<string, string> = {
  domain: "Dominio consultado",
  registrar: "Registrador",
  created: "Creación",
  expires: "Expiración",
  updated: "Última actualización",
  status: "Estado del dominio",
  nameservers: "Nameservers",
  rdap_server: "Servidor RDAP",
  source: "Fuente",
  count: "Subdominios encontrados",
  certificates: "Certificados analizados",
  fallback_reason: "Motivo de usar la fuente de respaldo",
  partial: "Aviso",
  resolvers: "Resolvers consultados",
  registrar_iana_id: "IANA ID del registrador",
  registrar_abuse_email: "Email de abuso del registrador",
  registrar_abuse_phone: "Teléfono de abuso del registrador",
  ips: "IPs",
  cdn: "CDN",
  abuse: "Contactos de abuso",
  hosts_checked: "Hosts revisados",
  vps: "Salió por el VPS",
  with_web: "Con web",
  without_web: "Sin web",
  sensitive_forms: "Piden credenciales o datos de pago",
  kit_indicators: "Con indicadores de kit",
  // Rotación de user agents (Webs y capturas, ¿Sigue en línea?, captura de rutas)
  user_agents: "User agents probados",
  user_agent_variants: "Contenido distinto según el user agent",
  http_by_user_agent: "Respuesta por user agent",
  online_only_with: "En línea solo con",
  tls_sibling_domains: "Dominios hermanos en certificados TLS",
  note: "Nota",
  errors: "Errores",
  a: "A",
  aaaa: "AAAA",
  cname: "CNAME",
  mx: "MX",
  ns: "NS",
  txt: "TXT",
  soa: "SOA",
  caa: "CAA",
  registry: "Registro del TLD",
  error: "Error",
  // «¿Sigue en línea?»
  target: "Objetivo comprobado",
  dns: "DNS",
  dns_error: "Error de DNS",
  rdap_status: "Estado RDAP",
  rdap_error: "Error de RDAP",
  http: "HTTP",
  http_error: "Error de HTTP",
  state: "Resultado",
  reason: "Motivo",
  suggestion: "Cambio de estado sugerido",
  // dirbuster
  webs_scanned: "Webs recorridas",
  paths_checked: "Rutas probadas",
  routes_found: "Rutas encontradas",
  routes: "Rutas",
  admin_panels: "Posibles paneles",
  archives: "Archivos (.zip, .sql…)",
  captured_route: "Ruta capturada",
  // Webs y capturas en URLs
  url: "URL capturada",
  reachable: "Responde",
  final_url: "URL final",
  // Contenido descargable
  checked_url: "URL comprobada",
  platform: "Plataforma (enlace de descarga directa)",
  http_status: "Código HTTP",
  is_file: "Sirve un fichero",
  filename: "Nombre del fichero",
  kind: "Tipo (por su contenido)",
  mime: "Tipo MIME real",
  declared_type: "Tipo que declara el servidor",
  size: "Tamaño (bytes)",
  size_label: "Tamaño",
  macros: "Con macros",
  executable: "Ejecutable o script",
  zip_entries: "Ficheros dentro del archivo",
  zip_sample: "Contenido del archivo (muestra)",
  sha256: "SHA-256",
  sha1: "SHA-1",
  md5: "MD5",
  evidence: "Evidencia",
  // Detección de plataforma
  host: "Host",
  detected_platform: "Plataforma detectada",
  platform_source: "Fuente",
  matched_suffix: "Dominio reconocido",
  // Reputación
  listed_in: "Aparece en",
  sources: "Fuentes consultadas",
  // Expansión de acortadores
  is_shortener: "Es un acortador",
  shortener: "Acortador",
  destination: "Destino",
  destination_host: "Host del destino",
  hops: "Saltos",
  captured_at: "Captura usada",
  needs_capture: "Falta la captura",
  // Wayback Machine
  saved: "Guardada en archive.org",
  archived_url: "Copia guardada",
  archived_at: "Fecha de la copia",
  archived_status: "Código HTTP de la copia",
  first_archived_status: "Código HTTP de la primera copia",
  last_archived_status: "Código HTTP de la última copia",
  host_first_archived_status: "Código HTTP de la primera copia del host",
  host_last_archived_status: "Código HTTP de la última copia del host",
  save_error: "Error al guardar",
  save_note: "Aviso al guardar",
  first_archived: "Primer archivado",
  first_archived_url: "Primera copia",
  last_archived: "Último archivado",
  last_archived_url: "Última copia",
  host_first_archived: "Primer archivado del host",
  host_first_archived_url: "Primera copia del host",
  host_last_archived: "Último archivado del host",
  host_last_archived_url: "Última copia del host",
  // Subdominios
  skipped: "Omitido",
  truncated: "Aviso",
};

/** Qué hace cada herramienta con la rotación de user agents (Configuración → Herramientas). */
export const UA_ROTATION_HELP: Record<string, string> = {
  default: "Visita al objetivo con todos los user agents o solo con el principal.",
  web: "Activado, visita cada web con todos los user agents y guarda aparte la captura de los que ven un contenido distinto; desactivado, solo con el principal.",
  liveness:
    "Activado, prueba la web con cada user agent por orden hasta que alguno la ve en línea (basta con uno); desactivado, solo con el principal.",
  dirbuster:
    "Solo afecta a «Capturar» en las rutas descubiertas: con todos los user agents o solo con el principal. La búsqueda de rutas usa siempre uno.",
};

export function outputLabel(key: string): string {
  return OUTPUT_LABELS[key] ?? key;
}

/** «Cada 6 horas», «Cada día»… o «Cada N h» si no es una de las opciones de la configuración. */
export function scheduleLabel(hours: number): string {
  return SCHEDULE_OPTIONS.find((o) => o.hours === hours)?.label ?? `Cada ${hours} h`;
}

/** Periodicidades ofrecidas en la configuración (horas). */
export const SCHEDULE_OPTIONS: { hours: number | null; label: string }[] = [
  { hours: null, label: "Nunca" },
  { hours: 1, label: "Cada hora" },
  { hours: 6, label: "Cada 6 horas" },
  { hours: 12, label: "Cada 12 horas" },
  { hours: 24, label: "Cada día" },
  { hours: 24 * 7, label: "Cada semana" },
  { hours: 24 * 30, label: "Cada 30 días" },
];
