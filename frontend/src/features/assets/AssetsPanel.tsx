import { useEffect, useMemo, useState } from "react";
import { Download, Plus, Search } from "lucide-react";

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
import { settingsApi } from "@/services/settings";
import { toolsApi } from "@/services/tools";
import type { AssetQuery, AssetRead, AssetStatus, AssetType } from "@/types/assets";
import type { ToolRead } from "@/types/tools";

import { useAuth } from "../auth/authContext";
import { AssetFormDialog } from "./AssetFormDialog";
import { BulkActionsBar } from "./BulkActions";
import { visibleColumns } from "./assetColumns";
import { AssetExportDialog } from "./AssetExportDialog";
import { AssetsTable } from "./AssetsTable";
import { ASSET_STATUSES, ASSET_STATUS_META } from "./assetStatuses";
import { ASSET_TYPES, ASSET_TYPE_META } from "./assetTypes";
import { LIVENESS_FILTERS } from "./livenessFilters";
import { DEFAULT_ORDER, DEFAULT_SORT, useAssetFilters } from "./useAssetFilters";
import { useAssets } from "./useAssets";

const ALL = "all";

interface AssetsPanelProps {
  clients: ClientRead[];
  /** Se llama tras crear, editar o eliminar (p. ej. para refrescar contadores). */
  onChange: () => void;
}

export function AssetsPanel({ clients, onChange }: AssetsPanelProps) {
  const {
    client: clientFilter,
    type,
    status,
    liveness,
    q: urlQuery,
    sort = DEFAULT_SORT,
    order = DEFAULT_ORDER,
    update,
  } = useAssetFilters();
  // Seleccionados para las acciones en masa (se conservan al cargar más páginas o reordenar; se
  // vacían al cambiar los filtros).
  const [selected, setSelected] = useState<Map<string, AssetRead>>(() => new Map());
  const { can } = useAuth();
  const canWrite = can("asset.write");
  // Casillas de selección solo si puede hacer alguna acción en masa (un lector, ninguna).
  const canBulk = canWrite || can("tool.run") || can("asset.delete");
  const [query, setQuery] = useState(urlQuery);
  const [version, setVersion] = useState(0);
  // Configuración de herramientas, para la marca de periódicas de cada fila.
  const [tools, setTools] = useState<ToolRead[]>([]);
  useEffect(() => {
    toolsApi
      .list()
      .then(setTools)
      .catch(() => setTools([]));
  }, [version]);
  // Columnas de la lista: las elige un admin en Configuración → General. Hasta que cargan (o si
  // falla la carga), todas.
  const [columnConfig, setColumnConfig] = useState<string[] | null>(null);
  useEffect(() => {
    settingsApi
      .get()
      .then((s) => setColumnConfig(s.asset_list_columns))
      .catch(() => setColumnConfig(null));
  }, []);
  const columnKeys = useMemo(() => visibleColumns(columnConfig), [columnConfig]);
  const [creating, setCreating] = useState(false);
  const q = useDebouncedValue(query.trim());

  // La búsqueda se escribe en la URL tras el debounce, no en cada pulsación.
  useEffect(() => {
    if (q !== urlQuery) update({ q });
  }, [q, urlQuery, update]);

  const selectedClient =
    clientFilter === "all" || clientFilter === "unassigned" ? null : clientFilter;
  const listQuery: AssetQuery = {
    client_id: selectedClient ?? undefined,
    unassigned: clientFilter === "unassigned",
    type,
    status,
    liveness,
    q,
    sort,
    order,
  };
  const assets = useAssets(listQuery, version);
  const [exporting, setExporting] = useState(false);

  useEffect(() => {
    setSelected(new Map());
  }, [clientFilter, type, status, liveness, q]);

  function toggle(asset: AssetRead, checked: boolean) {
    setSelected((prev) => {
      const next = new Map(prev);
      if (checked) next.set(asset.id, asset);
      else next.delete(asset.id);
      return next;
    });
  }

  function toggleAll(checked: boolean) {
    setSelected((prev) => {
      const next = new Map(prev);
      for (const a of assets.items) {
        if (checked) next.set(a.id, a);
        else next.delete(a.id);
      }
      return next;
    });
  }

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
            placeholder="Buscar por ID (#12), valor, plataforma o notas"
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
        <span className="ml-auto flex items-center gap-2">
          <Button
            variant="outline"
            onClick={() => setExporting(true)}
            disabled={assets.total === 0}
            title="Exportar a CSV los activos con los filtros actuales"
          >
            <Download /> Exportar
          </Button>
          {canWrite && (
            <Button onClick={() => setCreating(true)}>
              <Plus /> Nuevo activo
            </Button>
          )}
        </span>
      </div>

      {selected.size > 0 && canBulk && (
        <BulkActionsBar
          selected={[...selected.values()]}
          clients={clients}
          onDone={() => {
            setSelected(new Map());
            onSaved();
          }}
          onClear={() => setSelected(new Map())}
        />
      )}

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
          sort={sort}
          order={order}
          onSort={(s, o) =>
            // El orden por defecto no se escribe en la URL.
            update(
              s === DEFAULT_SORT && o === DEFAULT_ORDER
                ? { sort: undefined, order: undefined }
                : { sort: s, order: o },
            )
          }
          selected={new Set(selected.keys())}
          selectable={canBulk}
          onToggle={toggle}
          onToggleAll={toggleAll}
          tools={tools}
          columnKeys={columnKeys}
        />
      )}

      <AssetExportDialog
        open={exporting}
        onOpenChange={setExporting}
        query={listQuery}
        total={assets.total}
        visibleColumns={columnKeys}
      />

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
