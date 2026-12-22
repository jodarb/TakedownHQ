// Textos y avisos de los créditos de los clientes (Configuración → Créditos y barra lateral).
import { formatUtcDate } from "@/lib/utils";
import type { ClientCreditStatus, CreditMode, CreditPeriod } from "@/types/credits";

/** Límites de la cantidad: los mismos que backend/app/schemas/credit.py (AMOUNT). */
export const CREDIT_AMOUNT: [number, number] = [0, 1_000_000];

export const CREDIT_MODES: CreditMode[] = ["fixed", "periodic"];
export const CREDIT_PERIODS: CreditPeriod[] = ["month", "quarter", "year"];

export const CREDIT_MODE_LABEL: Record<CreditMode, string> = {
  fixed: "Bolsa fija",
  periodic: "Renovación periódica",
};

export const CREDIT_PERIOD_LABEL: Record<CreditPeriod, string> = {
  month: "Mensual",
  quarter: "Trimestral",
  year: "Anual",
};

/** «cada mes», para frases como «20 créditos cada mes». */
const PERIOD_EVERY: Record<CreditPeriod, string> = {
  month: "cada mes",
  quarter: "cada trimestre",
  year: "cada año",
};

const n = (value: number) => value.toLocaleString("es-ES");

/** Resumen del plan: «Bolsa de 100» o «20 cada mes (acumula)». */
export function planLabel(c: {
  mode: CreditMode;
  amount: number;
  period: CreditPeriod | null;
  carry_over: boolean;
}): string {
  if (c.mode === "fixed" || !c.period) return `Bolsa de ${n(c.amount)}`;
  return `${n(c.amount)} ${PERIOD_EVERY[c.period]}${c.carry_over ? " (acumula)" : ""}`;
}

/** Nivel del aviso: sin créditos (≤ 0) o pocos (≤ 10 % de lo disponible). */
export function creditLevel(c: ClientCreditStatus): "out" | "low" | "ok" {
  if (c.remaining <= 0) return "out";
  if (c.remaining <= Math.max(1, Math.floor(c.available * 0.1))) return "low";
  return "ok";
}

/** Detalle para el tooltip de la barra lateral. */
export function creditTooltip(c: ClientCreditStatus): string {
  const lines = [planLabel(c)];
  if (c.mode === "periodic") {
    if (c.carry_over && c.carried !== 0) {
      lines.push(
        `${c.carried > 0 ? "Acumulados" : "Gastados de más"} de periodos anteriores: ${n(Math.abs(c.carried))}`,
      );
    }
    lines.push(`Disponibles este periodo: ${n(c.available)}`);
    if (c.period_end) lines.push(`Se renuevan el ${formatUtcDate(c.period_end)} (UTC)`);
  } else {
    lines.push(`Cuenta desde el ${formatUtcDate(c.starts_at)} (UTC)`);
  }
  lines.push(`Consumidos: ${n(c.used)} · Quedan: ${n(c.remaining)}`);
  if (c.remaining < 0) lines.push("Sin créditos: los activos se registran igual.");
  return lines.join("\n");
}
