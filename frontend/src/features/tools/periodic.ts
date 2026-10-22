import type { AssetRead, AssetStatus, AssetToolSchedule } from "@/types/assets";
import type { ToolRead } from "@/types/tools";

import { ASSET_STATUS_META } from "../assets/assetStatuses";
import { scheduleLabel } from "./toolMeta";

/** Periódicas de un activo según sus filas (asset_tool_schedules) y la configuración actual. */
export interface AssetPeriodic {
  /** En marcha y se ejecutan solas. */
  active: AssetToolSchedule[];
  /** En marcha pero no se lanzan: la herramienta está inactiva, o toca al objetivo sin VPS y sin
   * permiso para salir por la IP del servidor. */
  paused: AssetToolSchedule[];
  /** Apagadas (a mano, al cerrar el activo o por N días sin cambio de estado). */
  stopped: AssetToolSchedule[];
}

/** La periódica no se lanzaría con la configuración actual (mismo criterio que `schedule_due`). */
export function blocked(schedule: AssetToolSchedule, tool: ToolRead | undefined): boolean {
  if (!tool || !tool.config.enabled) return true;
  const direct = tool.supports_vps && !tool.config.use_vps;
  return direct && !tool.config.allow_direct && !schedule.allow_direct;
}

export function assetPeriodic(tools: ToolRead[], asset: AssetRead): AssetPeriodic {
  const byKey = new Map(tools.map((t) => [t.key, t]));
  const result: AssetPeriodic = { active: [], paused: [], stopped: [] };
  for (const s of asset.schedules) {
    if (s.interval_hours === null) continue; // Desactivada en el activo.
    if (s.stopped_at) result.stopped.push(s);
    else if (asset.status === "discarded" || blocked(s, byKey.get(s.tool_key))) result.paused.push(s);
    else result.active.push(s);
  }
  return result;
}

const STOP_LABELS = {
  manual: "apagada a mano",
  closure: "apagada al cerrar el activo",
  inactivity: "apagada por inactividad (días sin cambio de estado)",
} as const;

/** «30 días sin cambio de estado», con el valor de Configuración → General
 * (`schedule_inactivity_days`); mientras no se conoce, sin número. */
export function inactivityText(days: number | null | undefined): string {
  return days
    ? `${days} ${days === 1 ? "día" : "días"} sin cambio de estado`
    : "los días sin cambio de estado de la configuración general";
}

/** «Cada 6 horas · desde que pasó a Solicitado» / «fijada en el activo» / «apagada a mano». */
export function describeSchedule(s: AssetToolSchedule): string {
  if (s.interval_hours === null) return "Desactivada en este activo";
  const every = scheduleLabel(s.interval_hours);
  const origin =
    s.source === "asset"
      ? "fijada en este activo"
      : s.trigger === "create"
        ? "desde el alta"
        : `desde que pasó a ${ASSET_STATUS_META[s.trigger as AssetStatus]?.label ?? s.trigger}`;
  const stopped = s.stopped_reason ? ` · ${STOP_LABELS[s.stopped_reason]}` : "";
  return `${every} · ${origin}${stopped}`;
}
