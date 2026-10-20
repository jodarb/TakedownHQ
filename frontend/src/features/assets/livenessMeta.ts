// Etiquetas y colores del estado de «¿Sigue en línea?» (liveness). Valores de Liveness en
// backend/app/models/asset.py. Para un takedown, «en línea» es lo malo y «fuera de línea» lo bueno.
import type { AssetRead, LivenessState } from "@/types/assets";

export const LIVENESS_META: Record<LivenessState, { label: string; dot: string; text: string }> = {
  online: { label: "En línea", dot: "bg-destructive", text: "text-destructive" },
  offline: { label: "Fuera de línea", dot: "bg-success", text: "text-success" },
  unknown: {
    label: "No se pudo comprobar",
    dot: "bg-muted-foreground/50",
    text: "text-muted-foreground",
  },
};

/** Etiqueta del estado, o «Sin comprobar» si nunca se ha comprobado. */
export function livenessLabel(asset: AssetRead): string {
  return asset.liveness_state ? LIVENESS_META[asset.liveness_state].label : "Sin comprobar";
}
