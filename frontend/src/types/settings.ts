// Configuración general de la aplicación. Mantener sincronizado con
// backend/app/schemas/app_settings.py.
import type { Tlp } from "./iocs";

/** schemas/app_settings.py → UserAgentEntry: user agent de la rotación de «Webs y capturas». */
export interface UserAgentEntry {
  label: string;
  user_agent: string;
  /** Se visita como un móvil (pantalla estrecha y táctil), no solo con su cabecera. */
  mobile: boolean;
}

/** schemas/app_settings.py → AppSettingsUpdate */
export interface AppSettingsUpdate {
  /** Medida de seguridad: días sin cambio de estado tras los que se apagan las periódicas. */
  schedule_inactivity_days: number;
  /** Vías de takedown: aviso «registro reciente» si el dominio tiene estos días o menos. */
  recent_registration_days: number;
  /** Tamaño máximo de cada evidencia, en MB. */
  evidence_max_mb: number;
  /** TLP de los IOCs nuevos. */
  ioc_default_tlp: Tlp;
  /** Días que se guarda el registro de acceso (Auditoría → Acceso). */
  access_log_days: number;
  /** Si las herramientas que tocan al objetivo pueden salir por la IP del servidor (sin VPS). */
  allow_direct_egress: boolean;
  /** Columnas de la lista de activos, en orden (`AssetColumnKey`). «value» va siempre. */
  asset_list_columns: string[];
  /** User agents añadidos a los de por defecto (máx. 10). */
  extra_user_agents: UserAgentEntry[];
}

/** schemas/app_settings.py → AppSettingsRead */
export interface AppSettingsRead extends AppSettingsUpdate {
  updated_at: string | null;
  /** Clientes con créditos (solo lectura aquí; se cambia en Configuración → Créditos). */
  client_credits_enabled: boolean;
  /** Los de por defecto, que no se editan (el primero es el principal). */
  default_user_agents: UserAgentEntry[];
}
