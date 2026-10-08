// Estado de la herramienta «¿Sigue en línea?» (liveness) para la UI. Valores de Liveness en
// backend/app/models/asset.py. Para un takedown, «en línea» es lo malo y «fuera de línea» lo bueno.
import { cn, formatUtc } from "@/lib/utils";
import type { AssetRead, LivenessState } from "@/types/assets";

export const LIVENESS_META: Record<LivenessState, { label: string; dot: string; text: string }> = {
  online: { label: "En línea", dot: "bg-destructive", text: "text-destructive" },
  offline: { label: "Fuera de línea", dot: "bg-success", text: "text-success" },
  unknown: { label: "Sin comprobar", dot: "bg-muted-foreground/50", text: "text-muted-foreground" },
};

function tooltip(asset: AssetRead): string {
  if (!asset.liveness_state) return "Aún no se ha comprobado si sigue en línea";
  const meta = LIVENESS_META[asset.liveness_state];
  const when = asset.liveness_checked_at ? ` · ${formatUtc(asset.liveness_checked_at)}` : "";
  return `${meta.label}: ${asset.liveness_reason ?? ""}${when}`;
}

/** Punto de color con el estado en el tooltip (lista de activos). */
export function LivenessDot({ asset, className }: { asset: AssetRead; className?: string }) {
  const meta = asset.liveness_state ? LIVENESS_META[asset.liveness_state] : null;
  return (
    <span
      className={cn(
        "inline-block size-2 shrink-0 rounded-full",
        meta?.dot ?? "border border-muted-foreground/40",
        className,
      )}
      title={tooltip(asset)}
      aria-label={tooltip(asset)}
    />
  );
}

/** Estado, motivo y hora de la última comprobación (detalle del activo). */
export function LivenessField({ asset }: { asset: AssetRead }) {
  if (!asset.liveness_state) {
    return <span className="text-muted-foreground">Sin comprobar</span>;
  }
  const meta = LIVENESS_META[asset.liveness_state];
  return (
    <span className="grid gap-0.5">
      <span className={cn("flex items-center gap-1.5 font-medium", meta.text)}>
        <LivenessDot asset={asset} />
        {meta.label}
      </span>
      {asset.liveness_reason && (
        <span className="text-xs text-muted-foreground">{asset.liveness_reason}</span>
      )}
      {asset.liveness_checked_at && (
        <span className="font-mono text-xs text-muted-foreground">
          Comprobado {formatUtc(asset.liveness_checked_at)}
        </span>
      )}
    </span>
  );
}
