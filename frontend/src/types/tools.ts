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
  /** Nulo = sin ejecución periódica. */
  schedule_interval_hours: number | null;
  /** Parámetros propios de la herramienta (ver ToolRead.settings_schema). */
  settings: Record<string, number>;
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
}

/** schemas/tool.py → ToolRunRead. Timestamps en ISO 8601 (UTC). */
export interface ToolRun {
  id: string;
  tool_key: string;
  trigger: ToolTrigger;
  status: ToolRunStatus;
  output: Record<string, unknown> | null;
  error: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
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
