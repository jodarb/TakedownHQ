import { useEffect, useState } from "react";
import { Plus, Search } from "lucide-react";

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
import type { ClientRead } from "@/types/clients";
import type { AssetStatus, AssetType } from "@/types/assets";

import { AssetFormDialog } from "./AssetFormDialog";
import { AssetsTable } from "./AssetsTable";
import { ASSET_STATUSES, ASSET_STATUS_META } from "./assetStatuses";
import { ASSET_TYPES, ASSET_TYPE_META } from "./assetTypes";
import { LIVENESS_FILTERS } from "./livenessFilters";
import { useAssetFilters } from "./useAssetFilters";
import { useAssets } from "./useAssets";

const ALL = "all";

interface AssetsPanelProps {
  clients: ClientRead[];
  /** Se llama tras crear, editar o eliminar (p. ej. para refrescar contadores). */
  onChange: () => void;
}

export function AssetsPanel({ clients, onChange }: AssetsPanelProps) {
  const { client: clientFilter, type, status, liveness, q: urlQuery, update } = useAssetFilters();
  const [query, setQuery] = useState(urlQuery);
  const [version, setVersion] = useState(0);
  const [creating, setCreating] = useState(false);
  const q = useDebouncedValue(query.trim());

  // La búsqueda se escribe en la URL tras el debounce, no en cada pulsación.
  useEffect(() => {
    if (q !== urlQuery) update({ q });
  }, [q, urlQuery, update]);

  const selectedClient =
    clientFilter === "all" || clientFilter === "unassigned" ? null : clientFilter;
  const assets = useAssets(
    {
      client_id: selectedClient ?? undefined,
      unassigned: clientFilter === "unassigned",
      type,
      status,
      liveness,
      q,
    },
    version,
  );

  function onSaved() {
    setVersion((v) => v + 1);
    onChange();
  }

  return (
    <section className="flex min-h-0 min-w-0 flex-1 flex-col">
      <div className="flex flex-wrap items-center gap-2 border-b p-3">
        <div className="relative min-w-48 flex-1">
          <Search className="absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Buscar por valor, plataforma o notas"
            className="pl-8 font-mono text-xs"
            aria-label="Buscar activos"
          />
        </div>
        <Select
          value={type ?? ALL}
          onValueChange={(v) => update({ type: v as AssetType | typeof ALL })}
        >
          <SelectTrigger className="w-52" aria-label="Filtrar por tipo">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={ALL}>Todos los tipos</SelectItem>
            {ASSET_TYPES.map((t) => {
              const Icon = ASSET_TYPE_META[t].icon;
              return (
                <SelectItem key={t} value={t}>
                  <Icon /> {ASSET_TYPE_META[t].label}
                </SelectItem>
              );
            })}
          </SelectContent>
        </Select>
        <Select
          value={status ?? ALL}
          onValueChange={(v) => update({ status: v as AssetStatus | typeof ALL })}
        >
          <SelectTrigger className="w-44" aria-label="Filtrar por estado">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={ALL}>Todos los estados</SelectItem>
            {ASSET_STATUSES.map((s) => (
              <SelectItem key={s} value={s}>
                {ASSET_STATUS_META[s].label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Select value={liveness ?? ALL} onValueChange={(v) => update({ liveness: v })}>
          <SelectTrigger className="w-48" aria-label="Filtrar por estado de vida">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={ALL}>En línea o no: todos</SelectItem>
            {LIVENESS_FILTERS.map((f) => (
              <SelectItem key={f.value} value={f.value}>
                {f.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <span className="font-mono text-xs text-muted-foreground">
          {assets.total.toLocaleString("es-ES")} {assets.total === 1 ? "activo" : "activos"}
        </span>
        <Button className="ml-auto" onClick={() => setCreating(true)}>
          <Plus /> Nuevo activo
        </Button>
      </div>

      {assets.error ? (
        <p className="p-3 text-sm text-destructive">
          Error al cargar activos: {assets.error.message}
        </p>
      ) : (
        <AssetsTable
          items={assets.items}
          hasMore={assets.hasMore}
          loading={assets.loading}
          onLoadMore={assets.loadMore}
          onStatusChanged={onSaved}
        />
      )}

      <AssetFormDialog
        open={creating}
        onOpenChange={setCreating}
        clients={clients}
        defaultClientId={selectedClient}
        onSaved={onSaved}
      />
    </section>
  );
}
