import { createContext } from "react";

import type { VpsCheck } from "@/types/vps";

/**
 * Salida de una herramienta que toca al objetivo, en el detalle del activo:
 * - "direct": no usa el VPS (sale por la IP del servidor);
 * - "direct_blocked": no usa el VPS y la configuración general no permite salir por la IP del
 *   servidor (no se puede ejecutar);
 * - "checking": usa el VPS y se está comprobando su disponibilidad;
 * - VpsCheck: usa el VPS, con el resultado de la comprobación.
 */
export type VpsStatus = VpsCheck | "checking" | "direct" | "direct_blocked";

/** Texto del bloqueo de la salida por la IP del servidor (configuración general). */
export const DIRECT_BLOCKED_REASON =
  "La salida por la IP del servidor está desactivada en Configuración → General: esta herramienta solo puede salir por el VPS.";

/** Si la ejecución no se puede lanzar: sale por el VPS y no está disponible, o saldría por la IP
 * del servidor y la configuración general no lo permite. */
export function vpsBlocked(status: VpsStatus | undefined): boolean {
  return status === "direct_blocked" || (typeof status === "object" && !status.available);
}

/** Motivo para el botón deshabilitado. */
export function vpsBlockedReason(status: VpsStatus | undefined): string | undefined {
  if (status === "direct_blocked") return DIRECT_BLOCKED_REASON;
  if (typeof status !== "object" || status.available) return undefined;
  return `Sale por el VPS y no está disponible: ${status.detail ?? "sin detalle"}`;
}

/** Salida de «dirbuster» para la caja Webs (sus botones están repartidos por host y ruta). */
export const DirbusterVpsContext = createContext<VpsStatus | undefined>(undefined);
