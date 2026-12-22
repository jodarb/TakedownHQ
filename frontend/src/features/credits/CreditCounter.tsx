import { Coins } from "lucide-react";

import { cn } from "@/lib/utils";
import type { ClientCreditStatus } from "@/types/credits";

import { creditLevel, creditTooltip } from "./creditMeta";

/**
 * Consumidos y restantes de un cliente: «3 usados · 17 quedan», en amarillo si quedan pocos y en
 * rojo si no quedan (solo es un aviso: los activos se registran igual). Detalle en el tooltip.
 */
export function CreditCounter({
  credits,
  className,
}: {
  credits: ClientCreditStatus;
  className?: string;
}) {
  const level = creditLevel(credits);
  return (
    <span
      title={creditTooltip(credits)}
      className={cn(
        "flex items-center gap-1 text-xs",
        level === "out"
          ? "text-destructive"
          : level === "low"
            ? "text-warning"
            : "text-muted-foreground",
        className,
      )}
    >
      <Coins className="size-3 shrink-0" aria-hidden />
      <span className="font-mono">{credits.used.toLocaleString("es-ES")}</span> usados ·{" "}
      {credits.remaining < 0 ? (
        <>
          <span className="font-mono">{(-credits.remaining).toLocaleString("es-ES")}</span> de más
        </>
      ) : (
        <>
          <span className="font-mono">{credits.remaining.toLocaleString("es-ES")}</span>{" "}
          {credits.remaining === 1 ? "queda" : "quedan"}
        </>
      )}
    </span>
  );
}
