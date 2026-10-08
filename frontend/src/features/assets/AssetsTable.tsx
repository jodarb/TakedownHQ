import { useEffect, useRef, useState } from "react";
import { useVirtualizer } from "@tanstack/react-virtual";
import { Check, Copy, Loader2, Pencil, Trash2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { cn, defang, formatUtc, formatUtcDate } from "@/lib/utils";
import type { AssetRead } from "@/types/assets";

import { AssetStatusMenu } from "./AssetStatusMenu";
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
                className={cn(COLUMNS, "group absolute inset-x-0 border-b border-border/50 hover:bg-accent/50")}
                style={{ height: row.size, transform: `translateY(${row.start}px)` }}
              >
                {asset ? (
                  <AssetRow
                    asset={asset}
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
  onEdit: (asset: AssetRead) => void;
  onDelete: (asset: AssetRead) => void;
  onStatusChanged: () => void;
}

function AssetRow({ asset, onEdit, onDelete, onStatusChanged }: AssetRowProps) {
  const meta = ASSET_TYPE_META[asset.type];
  const Icon = meta.icon;
  const shown = meta.defang ? defang(asset.value) : asset.value;

  return (
    <>
      <span className="flex min-w-0 items-center gap-2 text-xs">
        <Icon className="size-4 shrink-0 text-primary" />
        <span className="truncate">{meta.label}</span>
      </span>
      <span className="flex min-w-0 items-center gap-1">
        <span className="truncate font-mono text-xs" title={shown}>
          {shown}
        </span>
        <CopyButton value={asset.value} />
      </span>
      <AssetStatusMenu asset={asset} onChanged={onStatusChanged} />
      <span className="truncate text-xs text-muted-foreground">{asset.platform ?? "—"}</span>
      <span className="truncate text-xs">
        {asset.client?.name ?? <span className="text-muted-foreground">Sin cliente</span>}
      </span>
      <DateCell iso={asset.detected_at} />
      <DateCell iso={asset.whois_created_at} />
      <DateCell iso={asset.created_at} />
      <span className="flex justify-end gap-0.5">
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

/** Copia el valor real (sin defang) al portapapeles. */
function CopyButton({ value }: { value: string }) {
  const [copied, setCopied] = useState(false);

  async function onCopy() {
    await navigator.clipboard.writeText(value);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  }

  return (
    <Button
      variant="ghost"
      size="icon"
      className="size-6 shrink-0 opacity-0 group-hover:opacity-100 focus-visible:opacity-100 [&_svg]:size-3.5"
      onClick={() => void onCopy()}
      aria-label="Copiar valor original"
      title="Copiar valor original"
    >
      {copied ? <Check className="text-success" /> : <Copy />}
    </Button>
  );
}
