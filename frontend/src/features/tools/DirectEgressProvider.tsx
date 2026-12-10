import { useCallback, useMemo, useRef, useState, type ReactNode } from "react";
import { TriangleAlert } from "lucide-react";
import { Link } from "react-router";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { defang } from "@/lib/utils";
import { assetsApi } from "@/services/assets";
import { casesApi } from "@/services/cases";
import { toolsApi } from "@/services/tools";
import { vpsApi } from "@/services/vps";
import type {
  AssetCreate,
  AssetRead,
  AssetStatus,
  AssetStatusUpdate,
  AssetType,
} from "@/types/assets";
import type { ToolRead } from "@/types/tools";

import { settingsPath } from "../settings/settingsLinks";
import { useAppSettings } from "../settings/useAppSettings";
import { ASSET_STATUS_META } from "../assets/assetStatuses";
import { inactivityText } from "./periodic";
import { scheduleLabel } from "./toolMeta";
import {
  autoDirectTools,
  CLOSURE_STATUSES,
  DirectEgressContext,
  type AutoChoice,
  type AutoTrigger,
  type DirectEgressApi,
  type DirectEgressRequest,
} from "./directEgress";

type Pending =
  | { kind: "manual"; request: DirectEgressRequest; vpsConfigured: boolean | null }
  | {
      kind: "auto";
      trigger: AutoTrigger;
      target: string;
      tools: string[];
      vpsConfigured: boolean | null;
    }
  | { kind: "closure"; target: string; status: AssetStatus; tools: string[] }
  | { kind: "case"; target: string; status: AssetStatus; pending: number };

async function isVpsConfigured(): Promise<boolean | null> {
  try {
    return (await vpsApi.get()).configured;
  } catch {
    return null;
  }
}

/**
 * Nada que toque al objetivo sale por la IP del servidor sin permiso expreso del usuario. Se monta
 * una vez para toda la app y pregunta, cada vez y sin «no volver a preguntar»:
 * - antes de cada acción manual que toca al objetivo sin VPS («Ejecutar», «Buscar rutas»,
 *   «Capturar»);
 * - al dar de alta un activo o cambiarlo de estado, si eso lanzaría solas herramientas que tocan al
 *   objetivo sin VPS (y sin permiso propio en su configuración): lanzarlas por la IP del servidor,
 *   hacer la acción sin ellas o cancelar.
 * La configuración de herramientas y del VPS se lee en el momento de preguntar.
 */
