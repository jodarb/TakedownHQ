import { useState } from "react";
import { Download, Loader2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { cn } from "@/lib/utils";
import { assetsApi } from "@/services/assets";
import type { AssetQuery } from "@/types/assets";

import { ASSET_COLUMN_KEYS, ASSET_COLUMNS, type AssetColumnKey } from "./assetColumns";

type Scope = "visible" | "all";

function plural(n: number, singular: string, pluralForm = `${singular}s`) {
  return `${n.toLocaleString("es-ES")} ${n === 1 ? singular : pluralForm}`;
}

/**
 * Exportación CSV de la lista de activos con los filtros y el orden actuales (todos los que
 * cumplen los filtros, no solo los cargados), con las columnas visibles o con todas.
 */
export function AssetExportDialog({
  open,
  onOpenChange,
  query,
  total,
  visibleColumns,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  query: AssetQuery;
  /** Activos que cumplen los filtros. */
  total: number;
  /** Columnas visibles de la lista, en orden. */
  visibleColumns: AssetColumnKey[];
}) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-lg">
        {open && (
          <ExportForm
            query={query}
            total={total}
            visibleColumns={visibleColumns}
            onDone={() => onOpenChange(false)}
          />
        )}
      </DialogContent>
    </Dialog>
  );
}

function ExportForm({
  query,
  total,
  visibleColumns,
  onDone,
}: {
  query: AssetQuery;
  total: number;
  visibleColumns: AssetColumnKey[];
  onDone: () => void;
}) {
  const [scope, setScope] = useState<Scope>("visible");
  const [downloading, setDownloading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // La periódica es un icono en la lista: en el CSV sale como texto («En marcha: …»).
  const label = (keys: readonly AssetColumnKey[]) =>
    keys.map((k) => ASSET_COLUMNS[k].label).join(", ");
  const options: { value: Scope; title: string; keys: readonly AssetColumnKey[] }[] = [
    { value: "visible", title: "Columnas visibles", keys: visibleColumns },
    { value: "all", title: "Todas las columnas", keys: ASSET_COLUMN_KEYS },
  ];

  async function download() {
    setDownloading(true);
    setError(null);
    try {
      const { blob, filename } = await assetsApi.exportCsv(
        query,
        scope === "visible" ? visibleColumns : undefined,
      );
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = filename;
      link.click();
      URL.revokeObjectURL(url);
      onDone();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setDownloading(false);
    }
  }

  return (
    <div className="grid gap-4">
      <DialogHeader>
        <DialogTitle>Exportar activos</DialogTitle>
        <DialogDescription>
          CSV con los {plural(total, "activo")} de la lista con los filtros y el orden actuales,
          también los que aún no se han cargado. Los valores salen defanged y las fechas, en UTC.
        </DialogDescription>
      </DialogHeader>

      <fieldset className="grid gap-2">
        <legend className="mb-2 text-sm font-medium">Columnas</legend>
        {options.map((o) => (
          <label
            key={o.value}
            className={cn(
              "flex cursor-pointer items-start gap-3 rounded-md border p-3 text-sm hover:bg-accent/50",
              scope === o.value && "border-primary bg-primary/5",
            )}
          >
            <input
              type="radio"
              name="asset-export-columns"
              value={o.value}
              checked={scope === o.value}
              onChange={() => setScope(o.value)}
              className="mt-0.5 accent-primary"
            />
            <span className="grid min-w-0 gap-0.5">
              <span className="font-medium">
                {o.title} <span className="font-normal text-muted-foreground">({o.keys.length})</span>
              </span>
              <span className="text-xs text-muted-foreground">{label(o.keys)}</span>
            </span>
          </label>
        ))}
      </fieldset>

      {error && <p className="text-sm text-destructive">{error}</p>}

      <DialogFooter>
        <Button variant="ghost" onClick={onDone} disabled={downloading}>
          Cancelar
        </Button>
        <Button onClick={() => void download()} disabled={downloading || total === 0}>
          {downloading ? <Loader2 className="size-4 animate-spin" /> : <Download className="size-4" />}
          Exportar CSV
        </Button>
      </DialogFooter>
    </div>
  );
}
