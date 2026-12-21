// Textos y utilidades de las reglas del ciclo de vida (Configuración → Ciclo de vida).
import type { AssetStatus } from "@/types/assets";
import type { LifecycleRuleWrite, RuleCondition, Signal } from "@/types/lifecycle";
import type { ToolRead } from "@/types/tools";

import { ASSET_STATUS_META } from "../assets/assetStatuses";

/** Límites (los mismos que backend/app/schemas/lifecycle.py). */
export const CONSECUTIVE_MAX = 20;
export const DAYS_MAX = 365;
export const MAX_CONDITIONS = 10;

/** Herramienta cuyas comprobaciones son las observaciones de las reglas. */
export const OBSERVER = "liveness";

export const EMPTY_RULE: LifecycleRuleWrite = {
  name: "",
  enabled: true,
  from_statuses: ["requested"],
  to_status: "taken_down",
  action: "suggest",
  match: "all",
  conditions: [{ signal: "liveness", values: ["offline"] }],
  previous: [],
  consecutive: 1,
  min_days_in_status: null,
};

const statusLabel = (s: AssetStatus) => ASSET_STATUS_META[s].label;

export function statusList(statuses: AssetStatus[]): string {
  return statuses.map((s) => `«${statusLabel(s)}»`).join(", ");
}

/** «Respuesta HTTP: 4xx o 5xx». */
export function describeCondition(condition: RuleCondition, signals: Signal[]): string {
  const signal = signals.find((s) => s.key === condition.signal);
  if (!signal) return `${condition.signal} (señal desconocida)`;
  const values = condition.values
    .map((v) => signal.values.find((o) => o.value === v)?.label ?? v)
    .join(" o ");
  return `${signal.label}: ${values}`;
}

/** Condiciones de la regla en frases, para el resumen de su tarjeta. */
export function describeRule(rule: LifecycleRuleWrite, signals: Signal[]): string[] {
  const lines: string[] = [];
  if (rule.conditions.length > 0) {
    const joiner = rule.match === "all" ? " y " : " o ";
    const text = rule.conditions.map((c) => describeCondition(c, signals)).join(joiner);
    lines.push(
      rule.consecutive > 1
        ? `${text}, en ${rule.consecutive} comprobaciones seguidas`
        : `${text}, en la última comprobación`,
    );
  }
  if (rule.previous.length > 0) {
    lines.push(
      `Y la comprobación anterior: ${rule.previous.map((c) => describeCondition(c, signals)).join(" y ")}`,
    );
  }
  if (rule.min_days_in_status) {
    lines.push(
      `Lleva al menos ${rule.min_days_in_status} ${rule.min_days_in_status === 1 ? "día" : "días"} en el estado`,
    );
  }
  return lines;
}

/**
 * Avisos de una regla que depende de comprobaciones: si «¿Sigue en línea?» está inactiva o no se
 * lanza al entrar en alguno de sus estados de origen, puede que nunca llegue a evaluarse.
 */
export function ruleWarnings(rule: LifecycleRuleWrite, tools: ToolRead[] | null): string[] {
  if (rule.conditions.length === 0 || !tools) return [];
  const observer = tools.find((t) => t.key === OBSERVER);
  if (!observer) return [];
  if (!observer.config.enabled) {
    return [
      `«${observer.name}» está inactiva: sin comprobaciones, las condiciones de esta regla no se cumplirán.`,
    ];
  }
  const missing = rule.from_statuses.filter((s) => !observer.config.trigger_statuses.includes(s));
  if (missing.length === 0) return [];
  return [
    `«${observer.name}» no se lanza al pasar a ${statusList(missing)}: en ${missing.length === 1 ? "ese estado" : "esos estados"} la regla solo se evalúa si la comprueba una periódica que siga en marcha o una ejecución manual. Se configura en Herramientas.`,
  ];
}

/** Error de validación en el navegador (el backend valida lo mismo). */
export function ruleError(rule: LifecycleRuleWrite): string | null {
  if (!rule.name.trim()) return "Ponle un nombre a la regla.";
  if (rule.from_statuses.length === 0) return "Elige al menos un estado de origen.";
  if (rule.from_statuses.includes(rule.to_status))
    return "El estado de destino no puede ser uno de los de origen.";
  if (rule.conditions.length === 0 && !rule.min_days_in_status)
    return "Añade al menos una condición o un tiempo mínimo en el estado.";
  if (rule.previous.length > 0 && rule.conditions.length === 0)
    return "La comprobación anterior solo tiene sentido con condiciones sobre las últimas.";
  const empty = [...rule.conditions, ...rule.previous].some((c) => c.values.length === 0);
  if (empty) return "Cada condición necesita al menos un valor.";
  return null;
}
