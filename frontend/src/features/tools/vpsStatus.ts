import { createContext } from "react";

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