export function DirectEgressProvider({ children }: { children: ReactNode }) {
  const [pending, setPending] = useState<Pending | null>(null);
  const inactivityDays = useAppSettings()?.schedule_inactivity_days;
  const resolver = useRef<((choice: AutoChoice) => void) | null>(null);

  const ask = useCallback((next: Pending) => {
    resolver.current?.("cancel");
    setPending(next);
    return new Promise<AutoChoice>((resolve) => {
      resolver.current = resolve;
    });
  }, []);

  function close(choice: AutoChoice) {
    resolver.current?.(choice);
    resolver.current = null;
    setPending(null);
  }

  const api = useMemo<DirectEgressApi>(() => {
    /** Herramientas automáticas sin permiso (para cualquiera de los tipos) y, si hay alguna, la
     * respuesta del usuario. */
    async function askAuto(
      types: AssetType[],
      trigger: AutoTrigger,
      target: string,
    ): Promise<AutoChoice> {
      const all = await toolsApi.list();
      const byKey = new Map<string, ToolRead>();
      for (const type of new Set(types)) {
        for (const t of autoDirectTools(all, type, trigger)) byKey.set(t.key, t);
      }
      const tools = [...byKey.values()];
      if (tools.length === 0) return "skip";
      // Si el disparador está en modo periódico, también arranca su periódica en el activo.
      const label = (t: ToolRead) => {
        const hours =
          trigger.kind === "create"
            ? t.config.create_interval_hours
            : (t.config.status_intervals[trigger.status] ?? null);
        return hours ? `${t.name} (y su periódica, ${scheduleLabel(hours).toLowerCase()})` : t.name;
      };
      return ask({
        kind: "auto",
        trigger,
        target,
        tools: tools.map(label),
        vpsConfigured: await isVpsConfigured(),
      });
    }
    async function confirmClosure(target: string, status: AssetStatus, tools: string[]) {
      return (await ask({ kind: "closure", target, status, tools })) === "allow";
    }
    return {
      confirmAuto: askAuto,
      confirmClosure,
      confirm: async (request) =>
        (await ask({ kind: "manual", request, vpsConfigured: await isVpsConfigured() })) ===
        "allow",
      createAsset: async (data: AssetCreate) => {
        const choice = await askAuto([data.type], { kind: "create" }, data.value);
        if (choice === "cancel") return null;
        return assetsApi.create(data, choice === "allow");
      },
      changeStatus: async (asset: AssetRead, data: AssetStatusUpdate) => {
        const trigger = { kind: "status", status: data.status } as const;
        const choice = await askAuto([asset.type], trigger, asset.value);
        if (choice === "cancel") return null;
        const updated = await assetsApi.changeStatus(asset.id, data, choice === "allow");
        if (!CLOSURE_STATUSES.includes(data.status)) return updated;
        // Estado de cierre con periódicas en marcha: ¿apagarlas?
        let result = updated;
        const running = updated.schedules.filter((s) => s.active);
        if (running.length > 0) {
          const all = await toolsApi.list();
          const names = running.map((s) => all.find((t) => t.key === s.tool_key)?.name ?? s.tool_key);
          if (await confirmClosure(asset.value, data.status, names)) {
            result = await assetsApi.stopSchedules(asset.id, "closure");
          }
        }
        // Con el caso abierto: ¿cerrarlo también? (el estado ya ha cambiado: un fallo aquí no lo
        // deshace, solo deja el caso abierto).
        try {
          const open = await casesApi.get(asset.id);
          if (open?.status === "open") {
            const awaiting = open.requests.filter((r) =>
              ["sent", "acknowledged", "no_response"].includes(r.status),
            ).length;
            const closeCase = await ask({
              kind: "case",
              target: asset.value,
              status: data.status,
              pending: awaiting,
            });
            if (closeCase === "allow") {
              await casesApi.update(asset.id, {
                status: "closed",
                close_reason: `El activo pasó a «${ASSET_STATUS_META[data.status].label}»`,
              });
            }
          }
        } catch {
          // Sin caso legible (p. ej. sin conexión): se deja como está.
        }
        return result;
      },
    };
  }, [ask]);

  return (
    <DirectEgressContext value={api}>
      {children}
      <Dialog open={pending !== null} onOpenChange={(open) => !open && close("cancel")}>
        <DialogContent className="sm:max-w-lg">
          {pending?.kind === "manual" && (
            <>
              <DialogHeader>
                <DialogTitle className="flex items-center gap-2">
                  <TriangleAlert className="size-5 text-warning" />
                  Vas a salir por la IP del servidor
                </DialogTitle>
                <DialogDescription>
                  «{pending.request.toolName}» va a conectarse a{" "}
                  <Target value={pending.request.target} /> directamente desde el servidor. El
                  operador del sitio podrá ver su IP y saber que lo estás investigando.
                </DialogDescription>
              </DialogHeader>
              <Reason
                vpsConfigured={pending.vpsConfigured}
                toolName={pending.request.toolName}
              />
              <DialogFooter>
                <Button variant="outline" onClick={() => close("cancel")} autoFocus>
                  Cancelar
                </Button>
                <AllowButton onClick={() => close("allow")}>Salir por la IP del servidor</AllowButton>
              </DialogFooter>
            </>
          )}
          {pending?.kind === "closure" && (
            <>
              <DialogHeader>
                <DialogTitle>¿Apagar las herramientas periódicas?</DialogTitle>
                <DialogDescription>
                  <Target value={pending.target} /> ha pasado a «
                  {ASSET_STATUS_META[pending.status].label}» y tiene periódicas en marcha. Si no
                  las apagas, seguirán ejecutándose hasta que alguien las apague (o tras{" "}
                  {inactivityText(inactivityDays)}).
                </DialogDescription>
              </DialogHeader>
              <ul className="grid gap-1 text-sm">
                {pending.tools.map((name) => (
                  <li key={name} className="font-medium">
                    · {name}
                  </li>
                ))}
              </ul>
              <DialogFooter>
                <Button variant="outline" onClick={() => close("skip")}>
                  Mantenerlas
                </Button>
                <Button onClick={() => close("allow")} autoFocus>
                  Apagarlas
                </Button>
              </DialogFooter>
            </>
          )}
          {pending?.kind === "case" && (
            <>
              <DialogHeader>
                <DialogTitle>¿Cerrar también el caso?</DialogTitle>
                <DialogDescription>
                  <Target value={pending.target} /> ha pasado a «
                  {ASSET_STATUS_META[pending.status].label}» y su caso de takedown sigue abierto.
                  {pending.pending > 0 &&
                    ` Tiene ${pending.pending === 1 ? "una solicitud pendiente" : `${pending.pending} solicitudes pendientes`} de respuesta.`}{" "}
                  Se puede reabrir más adelante.
                </DialogDescription>
              </DialogHeader>
              <DialogFooter>
                <Button variant="outline" onClick={() => close("skip")}>
                  Dejarlo abierto
                </Button>
                <Button onClick={() => close("allow")} autoFocus>
                  Cerrar el caso
                </Button>
              </DialogFooter>
            </>
          )}
          {pending?.kind === "auto" && (
            <>
              <DialogHeader>
                <DialogTitle className="flex items-center gap-2">
                  <TriangleAlert className="size-5 text-warning" />
                  Herramientas automáticas por la IP del servidor
                </DialogTitle>
                <DialogDescription>
                  {pending.trigger.kind === "create" ? (
                    <>
                      Al dar de alta <Target value={pending.target} /> se lanzarán solas
                    </>
                  ) : (
                    <>
                      Al pasar <Target value={pending.target} /> a «
                      {ASSET_STATUS_META[pending.trigger.status].label}» se lanzarán solas
                    </>
                  )}{" "}
                  estas herramientas, que se conectan al objetivo y saldrían por la IP del servidor:
                  el operador del sitio podrá verla.
                </DialogDescription>
              </DialogHeader>
              <ul className="grid gap-1 text-sm">
                {pending.tools.map((name) => (
                  <li key={name} className="font-medium">
                    · {name}
                  </li>
                ))}
              </ul>
              <Reason
                vpsConfigured={pending.vpsConfigured}
                toolName={pending.tools.length === 1 ? pending.tools[0] : undefined}
              />
              <p className="text-xs text-muted-foreground">
                Si eliges no lanzarlas, podrás ejecutarlas luego a mano desde el detalle del activo
                (con este mismo aviso).
              </p>
              <DialogFooter className="gap-2 sm:flex-wrap">
                <Button variant="outline" onClick={() => close("cancel")} autoFocus>
                  Cancelar
                </Button>
                <Button variant="outline" onClick={() => close("skip")}>
                  {pending.trigger.kind === "create" ? "Dar de alta sin ellas" : "Cambiar sin ellas"}
                </Button>
                <AllowButton onClick={() => close("allow")}>
                  {pending.trigger.kind === "create" ? "Dar de alta" : "Cambiar"} y salir por la IP
                  del servidor
                </AllowButton>
              </DialogFooter>
            </>
          )}
        </DialogContent>
      </Dialog>
    </DirectEgressContext>
  );
}

function Target({ value }: { value: string }) {
  return <span className="font-mono break-all text-foreground">{defang(value)}</span>;
}

function AllowButton({ onClick, children }: { onClick: () => void; children: ReactNode }) {
  return (
    <Button className="bg-warning text-black hover:bg-warning/90" onClick={onClick}>
      {children}
    </Button>
  );
}

/** Por qué sale por la IP del servidor, con el enlace para arreglarlo. */
function Reason({ vpsConfigured, toolName }: { vpsConfigured: boolean | null; toolName?: string }) {
  return (
    <div className="rounded-md border border-warning/40 bg-warning/10 p-3 text-sm">
      {vpsConfigured === false ? (
        <>
          No hay ningún VPS de salida configurado.{" "}
          <Link to={settingsPath("vps")} className="font-medium text-primary hover:underline">
            Configurar el VPS de salida
          </Link>
        </>
      ) : (
        <>
          {toolName ? "Esta herramienta no está configurada" : "Estas herramientas no están configuradas"}{" "}
          para salir por el VPS.{" "}
          <Link
            to={settingsPath("herramientas", toolName ?? undefined)}
            className="font-medium text-primary hover:underline"
          >
            Activar «Salir por el VPS»
          </Link>
        </>
      )}
    </div>
  );
}
