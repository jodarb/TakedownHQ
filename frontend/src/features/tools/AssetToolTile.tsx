import { useContext, useEffect, useState } from "react";
import {
  ChevronLeft,
  ChevronRight,
  ChevronUp,
  Hand,
  Loader2,
  Play,
  Repeat,
  TimerOff,
} from "lucide-react";

import { Button } from "@/components/ui/button";
import type { AssetRead, AssetStatus, AssetToolSchedule, AssetType } from "@/types/assets";
import { Card, CardContent } from "@/components/ui/card";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { cn, formatUtc } from "@/lib/utils";
import { assetsApi } from "@/services/assets";
import type { ToolRead, ToolRun } from "@/types/tools";

import { useCan } from "../auth/authContext";
import { DirectEgressContext } from "./directEgress";
import { ToolRunBadge } from "./ToolRunBadge";
import { VpsMark } from "./VpsMark";
import { vpsBlocked, vpsBlockedReason, type VpsStatus } from "./vpsStatus";
import { ToolIcon } from "./ToolIcon";
import { UaModeSelect } from "./UaModeSelect";
import { blocked, describeSchedule } from "./periodic";
import { outputLabel, SCHEDULE_OPTIONS, scheduleLabel, TRIGGER_LABELS } from "./toolMeta";

