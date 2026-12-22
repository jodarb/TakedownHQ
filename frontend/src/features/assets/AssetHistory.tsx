import { ArrowRight, Building2, Coins, Fingerprint } from "lucide-react";

import { formatUtc } from "@/lib/utils";
import type { AssetHistoryEntry, AssetNature, AssetValueChange } from "@/types/assets";

import { ASSET_NATURE_META } from "./assetNatures";
import { AssetStatusBadge } from "./AssetStatusBadge";

/** Historial del activo (estado, cliente, naturaleza y «No consume crédito»), del más reciente al
 * más antiguo. */
export function AssetHistory({ changes }: { changes: AssetHistoryEntry[] }) {
  return (
    <ol className="grid gap-4 border-l pl-4">
      {changes.map((c) => (
        <li key={c.id} className="relative grid min-w-0 gap-1.5">
          <span
            aria-hidden
            className="absolute top-1.5 -left-[21px] size-2.5 rounded-full border-2 border-card bg-muted-foreground"
          />
          <span className="text-xs text-muted-foreground">
            <span className="font-mono">{formatUtc(c.changed_at)}</span>
            {c.actor_name && <> · {c.actor_name}</>}
          </span>
          {c.field === "status" ? (
            <div className="flex flex-wrap items-center gap-1.5">
              {c.from_status ? (
                <>
                  <AssetStatusBadge status={c.from_status} />
                  <ArrowRight className="size-3 text-muted-foreground" />
                </>
              ) : (
                <span className="text-xs text-muted-foreground">Alta como</span>
              )}
              <AssetStatusBadge status={c.to_status} />
            </div>
          ) : (
            <ValueChange change={c} />
          )}
          {c.note && <p className="min-w-0 text-xs whitespace-pre-wrap [overflow-wrap:anywhere]">{c.note}</p>}
        </li>
      ))}
    </ol>
  );
}

const VALUE_META = {
  client: { label: "Cliente", icon: Building2, empty: "Sin cliente" },
  nature: { label: "Naturaleza", icon: Fingerprint, empty: "Sin determinar" },
  credit: { label: "Crédito", icon: Coins, empty: "Consume crédito" },
} as const;

/** Valores de los cambios de «No consume crédito» (models/asset_status_change.py). */
const CREDIT_VALUE: Record<string, string> = {
  counts: "Consume crédito",
  exempt: "No consume crédito",
};

function ValueChange({ change }: { change: AssetValueChange }) {
  const meta = VALUE_META[change.field];
  const Icon = meta.icon;
  const show = (value: string | null) => {
    if (value === null) return <span className="text-muted-foreground italic">{meta.empty}</span>;
    // La naturaleza se guarda como valor de AssetNature; el cliente, con su nombre de entonces.
    if (change.field === "nature") {
      return ASSET_NATURE_META[value as AssetNature]?.label ?? value;
    }
    if (change.field === "credit") return CREDIT_VALUE[value] ?? value;
    return value;
  };
  return (
    <div className="flex flex-wrap items-center gap-1.5 text-xs">
      <span className="flex items-center gap-1 text-muted-foreground">
        <Icon className="size-3.5" />
        {meta.label}:
      </span>
      <span>{show(change.from_value)}</span>
      <ArrowRight className="size-3 text-muted-foreground" />
      <span className="font-medium">{show(change.to_value)}</span>
    </div>
  );
}
