import { Fragment, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useVirtualizer } from "@tanstack/react-virtual";
import { ChevronDown, ChevronUp, Loader2, Repeat, TimerOff } from "lucide-react";
import { Link, useLocation } from "react-router";

import { Checkbox } from "@/components/ui/checkbox";
import { cn, defang, formatUtc, formatUtcDate } from "@/lib/utils";
import type { AssetRead, AssetSort, AssetToolSchedule, SortOrder } from "@/types/assets";
import type { ToolRead } from "@/types/tools";

import { assetPeriodic, describeSchedule } from "../tools/periodic";

import { ASSET_COLUMNS, assetColumns, statusAlert, type AssetColumnKey } from "./assetColumns";
import { AssetStatusMenu } from "./AssetStatusMenu";
import { ASSET_STATUS_META } from "./assetStatuses";
import { CopyButton } from "./CopyButton";
import { LivenessCell } from "./liveness";
import { ASSET_TYPE_META } from "./assetTypes";

const ROW_HEIGHT = 40;
// La casilla de selección y las columnas configuradas (Configuración → General). Los anchos se
// calculan según el contenido cargado (assetColumns) y son fijos: si sobra espacio, queda a la derecha.
const COLUMNS = "grid items-center gap-2 px-3";

/** Primer orden al pulsar una columna: las fechas, de la más reciente a la más antigua. */
const FIRST_ORDER: Record<AssetSort, SortOrder> = {
  number: "desc",
  type: "asc",
  value: "asc",
  status: "asc",
  liveness: "asc",
  platform: "asc",
  client: "asc",
  ticket: "asc",
  detected_at: "desc",
  requested_at: "desc",
  taken_down_at: "desc",
  whois_created_at: "desc",
  created_at: "desc",
};

interface AssetsTableProps {
  items: AssetRead[];
  hasMore: boolean;
  loading: boolean;
  onLoadMore: () => void;
  onStatusChanged: () => void;
  sort: AssetSort;
  order: SortOrder;
  onSort: (sort: AssetSort, order: SortOrder) => void;
  /** Activos seleccionados para las acciones en masa (por id). */
  selected: ReadonlySet<string>;
  /** Sin acciones en masa permitidas (lector), no hay casillas (la columna se queda vacía). */
  selectable: boolean;
  onToggle: (asset: AssetRead, checked: boolean) => void;
  /** Marca o desmarca todos los cargados. */
  onToggleAll: (checked: boolean) => void;
  /** Catálogo de herramientas con su configuración: para la marca de herramientas periódicas. */
  tools: ToolRead[];
  /** Columnas a mostrar, en orden (tras la casilla de selección). */
  columnKeys: AssetColumnKey[];
}

