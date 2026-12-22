import { createContext } from "react";

import type { PhishingAnalysis, WebCapture } from "@/types/webCaptures";

/** Rotación de user agents de «dirbuster» en su configuración: la opción por defecto de
 * «Capturar» en las rutas descubiertas. */
export const DirbusterUaRotationContext = createContext(true);

/** Una visita de la captura: la del user agent principal (`label` nulo) o una variante. */
export interface WebVisit {
  label: string | null;
  reachable: boolean;
  status_code: number | null;
  analysis: PhishingAnalysis | null;
}

/** La visita principal y las de otros user agents que vieron un contenido distinto. */
export function visitsOf(capture: WebCapture): WebVisit[] {
  return [
    { ...capture, label: null },
    ...capture.ua_variants.map((v) => ({ ...v, label: v.label })),
  ];
}

/** Responde con el user agent principal o con alguno de los otros (p. ej. solo a móviles). */
export function reachableAny(capture: WebCapture): boolean {
  return capture.reachable || capture.ua_variants.some((v) => v.reachable);
}

/** Pide datos críticos o tiene indicadores de kit. */
export function flagged(analysis: PhishingAnalysis | null): boolean {
  return (analysis?.critical.length ?? 0) > 0 || (analysis?.indicators.length ?? 0) > 0;
}
