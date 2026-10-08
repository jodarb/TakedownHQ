import { ArrowRight } from "lucide-react";

import { formatUtc } from "@/lib/utils";
import type { AssetStatusChange } from "@/types/assets";

import { AssetStatusBadge } from "./AssetStatusBadge";

/** Historial de estados de un activo, del más reciente al más antiguo. */
export function AssetHistory({ changes }: { changes: AssetStatusChange[] }) {
  return (
    <ol className="grid gap-4 border-l pl-4">
      {changes.map((c) => (
        <li key={c.id} className="relative grid min-w-0 gap-1.5">
          <span
            aria-hidden
            className="absolute top-1.5 -left-[21px] size-2.5 rounded-full border-2 border-card bg-muted-foreground"
          />
          <span className="font-mono text-xs text-muted-foreground">{formatUtc(c.changed_at)}</span>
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
          {c.note && <p className="min-w-0 text-xs whitespace-pre-wrap [overflow-wrap:anywhere]">{c.note}</p>}
        </li>
      ))}
    </ol>
  );
}
