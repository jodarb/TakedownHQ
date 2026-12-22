// Plan de créditos en edición (CreditPlanFields) y su conversión al de la API.
import type { CreditMode, CreditPeriod } from "@/types/credits";

import { CREDIT_AMOUNT } from "./creditMeta";

/** Plan en edición: la cantidad como texto para poder vaciar el campo mientras se escribe. */
export interface PlanDraft {
  mode: CreditMode;
  amount: string;
  period: CreditPeriod;
  carry_over: boolean;
}

export const EMPTY_PLAN: PlanDraft = {
  mode: "periodic",
  amount: "20",
  period: "month",
  carry_over: false,
};

export function amountValid(draft: PlanDraft): boolean {
  const n = Number(draft.amount);
  return (
    draft.amount.trim() !== "" &&
    Number.isInteger(n) &&
    n >= CREDIT_AMOUNT[0] &&
    n <= CREDIT_AMOUNT[1]
  );
}

/** El plan para la API: periodo y acumulación solo en la periódica. */
export function planFromDraft(draft: PlanDraft) {
  const periodic = draft.mode === "periodic";
  return {
    mode: draft.mode,
    amount: Number(draft.amount),
    period: periodic ? draft.period : null,
    carry_over: periodic && draft.carry_over,
  };
}

export function draftFromPlan(plan: {
  mode: CreditMode;
  amount: number;
  period: CreditPeriod | null;
  carry_over: boolean;
}): PlanDraft {
  return {
    mode: plan.mode,
    amount: String(plan.amount),
    period: plan.period ?? "month",
    carry_over: plan.carry_over,
  };
}
