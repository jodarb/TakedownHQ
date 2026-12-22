import { useId } from "react";

import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import type { CreditMode, CreditPeriod } from "@/types/credits";

import {
  CREDIT_AMOUNT,
  CREDIT_MODE_LABEL,
  CREDIT_MODES,
  CREDIT_PERIOD_LABEL,
  CREDIT_PERIODS,
} from "./creditMeta";
import { amountValid, type PlanDraft } from "./creditPlan";

/** Tipo de plan, cantidad y, en la periódica, periodo y si acumula lo no gastado. */
export function CreditPlanFields({
  value,
  onChange,
}: {
  value: PlanDraft;
  onChange: (value: PlanDraft) => void;
}) {
  const id = useId();
  const periodic = value.mode === "periodic";
  const invalid = !amountValid(value);
  return (
    <div className="grid gap-3">
      <div className="flex flex-wrap items-end gap-3">
        <div className="grid gap-1.5">
          <Label htmlFor={`${id}-mode`}>Tipo</Label>
          <Select
            value={value.mode}
            onValueChange={(v) => onChange({ ...value, mode: v as CreditMode })}
          >
            <SelectTrigger id={`${id}-mode`} className="w-52">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {CREDIT_MODES.map((m) => (
                <SelectItem key={m} value={m}>
                  {CREDIT_MODE_LABEL[m]}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <div className="grid gap-1.5">
          <Label htmlFor={`${id}-amount`}>{periodic ? "Créditos por periodo" : "Créditos"}</Label>
          <Input
            id={`${id}-amount`}
            type="number"
            inputMode="numeric"
            min={CREDIT_AMOUNT[0]}
            max={CREDIT_AMOUNT[1]}
            step={1}
            value={value.amount}
            onChange={(e) => onChange({ ...value, amount: e.target.value })}
            aria-invalid={invalid}
            className="w-32 font-mono"
          />
        </div>
        {periodic && (
          <div className="grid gap-1.5">
            <Label htmlFor={`${id}-period`}>Se renuevan</Label>
            <Select
              value={value.period}
              onValueChange={(v) => onChange({ ...value, period: v as CreditPeriod })}
            >
              <SelectTrigger id={`${id}-period`} className="w-40">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {CREDIT_PERIODS.map((p) => (
                  <SelectItem key={p} value={p}>
                    {CREDIT_PERIOD_LABEL[p]}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        )}
      </div>
      {invalid && (
        <p className="text-xs text-destructive">
          Un número entero entre {CREDIT_AMOUNT[0]} y {CREDIT_AMOUNT[1].toLocaleString("es-ES")}.
        </p>
      )}
      {periodic ? (
        <label className="flex items-start gap-2 text-sm">
          <Checkbox
            checked={value.carry_over}
            onCheckedChange={(v) => onChange({ ...value, carry_over: v === true })}
            className="mt-0.5"
          />
          <span className="grid gap-0.5">
            <span>Acumular lo que sobre</span>
            <span className="text-xs text-muted-foreground">
              Sin marcar, el contador vuelve a la cantidad indicada al empezar cada periodo (día 1
              del mes, trimestre o año, en UTC) y lo no gastado se pierde. Marcado, lo que sobra
              pasa al periodo siguiente, y lo gastado de más se descuenta.
            </span>
          </span>
        </label>
      ) : (
        <p className="text-xs text-muted-foreground">
          Los créditos se gastan hasta agotarse. Para recargar la bolsa, sube la cantidad.
        </p>
      )}
    </div>
  );
}
