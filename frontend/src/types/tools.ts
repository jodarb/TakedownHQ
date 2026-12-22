// Contratos de la API de herramientas. Mantener sincronizado con backend/app/schemas/tool.py
// y backend/app/models/tool.py.
import type { AssetStatus, AssetType } from "./assets";

/** models/tool.py → ToolTrigger */
export type ToolTrigger = "manual" | "on_create" | "on_status_change" | "scheduled";

/** models/tool.py → ToolRunStatus */
export type ToolRunStatus = "pending" | "running" | "success" | "failed";

/** schemas/tool.py → ToolConfigUpdate */
export interface ToolConfigUpdate {
  enabled: boolean;
  trigger_on_create: boolean;
  trigger_statuses: AssetStatus[];
  /** Modo del disparador «al registrar»: nulo = una vez; N = arranca una periódica cada N h. */
  create_interval_hours: number | null;
  /** Estado (de `trigger_statuses`) → horas de la periódica que arranca; los que no están, una vez. */
  status_intervals: Partial<Record<AssetStatus, number>>;
  /** Parámetros propios de la herramienta (ver ToolRead.settings_schema). */
  settings: Record<string, number>;
  /** Salir por el VPS (solo si ToolRead.supports_vps). Si el túnel cae, la ejecución falla. */
  use_vps: boolean;
  /** Permiso expreso para que las ejecuciones automáticas salgan por la IP del servidor cuando no
   * usa el VPS (solo si ToolRead.supports_vps). */
  allow_direct: boolean;
  /** Rotar el user agent (todos los de Configuración → General) o solo el principal (solo si
   * ToolRead.needs_user_agents). Vale para las automáticas y por defecto para las manuales. */
  ua_rotation: boolean;
}

/** schemas/tool.py → ToolSettingRead */
export interface ToolSetting {
  key: string;
  label: string;
  default: number;
  minimum: number;
  maximum: number;
  help: string;
}

/** schemas/tool.py → ToolApiKeyRead. El valor nunca sale de la API. */
export interface ToolApiKey {
  name: string;
  label: string;
  /** Variable del .env. */
  env: string;
  help: string;
  /** Dónde se consigue. */
  url: string;
  /** De dónde viene la que se usa: la web (manda), el .env o ninguna. */
  source: "web" | "env" | null;
  /** Hay valor en el .env (aunque mande el de la web). */
  in_env: boolean;
  /** La guardada en la web no se puede descifrar (cambió SECRETS_ENCRYPTION_KEY). */
  error: string | null;
}

/** schemas/tool.py → ToolConfigRead */
export interface ToolConfig extends ToolConfigUpdate {
  updated_at: string;
}

/** schemas/tool.py → ToolRead */
export interface ToolRead {
  key: string;
  name: string;
  description: string;
  asset_types: AssetType[];
  /** Propiedades del activo que la herramienta puede modificar. */
  writes: string[];
  settings_schema: ToolSetting[];
  config: ToolConfig;
  /** Solo se ejecuta a mano (la UI oculta disparadores y periodicidad). */
  manual_only: boolean;
  /** Tipos de activo en los que solo se ejecuta a mano (p. ej. Subdominios en URLs). */
  manual_only_types: AssetType[];
  /** Usa un diccionario editable (la UI muestra su subida); ver ToolWordlist. */
  needs_wordlist: boolean;
  /** Qué guarda el diccionario, en plural («rutas», «acortadores»). */
  wordlist_noun: string;
  /** Toca al objetivo: admite «Salir por el VPS» (config.use_vps). */
  supports_vps: boolean;
  /** Usa la lista de dominios legítimos; `legit_domains_usage` dice para qué. */
  needs_legit_domains: boolean;
  legit_domains_usage: string;
  /** Visita al objetivo con los user agents de la rotación: admite `config.ua_rotation` y
   * `params.ua_rotation` al lanzarla a mano. */
  needs_user_agents: boolean;
  /** Criterios de la herramienta, uno por línea (ayuda en Configuración → Herramientas). */
  criteria: string[];
  /** Claves de servicios de terceros (las guardadas en la web mandan sobre las del .env). */
  api_keys: ToolApiKey[];
}

/** schemas/tool.py → ToolWordlistRead */
export interface ToolWordlist {
  tool_key: string;
  filename: string;
  line_count: number;
  updated_at: string;
  /** Primeras líneas, para verificar el contenido. */
  preview: string[];
}

/** schemas/tool.py → ToolRunRead. Timestamps en ISO 8601 (UTC). */
export interface ToolRun {
  id: string;
  tool_key: string;
  trigger: ToolTrigger;
  status: ToolRunStatus;
  /** Parámetros de la ejecución manual (p. ej. los hosts de «dirbuster»). */
  params: Record<string, unknown> | null;
  output: Record<string, unknown> | null;
  error: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  /** Usuario que la lanzó a mano (nombre en ese momento). */
  actor_name: string | null;
}

/** schemas/tool.py → ToolRunPage */
export interface ToolRunPage {
  total: number;
  items: ToolRun[];
}

/** Parámetros de GET /assets/{id}/tool-runs */
export interface ToolRunQuery {
  tool_key?: string;
  limit?: number;
  offset?: number;
}

/** schemas/tool.py → AssetPropertyChangeRead. Valores como texto (fechas en ISO 8601 UTC). */
export interface AssetPropertyChange {
  id: string;
  field: string;
  old_value: string | null;
  new_value: string | null;
  tool_key: string;
  tool_run_id: string | null;
  changed_at: string;
}
