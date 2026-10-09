import { createContext } from "react";
import { Globe, Loader2, Server } from "lucide-react";
import { Link } from "react-router";

import { cn } from "@/lib/utils";
import type { VpsCheck } from "@/types/vps";

/**
 * Salida de una herramienta que toca al objetivo, en el detalle del activo:
 * - "direct": no usa el VPS (sale por la IP del servidor);
 * - "checking": usa el VPS y se está comprobando su disponibilidad;
 * - VpsCheck: usa el VPS, con el resultado de la comprobación.
 */
export type VpsStatus = VpsCheck | "checking" | "direct";

/** Si la herramienta sale por el VPS y este no está disponible: la ejecución fallaría. */
export function vpsBlocked(status: VpsStatus | undefined): boolean {
  return typeof status === "object" && !status.available;
}

/** Motivo para el botón deshabilitado cuando el VPS no está disponible. */
export function vpsBlockedReason(status: VpsStatus | undefined): string | undefined {
  if (typeof status !== "object" || status.available) return undefined;
  return `Sale por el VPS y no está disponible: ${status.detail ?? "sin detalle"}`;
}

/** Salida de «dirbuster» para la caja Webs (sus botones están repartidos por host y ruta). */
export const DirbusterVpsContext = createContext<VpsStatus | undefined>(undefined);

/**
 * Marca de la salida de una herramienta: verde si sale por el VPS y está disponible, roja si sale
 * por el VPS y no lo está (la ejecución fallaría), gris mientras se comprueba y neutra si sale
 * directa por la IP del servidor. Enlaza a donde se cambia: el VPS o la config de la herramienta.
 */
export function VpsMark({
  status,
  toolName,
  className,
}: {
  status: VpsStatus;
  toolName: string;
  className?: string;
}) {
  const direct = status === "direct";
  const checking = status === "checking";
  const available = typeof status === "object" && status.available;
  const title = direct
    ? "Salida directa: el objetivo ve la IP del servidor. Se cambia en la configuración de la herramienta («Salir por el VPS»)."
    : checking
      ? "Sale por el VPS · comprobando disponibilidad…"
      : available
        ? "Sale por el VPS · disponible"
        : `Sale por el VPS · no disponible: la ejecución fallaría (${status.detail ?? "sin detalle"})`;
  const to = direct
    ? `/tools?${new URLSearchParams({ q: toolName }).toString()}`
    : "/tools?seccion=vps";
  return (
    <Link
      to={to}
      title={title}
      aria-label={title}
      className={cn(
        "inline-flex w-fit items-center gap-1 rounded-full border px-1.5 py-0.5 text-[11px] leading-none font-medium hover:opacity-80",
        (direct || checking) && "border-border text-muted-foreground",
        !direct && !checking && available && "border-success/40 bg-success/15 text-success",
        !direct &&
          !checking &&
          !available &&
          "border-destructive/40 bg-destructive/15 text-destructive",
        className,
      )}
    >
      {direct ? (
        <Globe className="size-3" />
      ) : checking ? (
        <Loader2 className="size-3 animate-spin" />
      ) : (
        <Server className="size-3" />
      )}
      {direct ? "Salida directa" : "VPS"}
      {!direct && !checking && !available && <span className="font-normal">· no disponible</span>}
    </Link>
  );
}
