import { useEffect, useState } from "react";
import { ChevronLeft, ChevronRight, ChevronUp, Loader2, Play, Repeat } from "lucide-react";
import { Link } from "react-router";

import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { formatUtc } from "@/lib/utils";
import { assetsApi } from "@/services/assets";
import type { ToolRead, ToolRun } from "@/types/tools";

import { ToolRunBadge } from "./ToolRunBadge";
import { VpsMark } from "./VpsMark";
import { vpsBlocked, vpsBlockedReason, type VpsStatus } from "./vpsStatus";
import { ToolIcon } from "./ToolIcon";
import { outputLabel, scheduleLabel, TRIGGER_LABELS } from "./toolMeta";

interface AssetToolTileProps {
  assetId: string;
  tool: ToolRead;
  /** Hay una ejecución de esta herramienta en cola o en curso. */
  activeRun: boolean;
  /** Cambia cuando hay que recargar (nueva ejecución, polling…). */
  refreshKey: unknown;
  onRunStarted: () => void;
  /** Salida de la herramienta si toca al objetivo (VPS o directa); si no, no se indica. */
  vps?: VpsStatus;
  /** Reservar la línea de la salida aunque esta herramienta no la tenga, para que las cabeceras
   * de todas las tarjetas tengan el mismo alto y queden alineadas. */
  reserveVpsLine?: boolean;
}

/**
 * Herramienta aplicable al activo: ejecución manual, número de ejecuciones y resultados de
 * todas ellas, paginados de uno en uno (de la más reciente a la más antigua).
 */