interface AssetToolTileProps {
  assetId: string;
  /** Tipo del activo: algunas herramientas solo se ejecutan a mano en ciertos tipos. */
  assetType: AssetType;
  /** Valor del activo (a qué se conecta la herramienta), para el aviso de salida directa. */
  assetValue: string;
  /** Periódica de esta herramienta en el activo (asset_tool_schedules), si tiene. */
  schedule?: AssetToolSchedule;
  assetStatus: AssetStatus;
  /** Tras cambiar la periodicidad en el activo (devuelve el activo actualizado). */
  onAssetChanged: (asset: AssetRead) => void;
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
  assetType,
  assetValue,
  schedule,
  assetStatus,
  onAssetChanged,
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
  // Lanzar herramientas y cambiar periódicas: analistas y admins.
  const canRun = useCan("tool.run");
  const busy = starting || activeRun;
  const { confirm: confirmDirect } = useContext(DirectEgressContext);
  // User agents de la ejecución manual: por defecto, los de la configuración de la herramienta.
  const [uaRotation, setUaRotation] = useState(tool.config.ua_rotation);
  useEffect(() => setUaRotation(tool.config.ua_rotation), [tool.config.ua_rotation]);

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
    // Toca al objetivo sin VPS: el usuario confirma cada vez que sale por la IP del servidor.
    if (vps === "direct" && !(await confirmDirect({ toolName: tool.name, target: assetValue }))) {
      return;
    }
    setStarting(true);
    setError(null);
    try {
      await assetsApi.runTool(
        assetId,
        tool.key,
        tool.needs_user_agents ? { ua_rotation: uaRotation } : undefined,
      );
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
              <ScheduleBadge
                tool={tool}
                assetType={assetType}
                assetStatus={assetStatus}
                schedule={schedule}
              />
            </div>
            {(vps || reserveVpsLine) && (
              <div className="mt-1 flex h-5 min-w-0 items-center">
                {vps && <VpsMark status={vps} toolName={tool.name} className="whitespace-nowrap" />}
              </div>
            )}
          </div>
          {canRun && (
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
          )}
        </div>

        {canRun && tool.needs_user_agents && (
          <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
            <span>Al ejecutar:</span>
            <UaModeSelect
              value={uaRotation}
              configured={tool.config.ua_rotation}
              onChange={setUaRotation}
              disabled={busy}
            />
          </div>
        )}

        {!tool.manual_only && !tool.manual_only_types.includes(assetType) && (
          <SchedulePicker
            assetId={assetId}
            assetValue={assetValue}
            tool={tool}
            schedule={schedule}
            vps={vps}
            onAssetChanged={onAssetChanged}
          />
        )}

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
                <span className="text-xs text-muted-foreground">
                  {TRIGGER_LABELS[run.trigger]}
                  {run.actor_name && <> · {run.actor_name}</>}
                </span>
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
                        <dd className="min-w-0 font-mono text-xs break-words whitespace-pre-line">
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

const BADGE = "inline-flex min-w-0 max-w-full items-center gap-1 whitespace-nowrap text-[11px]";

/** Estado de la periódica de esta herramienta en el activo (alto fijo, en la cabecera). */
function ScheduleBadge({
  tool,
  assetType,
  assetStatus,
  schedule,
}: {
  tool: ToolRead;
  assetType: AssetType;
  assetStatus: AssetStatus;
  schedule: AssetToolSchedule | undefined;
}) {
  if (tool.manual_only || tool.manual_only_types.includes(assetType)) {
    return (
      <span
        className={cn(BADGE, "text-muted-foreground")}
        title="En este tipo de activo no tiene disparadores ni ejecución periódica: se lanza con «Ejecutar»."
      >
        <Hand className="size-3 shrink-0" />
        <span className="truncate">Solo a mano</span>
      </span>
    );
  }
  if (!schedule || schedule.interval_hours === null) {
    return (
      <span
        className={cn(BADGE, "text-muted-foreground")}
        title={schedule ? describeSchedule(schedule) : undefined}
      >
        <Repeat className="size-3 shrink-0 opacity-40" />
        <span className="truncate">
          {schedule ? "Desactivada en este activo" : "Sin periódica en este activo"}
        </span>
      </span>
    );
  }
  if (schedule.stopped_at) {
    return (
      <span className={cn(BADGE, "text-muted-foreground")} title={describeSchedule(schedule)}>
        <TimerOff className="size-3 shrink-0" />
        <span className="truncate">Periódica apagada</span>
      </span>
    );
  }
  const paused = assetStatus === "discarded" || blocked(schedule, tool);
  return (
    <span
      className={cn(
        BADGE,
        "rounded-full px-1.5 py-0.5",
        paused ? "bg-warning/15 text-warning" : "bg-success/15 text-success",
      )}
      title={
        paused
          ? `${describeSchedule(schedule)}. En pausa: ${
              assetStatus === "discarded"
                ? "el activo está descartado"
                : "la herramienta está inactiva o saldría por la IP del servidor sin permiso"
            }.`
          : describeSchedule(schedule)
      }
    >
      <Repeat className="size-3 shrink-0" />
      <span className="truncate">
        {paused ? "En pausa" : "Periódica"} · {scheduleLabel(schedule.interval_hours).toLowerCase()}
      </span>
    </span>
  );
}

/**
 * Periodicidad de la herramienta en este activo: según la configuración general (la arrancan los
 * disparadores), cada N horas o desactivada (estas dos tienen prioridad), y apagar la que esté en
 * marcha. Si la herramienta toca al objetivo sin VPS, fijar un intervalo pide permiso para salir
 * por la IP del servidor.
 */
function SchedulePicker({
  assetId,
  assetValue,
  tool,
  schedule,
  vps,
  onAssetChanged,
}: {
  assetId: string;
  assetValue: string;
  tool: ToolRead;
  schedule: AssetToolSchedule | undefined;
  vps: VpsStatus | undefined;
  onAssetChanged: (asset: AssetRead) => void;
}) {
  const { confirm } = useContext(DirectEgressContext);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const canRun = useCan("tool.run");
  const value =
    schedule?.source === "asset"
      ? schedule.interval_hours === null
        ? "off"
        : String(schedule.interval_hours)
      : "inherit";

  async function apply(next: string) {
    setError(null);
    let allowDirect = false;
    if (next !== "inherit" && next !== "off") {
      // Con la salida directa bloqueada en la configuración general, el aviso lo explica y no deja
      // seguir, aunque la herramienta tenga su propio permiso.
      const direct =
        vps === "direct_blocked" ||
        (tool.supports_vps && !tool.config.use_vps && !tool.config.allow_direct);
      if (direct) {
        allowDirect = await confirm({ toolName: `${tool.name} (periódica)`, target: assetValue });
        if (!allowDirect) return;
      }
    }
    setBusy(true);
    try {
      onAssetChanged(
        await assetsApi.setSchedule(
          assetId,
          tool.key,
          next === "inherit" || next === "off"
            ? { mode: next }
            : { mode: "interval", interval_hours: Number(next) },
          allowDirect,
        ),
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function stop(resume = false) {
    setBusy(true);
    setError(null);
    try {
      onAssetChanged(
        resume
          ? await assetsApi.resumeSchedules(assetId, tool.key)
          : await assetsApi.stopSchedules(assetId, "manual", tool.key),
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid gap-1.5 rounded-md bg-muted/30 p-2 text-xs">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-muted-foreground">Periodicidad en este activo</span>
        <Select value={value} onValueChange={(v) => void apply(v)} disabled={busy || !canRun}>
          <SelectTrigger className="h-7 w-52 text-xs" aria-label={`Periodicidad de ${tool.name}`}>
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="inherit" description="La arrancan los disparadores de la herramienta">
              Según configuración general
            </SelectItem>
            {SCHEDULE_OPTIONS.filter((o) => o.hours).map((o) => (
              <SelectItem key={o.label} value={String(o.hours)}>
                {o.label} (en este activo)
              </SelectItem>
            ))}
            <SelectItem value="off" description="Los disparadores no la arrancan en este activo">
              Desactivada en este activo
            </SelectItem>
          </SelectContent>
        </Select>
        {canRun && schedule?.active && (
          <Button
            size="sm"
            variant="ghost"
            className="h-7 px-2 text-xs"
            onClick={() => void stop()}
            disabled={busy}
            title="Apagar la periódica en marcha (se vuelve a arrancar eligiendo un intervalo)"
          >
            <TimerOff /> Apagar
          </Button>
        )}
        {canRun && schedule?.stopped_at && schedule.interval_hours !== null && (
          <Button
            size="sm"
            variant="ghost"
            className="h-7 px-2 text-xs"
            onClick={() => void stop(true)}
            disabled={busy}
            title="Volver a poner en marcha la periódica (la siguiente ejecución, dentro de su intervalo)"
          >
            <Repeat /> Reanudar
          </Button>
        )}
        {busy && <Loader2 className="size-3.5 animate-spin text-muted-foreground" />}
      </div>
      {schedule && schedule.interval_hours !== null && (
        <p className="text-muted-foreground">
          {describeSchedule(schedule)}
          {schedule.active && schedule.next_run_at && (
            <>
              {" "}
              · próxima <span className="font-mono">{formatUtc(schedule.next_run_at)}</span>
            </>
          )}
        </p>
      )}
      {error && <p className="text-destructive">{error}</p>}
    </div>
  );
}

function formatOutput(value: unknown): string {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "boolean") return value ? "Sí" : "No";
  if (Array.isArray(value)) {
    if (!value.length) return "—";
    // Listas de objetos (p. ej. las fuentes de «Reputación»): su resumen o su etiqueta, uno por
    // línea. Las fuentes sin clave de ejecuciones antiguas («disabled») no se muestran.
    if (value.every((v) => v && typeof v === "object")) {
      return value
        .filter((v: Record<string, unknown>) => v.status !== "disabled")
        .map((v: Record<string, unknown>) =>
          String(v.summary ?? v.label ?? JSON.stringify(v)),
        )
        .join("\n");
    }
    return value.map(String).join(", ");
  }
  if (typeof value === "string" && /^\d{4}-\d{2}-\d{2}T/.test(value)) return formatUtc(value);
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}
