// Contratos de la API de reglas del ciclo de vida. Mantener sincronizado con
// backend/app/schemas/lifecycle.py y backend/app/tools/liveness.py (SIGNALS).
import type { AssetStatus } from "./assets";

export type RuleAction = "suggest" | "apply";
export type RuleMatch = "all" | "any";

/** «La señal `signal` está entre `values`». */
export interface RuleCondition {
  signal: string;
  values: string[];
}

/** schemas/lifecycle.py → LifecycleRuleWrite */
export interface LifecycleRuleWrite {
  name: string;
  enabled: boolean;
  from_statuses: AssetStatus[];
  to_status: AssetStatus;
  action: RuleAction;
  match: RuleMatch;
  /** Se cumplen en las últimas `consecutive` comprobaciones desde que entró en el estado. */
  conditions: RuleCondition[];
  /** Se cumplen todas en la comprobación anterior a esas. */
  previous: RuleCondition[];
  consecutive: number;
  min_days_in_status: number | null;
}

/** schemas/lifecycle.py → LifecycleRuleRead */
export interface LifecycleRule extends LifecycleRuleWrite {
  id: string;
  position: number;
  created_at: string;
  updated_at: string;
}

/** schemas/lifecycle.py → SignalRead. `values` vacío = lista libre de códigos HTTP. */
export interface Signal {
  key: string;
  label: string;
  help: string;
  values: { value: string; label: string }[];
}
