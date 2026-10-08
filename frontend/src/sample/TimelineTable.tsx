import { useEffect, useRef } from "react";
import { useVirtualizer } from "@tanstack/react-virtual";
import { Loader2 } from "lucide-react";

import { cn, formatBytes, formatUtc } from "@/lib/utils";
import type { TimelineEvent } from "@/types/jobs";

import { SOURCE_STYLES } from "./sources";

const ROW_HEIGHT = 32;
const COLUMNS = "grid grid-cols-[170px_80px_130px_minmax(320px,1fr)_90px_180px] gap-3 px-3";

interface TimelineTableProps {
  items: TimelineEvent[];
  hasMore: boolean;
  loading: boolean;
  onLoadMore: () => void;
}

export function TimelineTable({ items, hasMore, loading, onLoadMore }: TimelineTableProps) {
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
          <span>Timestamp (UTC)</span>
          <span>Fuente</span>
          <span>Acción</span>
          <span>Artefacto</span>
          <span className="text-right">Tamaño</span>
          <span>SHA256</span>
        </div>

        {!loading && items.length === 0 && (
          <p className="p-3 text-sm text-muted-foreground">Sin resultados para este filtro.</p>
        )}

        <div className="relative" style={{ height: virtualizer.getTotalSize() }}>
          {virtualItems.map((row) => {
            const event = items[row.index];
            return (
              <div
                key={row.key}
                role="row"
                className={cn(
                  COLUMNS,
                  "absolute inset-x-0 items-center border-b border-border/50 hover:bg-accent/50",
                )}
                style={{ height: row.size, transform: `translateY(${row.start}px)` }}
              >
                {event ? (
                  <>
                    <span className="font-mono text-xs">{formatUtc(event.timestamp)}</span>
                    <span className={cn("text-xs font-medium", SOURCE_STYLES[event.source])}>
                      {event.source}
                    </span>
                    <span className="truncate text-xs">{event.action}</span>
                    <span className="truncate font-mono text-xs" title={event.artifact}>
                      {event.artifact}
                    </span>
                    <span className="text-right font-mono text-xs text-muted-foreground">
                      {event.size !== null ? formatBytes(event.size) : "—"}
                    </span>
                    <span
                      className="truncate font-mono text-xs text-muted-foreground"
                      title={event.sha256 ?? undefined}
                    >
                      {event.sha256 ?? "—"}
                    </span>
                  </>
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
