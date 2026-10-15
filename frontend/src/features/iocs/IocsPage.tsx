import { useCallback, useEffect, useRef, useState } from "react";
import { useVirtualizer } from "@tanstack/react-virtual";
import { Crosshair, Download, Loader2, Search } from "lucide-react";
import { useSearchParams } from "react-router";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useDebouncedValue } from "@/hooks/useDebouncedValue";
import { cn, defang, formatUtc, formatUtcDate } from "@/lib/utils";
import { iocsApi } from "@/services/iocs";
import type { ClientRead } from "@/types/clients";
import type { Ioc, IocQuery, IocType, Tlp } from "@/types/iocs";

import { IocDialog } from "./IocDialog";
import { IocExportDialog } from "./IocExportDialog";
import { IOC_DEFANG_TYPES, IOC_TYPE_LABELS, IOC_TYPES, TLP_META, TLPS } from "./iocMeta";

const ALL = "all";
const PAGE_SIZE = 500;
const ROW_HEIGHT = 40;
const COLUMNS =
  "grid grid-cols-[130px_minmax(240px,1fr)_100px_90px_minmax(160px,0.6fr)_90px] items-center gap-2 px-3";

/** Lista de IOCs con filtros (en la URL) y edición de cada uno en un diálogo. */
export function IocsPage({ clients }: { clients: ClientRead[] }) {
  const [params, setParams] = useSearchParams();
  const type = (params.get("type") as IocType | null) ?? undefined;
  const tlp = (params.get("tlp") as Tlp | null) ?? undefined;
  const client = params.get("client") ?? undefined;
  const shareableParam = params.get("shareable");
  const [query, setQuery] = useState(params.get("q") ?? "");
  const q = useDebouncedValue(query.trim());

  const [items, setItems] = useState<Ioc[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [version, setVersion] = useState(0);
  const [selected, setSelected] = useState<Ioc | null>(null);
  const [exporting, setExporting] = useState(false);

  function setFilter(key: string, value: string | undefined) {
    const next = new URLSearchParams(params);
    if (value === undefined || value === ALL || value === "") next.delete(key);
    else next.set(key, value);
    setParams(next, { replace: true });
  }

  useEffect(() => {
    if (q !== (params.get("q") ?? "")) setFilter("q", q);
    // Solo al cambiar la búsqueda (con debounce): el resto de filtros ya van a la URL. Con `params`
    // en las dependencias, cada cambio de filtro volvería a escribir «q» en la URL.
    // oxlint-disable-next-line react/exhaustive-deps
  }, [q]);

  const filters: IocQuery = {
    type,
    tlp,
    client_id: client,
    shareable: shareableParam === null ? undefined : shareableParam === "true",
    q: q || undefined,
  };
  const filtersKey = JSON.stringify(filters);

  const fetchPage = useCallback(
    async (offset: number) => {
      setLoading(true);
      setError(null);
      try {
        const page = await iocsApi.list({
          ...(JSON.parse(filtersKey) as IocQuery),
          offset,
          limit: PAGE_SIZE,
        });
        setItems((prev) => (offset === 0 ? page.items : [...prev, ...page.items]));
        setTotal(page.total);
      } catch (err) {
        setError(err instanceof Error ? err.message : String(err));
      } finally {
        setLoading(false);
      }
    },
    [filtersKey],
  );

  useEffect(() => {
    void fetchPage(0);
  }, [fetchPage, version]);

  const hasMore = items.length < total;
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
    if (lastIndex >= items.length - 1 && hasMore && !loading) void fetchPage(items.length);
  }, [lastIndex, items.length, hasMore, loading, fetchPage]);

  return (
    <section className="flex min-h-0 min-w-0 flex-1 flex-col">
      <div className="flex flex-wrap items-center gap-2 border-b p-3 sm:px-6">
        <h2 className="mr-2 flex items-center gap-2 text-base font-semibold">
          <Crosshair className="size-4 text-muted-foreground" />
          IOCs
          <span className="font-mono text-xs font-normal text-muted-foreground">
            {total.toLocaleString("es-ES")}
          </span>
        </h2>
        <div className="relative min-w-48 flex-1">
          <Search className="absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Buscar valor o nota"
            aria-label="Buscar IOCs"
            className="pl-8"
          />
        </div>
        <FilterSelect
          label="Tipo"
          value={type ?? ALL}
          onChange={(v) => setFilter("type", v)}
          options={IOC_TYPES.map((t) => ({ value: t, label: IOC_TYPE_LABELS[t] }))}
        />
        <FilterSelect
          label="TLP"
          value={tlp ?? ALL}
          onChange={(v) => setFilter("tlp", v)}
          options={TLPS.map((t) => ({ value: t, label: TLP_META[t].label }))}
        />
        <FilterSelect
          label="Cliente"
          value={client ?? ALL}
          onChange={(v) => setFilter("client", v)}
          options={clients.map((c) => ({ value: c.id, label: c.name }))}
        />
        <FilterSelect
          label="Compartible"
          value={shareableParam ?? ALL}
          onChange={(v) => setFilter("shareable", v)}
          options={[
            { value: "true", label: "Compartibles" },
            { value: "false", label: "No compartibles" },
          ]}
        />
        <Button variant="outline" onClick={() => setExporting(true)} disabled={total === 0}>
          <Download className="size-4" />
          Exportar
        </Button>
      </div>

      {error && <p className="p-4 text-sm text-destructive">{error}</p>}
      {!loading && !error && items.length === 0 && (
        <p className="p-6 text-sm text-muted-foreground">
          No hay IOCs con estos filtros. Se marcan desde el detalle de cada activo.
        </p>
      )}

      <div ref={scrollRef} className="relative min-h-0 flex-1 overflow-auto">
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
            <span>TLP</span>
            <span>Compartible</span>
            <span>Activos</span>
            <span>Última vez</span>
          </div>
          <div className="relative" style={{ height: virtualizer.getTotalSize() }}>
            {virtualItems.map((row) => {
              const ioc = items[row.index];
              return (
                <div
                  key={row.key}
                  className="absolute top-0 left-0 w-full"
                  style={{ height: row.size, transform: `translateY(${row.start}px)` }}
                >
                  {ioc ? (
                    <button
                      type="button"
                      onClick={() => setSelected(ioc)}
                      className={cn(COLUMNS, "h-full w-full border-b text-left hover:bg-accent/50")}
                    >
                      <span className="truncate text-xs">{IOC_TYPE_LABELS[ioc.type]}</span>
                      <span className="truncate font-mono text-xs" title={ioc.value}>
                        {IOC_DEFANG_TYPES.has(ioc.type) ? defang(ioc.value) : ioc.value}
                      </span>
                      <Badge variant="outline" className={TLP_META[ioc.tlp].className}>
                        {TLP_META[ioc.tlp].label}
                      </Badge>
                      <span className="text-xs text-muted-foreground">
                        {ioc.shareable ? "Sí" : "No"}
                      </span>
                      <span
                        className="truncate text-xs"
                        title={ioc.sightings.map((s) => s.asset_value).join(", ")}
                      >
                        {ioc.sightings.length === 0
                          ? "—"
                          : ioc.sightings.length === 1
                            ? defang(ioc.sightings[0]?.asset_value ?? "")
                            : `${ioc.sightings.length} activos`}
                      </span>
                      <span
                        className="font-mono text-xs text-muted-foreground"
                        title={formatUtc(ioc.last_seen)}
                      >
                        {formatUtcDate(ioc.last_seen)}
                      </span>
                    </button>
                  ) : (
                    <div className="flex h-full items-center justify-center">
                      <Loader2 className="size-4 animate-spin text-muted-foreground" />
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      </div>

      <IocExportDialog open={exporting} onOpenChange={setExporting} filters={filters} />

      <IocDialog
        ioc={selected}
        onOpenChange={(open) => !open && setSelected(null)}
        onSaved={() => {
          setSelected(null);
          setVersion((v) => v + 1);
        }}
      />
    </section>
  );
}

function FilterSelect({
  label,
  value,
  onChange,
  options,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: { value: string; label: string }[];
}) {
  return (
    <Select value={value} onValueChange={onChange}>
      <SelectTrigger className="w-44" aria-label={label}>
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        <SelectItem value={ALL}>{label}: todos</SelectItem>
        {options.map((o) => (
          <SelectItem key={o.value} value={o.value}>
            {o.label}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}