export function AssetToolTile({
  assetId,
  tool,
  activeRun,
  refreshKey,
  onRunStarted,
  vps,
  reserveVpsLine = false,
}: AssetToolTileProps) {
  const [page, setPage] = useState(0);
  const [run, setRun] = useState<ToolRun | null>(null);
  const [total, setTotal] = useState<number | null>(null);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Se conserva al cambiar de página para comparar los datos de distintas ejecuciones.
  const [showOutput, setShowOutput] = useState(false);
  const busy = starting || activeRun;

  useEffect(() => {
    let cancelled = false;
    assetsApi
      .toolRuns(assetId, { tool_key: tool.key, limit: 1, offset: page })
      .then((res) => {
        if (cancelled) return;
        setTotal(res.total);
        setRun(res.items[0] ?? null);
        // La página quedó fuera de rango (p. ej. tras borrar ejecuciones): volver a la última.
        if (!res.items[0] && page > 0 && res.total > 0) setPage(res.total - 1);
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(err instanceof Error ? err.message : String(err));
      });
    return () => {
      cancelled = true;
    };
  }, [assetId, tool.key, page, refreshKey]);

  async function execute() {
    setStarting(true);
    setError(null);
    try {
      await assetsApi.runTool(assetId, tool.key);
      setPage(0);
      onRunStarted();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setStarting(false);
    }
  }

  // Número cronológico de la ejecución mostrada: la más reciente es la n.º `total`.
  const runNumber = total !== null ? total - page : 0;

  return (
    <Card className="h-full gap-0 py-0">
      <CardContent className="grid grid-cols-1 content-start gap-4 p-4">
        <div className="flex items-center gap-3">
          <div className="flex size-9 shrink-0 items-center justify-center rounded-md bg-primary/15 text-primary">
            <ToolIcon toolKey={tool.key} className="size-4" />
          </div>
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-medium">{tool.name}</p>
            <p className="text-xs text-muted-foreground">
              {total === null
                ? "…"
                : `${total.toLocaleString("es-ES")} ${total === 1 ? "ejecución" : "ejecuciones"}`}
              {!tool.config.enabled && " · Desactivada"}
            </p>
            {/* Líneas de alto fijo: las cabeceras de todas las tarjetas miden lo mismo. */}
            <div className="mt-1 flex h-5 min-w-0 items-center">
              <ScheduleBadge tool={tool} />
            </div>
            {(vps || reserveVpsLine) && (
              <div className="mt-1 flex h-5 min-w-0 items-center">
                {vps && <VpsMark status={vps} toolName={tool.name} className="whitespace-nowrap" />}
              </div>
            )}
          </div>
          <Button
            size="sm"
            variant="outline"
            disabled={!tool.config.enabled || busy || vpsBlocked(vps)}
            title={vpsBlockedReason(vps)}
            onClick={() => void execute()}
          >
            {busy ? <Loader2 className="animate-spin" /> : <Play />}
            Ejecutar
          </Button>
        </div>

        {error && <p className="text-sm text-destructive">{error}</p>}

        {total === 0 && (
          <p className="text-sm text-muted-foreground">Todavía no se ha ejecutado.</p>
        )}

        {run && total !== null && total > 0 && (
          <div className="grid gap-3 border-t pt-3">
            <div className="flex items-center gap-2">
              <h4 className="text-xs font-medium text-muted-foreground">
                Ejecución {runNumber} de {total}
                {page === 0 && " · la más reciente"}
              </h4>
              <div className="ml-auto flex items-center gap-1">
                <Button
                  variant="ghost"
                  size="icon"
                  className="size-7"
                  disabled={page >= total - 1}
                  onClick={() => setPage((p) => p + 1)}
                  aria-label="Ejecución anterior"
                  title="Ejecución anterior"
                >
                  <ChevronLeft />
                </Button>
                <Button
                  variant="ghost"
                  size="icon"
                  className="size-7"
                  disabled={page === 0}
                  onClick={() => setPage((p) => p - 1)}
                  aria-label="Ejecución siguiente"
                  title="Ejecución siguiente"
                >
                  <ChevronRight />
                </Button>
              </div>
            </div>

            <dl className="grid grid-cols-[auto_1fr] items-center gap-x-4 gap-y-2 text-sm">
              <dt className="text-xs text-muted-foreground">Fecha (UTC)</dt>
              <dd className="flex flex-wrap items-center gap-x-2">
                <span className="font-mono text-xs">
                  {formatUtc(run.finished_at ?? run.created_at)}
                </span>
                <span className="text-xs text-muted-foreground">{TRIGGER_LABELS[run.trigger]}</span>
              </dd>
              <dt className="text-xs text-muted-foreground">Resultado</dt>
              <dd>
                <ToolRunBadge status={run.status} />
              </dd>
            </dl>

            {run.error && <p className="text-sm text-destructive">{run.error}</p>}

            {run.output && Object.keys(run.output).length > 0 && (
              <div className="grid gap-2">
                <button
                  type="button"
                  onClick={() => setShowOutput((o) => !o)}
                  aria-expanded={showOutput}
                  className="flex w-fit items-center gap-1 rounded-md px-1.5 py-1 -mx-1.5 text-xs font-medium text-primary hover:bg-primary/10"
                >
                  <ChevronRight
                    className={`size-3.5 transition-transform ${showOutput ? "rotate-90" : ""}`}
                  />
                  {showOutput ? "Ocultar datos obtenidos" : "Ver datos obtenidos"}
                </button>
                {showOutput && (
                  <dl className="grid gap-2 rounded-md bg-muted/40 p-3">
                    {Object.entries(run.output).map(([key, value]) => (
                      <div key={key} className="grid gap-0.5">
                        <dt className="text-xs text-muted-foreground">{outputLabel(key)}</dt>
                        <dd className="min-w-0 font-mono text-xs break-words">
                          {formatOutput(value)}
                        </dd>
                      </div>
                    ))}
                    {/* Segundo control al final: con resultados largos el de arriba queda fuera de la vista. */}
                    <button
                      type="button"
                      onClick={() => setShowOutput(false)}
                      className="-mb-1 flex w-fit items-center gap-1 justify-self-end rounded-md px-1.5 py-1 text-xs font-medium text-primary hover:bg-primary/10"
                    >
                      <ChevronUp className="size-3.5" />
                      Ocultar
                    </button>
                  </dl>
                )}
              </div>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}

/** Si la herramienta se ejecuta periódicamente y cada cuánto (se configura en Herramientas). */
function ScheduleBadge({ tool }: { tool: ToolRead }) {
  const hours = tool.config.enabled ? tool.config.schedule_interval_hours : null;
  return (
    <Link
      to={`/tools?${new URLSearchParams({ q: tool.name }).toString()}`}
      className={
        hours
          ? "inline-flex min-w-0 max-w-full items-center gap-1 whitespace-nowrap rounded-full bg-primary/15 px-1.5 py-0.5 text-[11px] text-primary hover:bg-primary/25"
          : "inline-flex min-w-0 max-w-full items-center gap-1 whitespace-nowrap text-[11px] text-muted-foreground hover:text-foreground"
      }
      title={
        hours
          ? `Se lanza sola sobre los activos no descartados que no la hayan ejecutado en las últimas ${hours} h. Cambiar en Herramientas.`
          : "No se ejecuta periódicamente. Configurar en Herramientas."
      }
    >
      <Repeat className="size-3 shrink-0" />
      <span className="truncate">
        {hours ? `Periódica · ${scheduleLabel(hours)}` : "Sin ejecución periódica"}
      </span>
    </Link>
  );
}

function formatOutput(value: unknown): string {
  if (value === null || value === undefined || value === "") return "—";
  if (Array.isArray(value)) return value.length ? value.map(String).join(", ") : "—";
  if (typeof value === "string" && /^\d{4}-\d{2}-\d{2}T/.test(value)) return formatUtc(value);
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}
