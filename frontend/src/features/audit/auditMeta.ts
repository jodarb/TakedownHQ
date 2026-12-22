// Etiquetas y opciones de la página Auditoría (/audit).
import type { AuditCategory } from "@/types/auth";

/** Etiqueta de cada acción (nombre del endpoint en el backend); las que no estén, tal cual. */
export const ACTION_LABELS: Record<string, string> = {
  login: "Inicio de sesión",
  logout: "Cierre de sesión",
  change_password: "Cambio de su contraseña",
  create_user: "Alta de usuario",
  update_user: "Edición de usuario",
  reset_user_password: "Contraseña temporal de usuario",
  create_asset: "Alta de activo",
  patch_asset: "Edición de activo",
  change_asset_status: "Cambio de estado",
  run_asset_tool: "Ejecución de herramienta",
  set_asset_schedule: "Periodicidad en un activo",
  stop_asset_schedules: "Apagar periódicas",
  resume_asset_schedules: "Reanudar periódicas",
  upload_asset_evidence: "Subida de evidencia",
  open_asset_case: "Apertura de caso",
  update_asset_case: "Edición de caso",
  parse_case_email: "Lectura de correo enviado",
  add_case_event: "Respuesta o nota en un caso",
  attach_case_evidence: "Evidencias anexadas a un caso",
  delete_asset_case: "Borrado de caso (pendiente de enviar)",
  download_evidence: "Descarga de evidencia",
  accept_ioc_suggestions: "Aceptar IOCs propuestos",
  bulk_status: "Cambio de estado en masa",
  bulk_patch: "Edición en masa",
  bulk_periodic: "Periódicas en masa",
  bulk_evidence: "Evidencia en masa",
  bulk_delete: "Eliminación de activos",
  create_client: "Alta de cliente",
  update_client: "Edición de cliente",
  set_official_domains: "Dominios oficiales del cliente",
  scan_variants: "Comprobación de dominios parecidos",
  delete_client: "Eliminación de cliente",
  mark_ioc: "Marcar IOC",
  update_ioc: "Edición de IOC",
  delete_ioc: "Eliminación de IOC",
  unmark_ioc: "Desmarcar IOC",
  export_iocs: "Exportación de IOCs",
  create_provider: "Alta de proveedor",
  update_provider: "Edición de proveedor",
  delete_provider: "Eliminación de proveedor",
  put_settings: "Configuración general",
  put_credit_settings: "Configuración de créditos",
  apply_credit_defaults: "Créditos aplicados a todos los clientes",
  put_client_credits: "Créditos de un cliente",
  delete_client_credits: "Créditos quitados a un cliente",
  update_tool_config: "Configuración de herramienta",
  put_tool_wordlist: "Diccionario de herramienta",
  put_tool_api_keys: "Claves de API de herramienta",
  put_vps: "Configuración del VPS",
  delete_vps: "Borrado del VPS",
  test_vps: "Prueba del VPS",
  add_legit_domain: "Alta de dominio legítimo",
  remove_legit_domain: "Baja de dominio legítimo",
  create_lifecycle_rule: "Alta de regla del ciclo de vida",
  update_lifecycle_rule: "Cambio de regla del ciclo de vida",
  reorder_lifecycle_rules: "Orden de las reglas del ciclo de vida",
  delete_lifecycle_rule: "Baja de regla del ciclo de vida",
  export_access_log: "Exportación del registro de acceso",
  download_audit_log: "Descarga de registros",
};


export function actionLabel(action: string): string {
  return ACTION_LABELS[action] ?? action;
}

/** Pestañas de la página: los tres registros de auditoría y el de acceso. */
export type AuditTab = "actividad" | "admin" | "usuarios" | "acceso";
export const AUDIT_TABS: AuditTab[] = ["actividad", "admin", "usuarios", "acceso"];

export const TAB_CATEGORY: Record<Exclude<AuditTab, "acceso">, AuditCategory> = {
  actividad: "activity",
  admin: "admin",
  usuarios: "users",
};

export const TAB_META: Record<AuditTab, { label: string; description: string }> = {
  actividad: {
    label: "Actividad",
    description:
      "Lo que se hace con los datos: altas y cambios de activos, ejecuciones de herramientas, casos y solicitudes, IOCs, evidencias, acciones en masa, exportaciones y descargas.",
  },
  admin: {
    label: "Administración",
    description:
      "Cambios de configuración: general, herramientas y diccionarios, VPS de salida, dominios legítimos, catálogo de proveedores y clientes.",
  },
  usuarios: {
    label: "Usuarios",
    description:
      "Altas y cambios de usuarios, contraseñas y autenticación: inicios de sesión (también los fallidos) y cierres.",
  },
  acceso: {
    label: "Acceso",
    description:
      "Cada petición a la API, como el access.log de Apache: también las de lectura y las rechazadas sin sesión.",
  },
};

/** Rangos de tiempo: relativos a ahora o personalizado (desde/hasta en UTC). */
export type TimeRange = "1h" | "24h" | "7d" | "30d" | "all" | "custom";
export const TIME_RANGES: { value: TimeRange; label: string; ms?: number }[] = [
  { value: "1h", label: "Última hora", ms: 3_600_000 },
  { value: "24h", label: "Últimas 24 horas", ms: 86_400_000 },
  { value: "7d", label: "Últimos 7 días", ms: 7 * 86_400_000 },
  { value: "30d", label: "Últimos 30 días", ms: 30 * 86_400_000 },
  { value: "all", label: "Todo" },
  { value: "custom", label: "Personalizado…" },
];
export const DEFAULT_RANGE: TimeRange = "24h";

/** `since`/`until` en ISO para la API. Lo relativo se calcula al pedir, no al pintar. */
export function rangeBounds(
  range: TimeRange,
  from: string,
  to: string,
): { since?: string; until?: string } {
  const preset = TIME_RANGES.find((r) => r.value === range);
  if (preset?.ms) return { since: new Date(Date.now() - preset.ms).toISOString() };
  if (range !== "custom") return {};
  // Los campos son fecha y hora sin zona (datetime-local): se interpretan como UTC.
  const iso = (v: string) => (v ? new Date(`${v}:00Z`).toISOString() : undefined);
  return { since: iso(from), until: iso(to) };
}

export const HTTP_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE"];
export const STATUS_FILTERS = ["2xx", "3xx", "4xx", "5xx"];
