import { useEffect, useRef } from "react";
import { useVirtualizer } from "@tanstack/react-virtual";
import { Loader2, Pencil, Trash2 } from "lucide-react";
import { Link, useLocation } from "react-router";

import { Button } from "@/components/ui/button";
import { cn, defang, formatUtc, formatUtcDate } from "@/lib/utils";
import type { AssetRead } from "@/types/assets";

import { AssetStatusMenu } from "./AssetStatusMenu";
import { CopyButton } from "./CopyButton";
import { ASSET_TYPE_META } from "./assetTypes";

const ROW_HEIGHT = 40;
const COLUMNS =
  "grid grid-cols-[150px_minmax(220px,1fr)_110px_100px_130px_80px_80px_80px_64px] items-center gap-2 px-3";

interface AssetsTableProps {
  items: AssetRead[];
  hasMore: boolean;
  loading: boolean;
  onLoadMore: () => void;
  onEdit: (asset: AssetRead) => void;
  onDelete: (asset: AssetRead) => void;
  onStatusChanged: () => void;
}

export function AssetsTable({
  items,
  hasMore,
  loading,
  onLoadMore,
  onEdit,
  onDelete,
  onStatusChanged,
}: AssetsTableProps) {
  const scrollRef = useRef<HTMLDivElement>(null);
  const { search } = useLocation();

  const virtualizer = useVirtualizer({
    count: items.length + (hasMore ? 1 : 0),
    getScrollElement: () => scrollRef.current,
    estimateSize: () => ROW_HEIGHT,
    overscan: 20,
  });

  const virtualItems = virtualizer.getVirtualItems();
  const lastIndex = virtualItems.at(-1)?.index ?? -1;

  useEffect(() => {
    if (lastIndex >= items.length - 1 && hasMore && !loading) onLoadMore();
  }, [lastIndex, items.length, hasMore, loading, onLoadMore]);

  return (
    <div ref={scrollRef} className="min-h-0 flex-1 overflow-auto">
      <div className="min-w-fit">
        <div
          role="row"
          className={cn(
            COLUMNS,
            "sticky top-0 z-10 border-b bg-background py-2 text-xs font-medium text-muted-foreground",
          )}
        >
          <span>Tipo</span>
          <span>Valor</span>
          <span>Estado</span>
          <span>Plataforma</span>
          <span>Cliente</span>
          <span title="Fecha de detección (UTC)">Detección</span>
          <span title="Fecha de creación del dominio según WHOIS (UTC)">WHOIS</span>
          <span title="Fecha de alta en TakedownHQ (UTC)">Alta</span>
          <span className="sr-only">Acciones</span>
        </div>

        {!loading && items.length === 0 && (
          <p className="p-3 text-sm text-muted-foreground">No hay activos para este filtro.</p>
        )}

        <div className="relative" style={{ height: virtualizer.getTotalSize() }}>
          {virtualItems.map((row) => {
            const asset = items[row.index];
            return (
              <div
                key={row.key}
                role="row"
                className={cn(COLUMNS, "group absolute inset-x-0 cursor-pointer border-b border-border/50 hover:bg-accent/50")}
                style={{ height: row.size, transform: `translateY(${row.start}px)` }}
              >
                {asset ? (
                  <AssetRow
                    asset={asset}
                    backSearch={search}
                    onEdit={onEdit}
                    onDelete={onDelete}
                    onStatusChanged={onStatusChanged}
                  />
                ) : (
                  <span className="col-span-full flex items-center gap-2 text-xs text-muted-foreground">
                    <Loader2 className="size-3 animate-spin" /> Cargando…
                  </span>
                )}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}

interface AssetRowProps {
  asset: AssetRead;
  /** Filtros de la lista, para volver a ellos desde el detalle. */
  backSearch: string;
  onEdit: (asset: AssetRead) => void;
  onDelete: (asset: AssetRead) => void;
  onStatusChanged: () => void;
}

function AssetRow({ asset, backSearch, onEdit, onDelete, onStatusChanged }: AssetRowProps) {
  const meta = ASSET_TYPE_META[asset.type];
  const Icon = meta.icon;
  const shown = meta.defang ? defang(asset.value) : asset.value;

  return (
    <>
      {/* Enlace que cubre toda la fila; los controles van por encima con z-10. */}
      <Link
        to={`/assets/${asset.id}`}
        state={{ back: backSearch }}
        className="absolute inset-0 rounded-sm focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
        aria-label={`Ver detalle de ${shown}`}
      />
      <span className="flex min-w-0 items-center gap-2 text-xs">
        <Icon className="size-4 shrink-0 text-primary" />
        <span className="truncate">{meta.label}</span>
      </span>
      <span className="flex min-w-0 items-center gap-1">
        <span className="truncate font-mono text-xs" title={shown}>
          {shown}
        </span>
        <CopyButton
          value={asset.value}
          className="relative z-10 opacity-0 group-hover:opacity-100 focus-visible:opacity-100"
        />
      </span>
      <span className="relative z-10 w-fit">
        <AssetStatusMenu asset={asset} onChanged={onStatusChanged} />
      </span>
      <span className="truncate text-xs text-muted-foreground">{asset.platform ?? "—"}</span>
      <span className="truncate text-xs">
        {asset.client?.name ?? <span className="text-muted-foreground">Sin cliente</span>}
      </span>
      <DateCell iso={asset.detected_at} />
      <DateCell iso={asset.whois_created_at} />
      <DateCell iso={asset.created_at} />
      <span className="relative z-10 flex justify-end gap-0.5">
        <Button
          variant="ghost"
          size="icon"
          className="size-7"
          onClick={() => onEdit(asset)}
          aria-label={`Editar ${shown}`}
        >
          <Pencil />
        </Button>
        <Button
          variant="ghost"
          size="icon"
          className="size-7 hover:text-destructive"
          onClick={() => onDelete(asset)}
          aria-label={`Eliminar ${shown}`}
        >
          <Trash2 />
        </Button>
      </span>
    </>
  );
}

/** Fecha (YYYY-MM-DD) con el timestamp completo en el tooltip. */
function DateCell({ iso }: { iso: string | null }) {
  if (!iso) return <span className="text-xs text-muted-foreground">—</span>;
  return (
    <span className="font-mono text-xs text-muted-foreground" title={formatUtc(iso)}>
      {formatUtcDate(iso)}
    </span>
  );
}
