import { useEffect, useState } from "react";
import { ArrowRight, Loader2 } from "lucide-react";

import { formatUtc } from "@/lib/utils";
import { assetsApi } from "@/services/assets";
import type { AssetStatusChange } from "@/types/assets";

import { AssetStatusBadge } from "./AssetStatusBadge";

/** Historial de estados de un activo, del más reciente al más antiguo. */
export function AssetHistory({ assetId }: { assetId: string }) {
  const [changes, setChanges] = useState<AssetStatusChange[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    assetsApi
      .history(assetId)
      .then((data) => !cancelled && setChanges(data))
      .catch((err: unknown) => !cancelled && setError(err instanceof Error ? err.message : String(err)));
    return () => {
      cancelled = true;
    };
  }, [assetId]);

  if (error) return <p className="text-xs text-destructive">{error}</p>;
  if (!changes) return <Loader2 className="size-4 animate-spin text-muted-foreground" />;

  return (
    <ol className="grid max-h-48 gap-2 overflow-y-auto rounded-md border p-3">
      {changes.map((c) => (
        <li key={c.id} className="grid gap-1">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="font-mono text-xs text-muted-foreground">{formatUtc(c.changed_at)}</span>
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
          {c.note && <p className="text-xs whitespace-pre-wrap">{c.note}</p>}
        </li>
      ))}
    </ol>
  );
}