export function AssetsTable({
  items,
  hasMore,
  loading,
  onLoadMore,
  onStatusChanged,
  sort,
  order,
  onSort,
  selected,
  selectable,
  onToggle,
  onToggleAll,
  tools,
  columnKeys,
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
  // Se mide con las fuentes de la tabla: se recalcula cuando terminan de cargar.
  const [fontsReady, setFontsReady] = useState(false);
  useEffect(() => {
    let cancelled = false;
    void document.fonts.ready.then(() => !cancelled && setFontsReady(true));
    return () => {
      cancelled = true;
    };
  }, []);
  const columns = useMemo(() => {
    void fontsReady; // Dependencia: con las fuentes cargadas cambian las medidas.
    return { gridTemplateColumns: assetColumns(items, columnKeys) };
  }, [items, columnKeys, fontsReady]);
  const checkedCount = items.filter((a) => selected.has(a.id)).length;
  const allChecked = items.length > 0 && checkedCount === items.length;
  const someChecked = checkedCount > 0;
  const lastIndex = virtualItems.at(-1)?.index ?? -1;

  useEffect(() => {
    if (lastIndex >= items.length - 1 && hasMore && !loading) onLoadMore();
  }, [lastIndex, items.length, hasMore, loading, onLoadMore]);

  return (
    <div ref={scrollRef} className="relative min-h-0 flex-1 overflow-auto">
      <div className="min-w-fit">
        <div
          role="row"
          className={cn(
            COLUMNS,
            "sticky top-0 z-10 border-b bg-background py-2 text-xs font-medium text-muted-foreground",
          )}
          style={columns}
        >
          {selectable ? (
            <Checkbox
              checked={allChecked ? true : someChecked ? "indeterminate" : false}
              onCheckedChange={(v) => onToggleAll(v === true)}
              disabled={items.length === 0}
              aria-label="Seleccionar todos los activos cargados"
              title="Seleccionar todos los cargados"
            />
          ) : (
            <span />
          )}
          {columnKeys.map((key) => {
            const { label, title, sort: sortKey } = ASSET_COLUMNS[key];
            if (key === "periodic")
              return (
                <span key={key} className="flex justify-center" title={title}>
                  <Repeat className="size-3.5" aria-label={label} />
                </span>
              );
            return sortKey ? (
              <SortHeader
                key={key}
                label={label}
                title={title}
                active={sort === sortKey}
                order={order}
                onClick={() =>
                  onSort(
                    sortKey,
                    sort === sortKey ? (order === "asc" ? "desc" : "asc") : FIRST_ORDER[sortKey],
                  )
                }
              />
            ) : (
              <span key={key} className="truncate" title={title}>
                {label}
              </span>
            );
          })}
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
                className={cn(
                  COLUMNS,
                  "group absolute inset-x-0 cursor-pointer border-b border-border/50 hover:bg-accent/50",
                  asset && selected.has(asset.id) && "bg-primary/5",
                  // Reactivado: estaba retirado y ha vuelto. Fila resaltada (fondo y barra roja a
                  // la izquierda) hasta que el analista le cambie el estado.
                  asset?.status === "reactivated" &&
                    !asset.status_suggestion &&
                    "bg-destructive/10 shadow-[inset_3px_0_0_var(--destructive)] hover:bg-destructive/15",
                  // Posible caída: una regla del ciclo de vida sugiere «Retirado». Fila en verde
                  // hasta que el analista le cambie el estado.
                  asset?.status_suggestion === "taken_down" &&
                    "bg-success/10 shadow-[inset_3px_0_0_var(--success)] hover:bg-success/15",
                  // Otra sugerencia de una regla: fila en azul.
                  asset?.status_suggestion &&
                    asset.status_suggestion !== "taken_down" &&
                    "bg-info/10 shadow-[inset_3px_0_0_var(--info)] hover:bg-info/15",
                )}
                style={{
                  ...columns,
                  height: row.size,
                  transform: `translateY(${row.start}px)`,
                }}
              >
                {asset ? (
                  <AssetRow
                    asset={asset}
                    backSearch={search}
                    onStatusChanged={onStatusChanged}
                    checked={selected.has(asset.id)}
                    selectable={selectable}
                    onToggle={(checked) => onToggle(asset, checked)}
                    tools={tools}
                    columnKeys={columnKeys}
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

/**
 * Cabecera ordenable: las dos flechas se ven siempre (apagadas), para que se note que se puede
 * ordenar; en la columna activa se ilumina la del sentido actual (arriba = ascendente).
 */
function SortHeader({
  label,
  title,
  active,
  order,
  onClick,
}: {
  label: ReactNode;
  title?: string;
  active: boolean;
  order: SortOrder;
  onClick: () => void;
}) {
  const lit = "text-primary";
  const dim = "text-muted-foreground/35";
  return (
    <button
      type="button"
      onClick={onClick}
      title={title ? `${title}. Pulsa para ordenar` : "Pulsa para ordenar"}
      aria-sort={active ? (order === "asc" ? "ascending" : "descending") : "none"}
      className={cn(
        "flex min-w-0 items-center gap-1 text-left hover:text-foreground",
        active && "text-foreground",
      )}
    >
      <span className="truncate">{label}</span>
      <span className="flex shrink-0 flex-col -space-y-1.5" aria-hidden>
        <ChevronUp className={cn("size-3", active && order === "asc" ? lit : dim)} />
        <ChevronDown className={cn("size-3", active && order === "desc" ? lit : dim)} />
      </span>
    </button>
  );
}

interface AssetRowProps {
  asset: AssetRead;
  /** Filtros de la lista, para volver a ellos desde el detalle. */
  backSearch: string;
  onStatusChanged: () => void;
  checked: boolean;
  selectable: boolean;
  onToggle: (checked: boolean) => void;
  tools: ToolRead[];
  columnKeys: AssetColumnKey[];
}

function AssetRow({
  asset,
  backSearch,
  onStatusChanged,
  checked,
  selectable,
  onToggle,
  tools,
  columnKeys,
}: AssetRowProps) {
  const meta = ASSET_TYPE_META[asset.type];
  const Icon = meta.icon;
  const shown = meta.defang ? defang(asset.value) : asset.value;

  function cell(key: AssetColumnKey): ReactNode {
    switch (key) {
      case "number":
        return (
          <span className="font-mono text-xs text-muted-foreground" title="ID del activo">
            #{asset.number}
          </span>
        );
      case "periodic":
        return <PeriodicMark tools={tools} asset={asset} />;
      case "type":
        return (
          <span className="flex min-w-0 items-center gap-2 text-xs">
            <Icon className="size-4 shrink-0 text-primary" />
            <span className="truncate">{meta.label}</span>
          </span>
        );
      case "value":
        return (
          <span className="flex min-w-0 items-center gap-1.5">
            <span className="truncate font-mono text-xs" title={shown}>
              {shown}
            </span>
            <CopyButton
              value={asset.value}
              className="relative z-10 opacity-0 group-hover:opacity-100 focus-visible:opacity-100"
            />
          </span>
        );
      case "status":
        return (
          <span className="relative z-10 w-fit">
            <AssetStatusMenu asset={asset} onChanged={onStatusChanged} />
          </span>
        );
      case "alert":
        return (
          <span className="flex min-w-0 items-center">
            <StatusAlert asset={asset} />
          </span>
        );
      case "liveness":
        // ¿Sigue en línea? (herramienta liveness): motivo y hora en el tooltip.
        return <LivenessCell asset={asset} />;
      case "platform":
        return <span className="truncate text-xs text-muted-foreground">{asset.platform ?? "—"}</span>;
      case "client":
        return (
          <span className="truncate text-xs">
            {asset.client?.name ?? <span className="text-muted-foreground">Sin cliente</span>}
          </span>
        );
      case "ticket":
        return asset.ticket ? (
          <span className="truncate text-xs" title={asset.ticket}>
            {asset.ticket}
          </span>
        ) : (
          <span className="text-xs text-muted-foreground">—</span>
        );
      case "detected_at":
      case "requested_at":
      case "taken_down_at":
      case "whois_created_at":
      case "created_at":
        return <DateCell iso={asset[key]} />;
    }
  }

  return (
    <>
      {/* Enlace que cubre toda la fila; los controles van por encima con z-10. */}
      <Link
        to={`/assets/${asset.id}`}
        state={{ back: backSearch }}
        className="absolute inset-0 rounded-sm focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
        aria-label={`Ver detalle de ${shown}`}
      />
      {selectable ? (
        <Checkbox
          checked={checked}
          onCheckedChange={(v) => onToggle(v === true)}
          className="relative z-10"
          aria-label={`Seleccionar ${shown}`}
        />
      ) : (
        <span />
      )}
      {columnKeys.map((key) => (
        <Fragment key={key}>{cell(key)}</Fragment>
      ))}
    </>
  );
}

/**
 * Columna «Aviso», en texto (no icono, para que se entienda sin leyenda):
 * - «Posible caída» (verde): una regla del ciclo de vida sugiere «Retirado».
 * - «Sugiere <estado>» (azul): otra sugerencia de una regla.
 * - «Vuelve tras retirada» (rojo): reactivado, estaba retirado y ha vuelto a estar en línea.
 * La sugerencia manda sobre la marca de reactivado. La regla y el motivo, en el tooltip.
 */
function StatusAlert({ asset }: { asset: AssetRead }) {
  const alert = statusAlert(asset);
  if (!alert) return null;
  const title =
    alert.kind === "back"
      ? `Estaba retirado y ha vuelto a estar en línea${asset.liveness_reason ? ` (${asset.liveness_reason})` : ""}. Requiere atención.`
      : `Regla «${asset.status_suggestion_rule ?? "?"}»${asset.status_suggestion_reason ? `: ${asset.status_suggestion_reason}` : ""}. Revísalo y pásalo a «${asset.status_suggestion ? ASSET_STATUS_META[asset.status_suggestion].label : ""}».`;
  return (
    <span
      className={cn(
        "shrink-0 rounded-sm border px-1.5 py-0.5 text-[11px] font-medium whitespace-nowrap",
        alert.kind === "down" && "border-success/40 bg-success/15 text-success",
        alert.kind === "suggest" && "border-info/40 bg-info/15 text-info",
        alert.kind === "back" && "border-destructive/40 bg-destructive/15 text-destructive",
      )}
      title={title}
    >
      {alert.label}
    </span>
  );
}

/**
 * Marca de periódicas del activo, siempre visible: muy tenue si no tiene ninguna, círculo verde si
 * alguna se ejecuta sola, círculo amarillo si las que tiene en marcha están en pausa (herramienta
 * inactiva, activo descartado o saldrían por la IP del servidor sin permiso) y reloj tachado si
 * solo tiene periódicas apagadas. Detalle en el tooltip.
 */
function PeriodicMark({ tools, asset }: { tools: ToolRead[]; asset: AssetRead }) {
  const { active, paused, stopped } = assetPeriodic(tools, asset);
  const name = (key: string) => tools.find((t) => t.key === key)?.name ?? key;
  const section = (title: string, list: AssetToolSchedule[]) =>
    list.length > 0
      ? [title, ...list.map((s) => `· ${name(s.tool_key)}: ${describeSchedule(s).toLowerCase()}`)].join("\n")
      : null;
  const title =
    [
      section("Periódicas en marcha:", active),
      section("En pausa (herramienta inactiva, activo descartado o sin permiso para salir):", paused),
      section("Apagadas:", stopped),
    ]
      .filter(Boolean)
      .join("\n\n") || "Sin herramientas periódicas";
  // En marcha o en pausa: círculo relleno de color, para que destaque a simple vista frente a los
  // activos sin periódicas (solo el contorno del icono, muy apagado).
  const icon =
    active.length > 0 ? (
      <span className="flex size-[18px] items-center justify-center rounded-full bg-success text-background">
        <Repeat className="size-3" strokeWidth={2.75} aria-label="Con periódicas en marcha" />
      </span>
    ) : paused.length > 0 ? (
      <span className="flex size-[18px] items-center justify-center rounded-full bg-warning text-background">
        <Repeat className="size-3" strokeWidth={2.75} aria-label="Periódicas en pausa" />
      </span>
    ) : stopped.length > 0 ? (
      <TimerOff className="size-3.5 text-muted-foreground" aria-label="Periódicas apagadas" />
    ) : (
      <Repeat className="size-3 text-muted-foreground/25" aria-label="Sin periódicas" />
    );
  return (
    <span className="relative z-10 flex items-center justify-center" title={title}>
      {icon}
    </span>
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
