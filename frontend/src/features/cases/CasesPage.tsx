import { useCallback, useEffect, useState } from "react";
import { FolderOpen, Loader2, Search } from "lucide-react";
import { Link, useSearchParams } from "react-router";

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
import { casesApi } from "@/services/cases";
import type { CaseQuery, CaseStatus, RequestStatus, TakedownCaseListItem } from "@/types/cases";
import type { ClientRead } from "@/types/clients";

import { AssetStatusBadge } from "../assets/AssetStatusBadge";
import { CASE_STATUS_META, REQUEST_STATUS_META, REQUEST_STATUSES } from "./caseMeta";

const ALL = "all";
const PAGE_SIZE = 200;
const COLUMNS =
  "grid grid-cols-[60px_minmax(220px,1fr)_minmax(110px,0.3fr)_90px_110px_minmax(200px,0.8fr)_minmax(160px,0.5fr)_110px] items-center gap-3 px-3";

/** Lista de casos de takedown con filtros (en la URL). Cada fila abre el detalle del activo. */
export function CasesPage({ clients }: { clients: ClientRead[] }) {
  const [params, setParams] = useSearchParams();
  // Por defecto, solo los abiertos.
  const statusParam = params.get("status") ?? "open";
  const requestStatus = (params.get("request_status") as RequestStatus | null) ?? undefined;
  const client = params.get("client") ?? undefined;
  const [query, setQuery] = useState(params.get("q") ?? "");
  const q = useDebouncedValue(query.trim());

  const [items, setItems] = useState<TakedownCaseListItem[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function setFilter(key: string, value: string | undefined) {
    const next = new URLSearchParams(params);
    if (value === undefined || value === "") next.delete(key);
    else next.set(key, value);
    setParams(next, { replace: true });
  }

  useEffect(() => {
    if (q !== (params.get("q") ?? "")) setFilter("q", q || undefined);
    // Solo al cambiar la búsqueda (con debounce); ver IocsPage.
    // oxlint-disable-next-line react/exhaustive-deps
  }, [q]);

  const filters: CaseQuery = {
    status: statusParam === ALL ? undefined : (statusParam as CaseStatus),
    request_status: requestStatus,
    client_id: client,
    q: q || undefined,
  };
  const filtersKey = JSON.stringify(filters);

  const fetchPage = useCallback(
    async (offset: number) => {
      setLoading(true);
      setError(null);
      try {
        const page = await casesApi.list({
          ...(JSON.parse(filtersKey) as CaseQuery),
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
  }, [fetchPage]);

  return (
    <section className="flex min-h-0 min-w-0 flex-1 flex-col">
      <div className="flex flex-wrap items-center gap-2 border-b p-3 sm:px-6">
        <h2 className="mr-2 flex items-center gap-2 text-base font-semibold">
          <FolderOpen className="size-4 text-muted-foreground" />
          Casos
          <span className="font-mono text-xs font-normal text-muted-foreground">
            {total.toLocaleString("es-ES")}
          </span>
        </h2>
        <div className="relative min-w-48 flex-1">
          <Search className="absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Buscar activo, proveedor o referencia"
            aria-label="Buscar casos"
            className="pl-8"
          />
        </div>
        <Select value={statusParam} onValueChange={(v) => setFilter("status", v)}>
          <SelectTrigger className="w-40" aria-label="Estado del caso">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="open">Abiertos</SelectItem>
            <SelectItem value="closed">Cerrados</SelectItem>
            <SelectItem value={ALL}>Abiertos y cerrados</SelectItem>
          </SelectContent>
        </Select>
        <Select
          value={requestStatus ?? ALL}
          onValueChange={(v) => setFilter("request_status", v === ALL ? undefined : v)}
        >
          <SelectTrigger className="w-52" aria-label="Con solicitudes en estado">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={ALL}>Solicitudes: todas</SelectItem>
            {REQUEST_STATUSES.map((s) => (
              <SelectItem key={s} value={s}>
                Con alguna «{REQUEST_STATUS_META[s].label}»
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Select
          value={client ?? ALL}
          onValueChange={(v) => setFilter("client", v === ALL ? undefined : v)}
        >
          <SelectTrigger className="w-44" aria-label="Cliente">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={ALL}>Cliente: todos</SelectItem>
            {clients.map((c) => (
              <SelectItem key={c.id} value={c.id}>
                {c.name}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>

      {error && <p className="p-4 text-sm text-destructive">{error}</p>}
      {!loading && !error && items.length === 0 && (
        <p className="p-6 text-sm text-muted-foreground">
          No hay casos con estos filtros. Un caso se abre al crear la primera solicitud desde las
          vías de takedown de un activo.
        </p>
      )}

      <div className="min-h-0 flex-1 overflow-auto">
        {items.length > 0 && (
          <div className="min-w-fit">
            <div
              role="row"
              className={cn(
                COLUMNS,
                "sticky top-0 z-10 border-b bg-background py-2 text-xs font-medium text-muted-foreground",
              )}
            >
              <span>ID</span>
              <span>Activo</span>
              <span>Cliente</span>
              <span>Caso</span>
              <span>Estado del activo</span>
              <span>Solicitudes</span>
              <span>Proveedores</span>
              <span>Actividad</span>
            </div>
            {items.map((item) => (
              <Link
                key={item.id}
                to={`/assets/${item.asset.id}`}
                className={cn(COLUMNS, "min-h-10 border-b py-1.5 text-left hover:bg-accent/50")}
              >
                <span className="font-mono text-xs text-muted-foreground">
                  #{item.asset.number}
                </span>
                <span className="truncate font-mono text-xs" title={item.asset.value}>
                  {defang(item.asset.value)}
                </span>
                <span className="truncate text-xs">{item.asset.client?.name ?? "—"}</span>
                <Badge
                  variant="outline"
                  className={cn("border-transparent", CASE_STATUS_META[item.status].className)}
                >
                  {CASE_STATUS_META[item.status].label}
                </Badge>
                <AssetStatusBadge status={item.asset.status} />
                <span className="flex flex-wrap gap-1">
                  {item.requests_total === 0 ? (
                    <span className="text-xs text-muted-foreground">Ninguna</span>
                  ) : (
                    REQUEST_STATUSES.filter((s) => item.requests_by_status[s]).map((s) => (
                      <Badge
                        key={s}
                        variant="outline"
                        className={cn("border-transparent", REQUEST_STATUS_META[s].className)}
                      >
                        {item.requests_by_status[s]} {REQUEST_STATUS_META[s].label.toLowerCase()}
                      </Badge>
                    ))
                  )}
                </span>
                <span className="truncate text-xs" title={item.providers.join(", ")}>
                  {item.providers.join(", ") || "—"}
                </span>
                <span
                  className="font-mono text-xs text-muted-foreground"
                  title={item.last_activity_at ? formatUtc(item.last_activity_at) : undefined}
                >
                  {formatUtcDate(item.last_activity_at ?? item.opened_at)}
                </span>
              </Link>
            ))}
          </div>
        )}
        {loading && (
          <div className="flex justify-center p-4">
            <Loader2 className="size-4 animate-spin text-muted-foreground" />
          </div>
        )}
        {!loading && items.length < total && (
          <div className="flex justify-center p-4">
            <Button variant="outline" onClick={() => void fetchPage(items.length)}>
              Cargar más
            </Button>
          </div>
        )}
      </div>
    </section>
  );
}
