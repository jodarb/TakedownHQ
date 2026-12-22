// Clientes con créditos. Mantener sincronizado con backend/app/schemas/credit.py.

/** models/client_credit.py → CreditMode: bolsa fija o renovación periódica. */
export type CreditMode = "fixed" | "periodic";
/** models/client_credit.py → CreditPeriod: periodo natural en UTC (día 1 del mes, trimestre o año). */
export type CreditPeriod = "month" | "quarter" | "year";

/** schemas/credit.py → CreditPlan */
export interface CreditPlan {
  mode: CreditMode;
  amount: number;
  /** Solo periódica. */
  period: CreditPeriod | null;
  /** Solo periódica: lo no gastado (o gastado de más) pasa al periodo siguiente. */
  carry_over: boolean;
}

/** schemas/credit.py → CreditDefaults: configuración general. */
export interface CreditDefaults extends CreditPlan {
  /** Los clientes nuevos la reciben al darlos de alta. */
  apply_to_new: boolean;
}

/** schemas/credit.py → ClientCreditUpdate. Sin `starts_at`, se conserva salvo que cambie el plan. */
export interface ClientCreditUpdate extends CreditPlan {
  /** ISO 8601 (UTC); no puede estar en el futuro. */
  starts_at?: string | null;
}

/**
 * schemas/credit.py → ClientCreditStatus: créditos y consumo, calculado al consultarlo.
 * Bolsa: `used` desde `starts_at`. Periódica: `used` del periodo actual; acumulando, `carried` es
 * lo que viene de periodos anteriores (negativo si se gastó de más). `remaining` puede ser negativo.
 */
export interface ClientCreditStatus extends CreditPlan {
  starts_at: string;
  period_start: string | null;
  /** Cuándo se renueva. */
  period_end: string | null;
  carried: number;
  available: number;
  used: number;
  remaining: number;
}

/** schemas/credit.py → ClientCreditRow */
export interface ClientCreditRow {
  client_id: string;
  name: string;
  asset_count: number;
  credits: ClientCreditStatus | null;
}

/** schemas/credit.py → CreditOverview */
export interface CreditOverview {
  enabled: boolean;
  defaults: CreditDefaults | null;
  clients: ClientCreditRow[];
}

/** schemas/credit.py → CreditSettingsUpdate */
export interface CreditSettingsUpdate {
  enabled: boolean;
  defaults?: CreditDefaults | null;
}
