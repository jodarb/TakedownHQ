import { useCallback, useMemo, useRef, useState, type ReactNode } from "react";
import { Ban, TriangleAlert } from "lucide-react";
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
import { settingsApi } from "@/services/settings";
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
import { CASE_STATUS_META, caseResolution, isOpen } from "../cases/caseMeta";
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
  | { kind: "blocked"; request: DirectEgressRequest; vpsConfigured: boolean | null }
  | {
      kind: "auto";
      trigger: AutoTrigger;
      target: string;
      tools: string[];
      vpsConfigured: boolean | null;
    }
  | { kind: "closure"; target: string; status: AssetStatus; tools: string[] }
  | { kind: "case"; target: string; status: AssetStatus; open: number; sent: number };

/** Si la configuración general permite salir por la IP del servidor. Si no se puede leer, se trata
 * como permitida: el backend la comprueba igualmente y rechaza la acción. */
async function isDirectEgressAllowed(): Promise<boolean> {
  try {
    return (await settingsApi.get()).allow_direct_egress;
  } catch {
    return true;
  }
}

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
 *
 * Si la configuración general no permite salir por la IP del servidor (`allow_direct_egress`), las
 * acciones manuales no se pueden aceptar (se explica por qué y cómo usar el VPS) y el alta o el
 * cambio de estado no preguntan: el backend no lanza esas herramientas.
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
      if (tools.length === 0 || !(await isDirectEgressAllowed())) return "skip";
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
      confirm: async (request) => {
        const [allowed, vpsConfigured] = await Promise.all([
          isDirectEgressAllowed(),
          isVpsConfigured(),
        ]);
        const kind = allowed ? "manual" : "blocked";
        return (await ask({ kind, request, vpsConfigured })) === "allow";
      },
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
        // Con casos abiertos: ¿resolverlos también? Retirado → con éxito; Descartado → sin éxito
        // (el estado ya ha cambiado: un fallo aquí no lo deshace, solo deja los casos abiertos).
        try {
          const open = (await casesApi.forAsset(asset.id)).filter((c) => isOpen(c.status));
          if (open.length > 0) {
            const resolveCases = await ask({
              kind: "case",
              target: asset.value,
              status: data.status,
              open: open.length,
              sent: open.filter((c) => c.status === "sent").length,
            });
            if (resolveCases === "allow") {
              for (const c of open) {
                await casesApi.update(asset.id, c.id, {
                  status: caseResolution(data.status),
                  note: `El activo pasó a «${ASSET_STATUS_META[data.status].label}»`,
                });
              }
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
          {pending?.kind === "blocked" && (
            <>
              <DialogHeader>
                <DialogTitle className="flex items-center gap-2">
                  <Ban className="size-5 text-destructive" />
                  Salida por la IP del servidor desactivada
                </DialogTitle>
                <DialogDescription>
                  «{pending.request.toolName}» se conectaría a{" "}
                  <Target value={pending.request.target} /> directamente desde el servidor, y la
                  configuración general no lo permite. Solo puede salir por el VPS.
                </DialogDescription>
              </DialogHeader>
              <Reason
                vpsConfigured={pending.vpsConfigured}
                toolName={pending.request.toolName}
              />
              <DialogFooter>
                <Button variant="outline" onClick={() => close("cancel")} autoFocus>
                  Cerrar
                </Button>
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
                <DialogTitle>
                  {pending.open === 1
                    ? "¿Resolver también el caso?"
                    : "¿Resolver también los casos?"}
                </DialogTitle>
                <DialogDescription>
                  <Target value={pending.target} /> ha pasado a «
                  {ASSET_STATUS_META[pending.status].label}» y{" "}
                  {pending.open === 1
                    ? "tiene un caso de takedown abierto."
                    : `tiene ${pending.open} casos de takedown abiertos.`}
                  {pending.sent > 0 &&
                    ` ${pending.sent === 1 ? "Uno está enviado" : `${pending.sent} están enviados`} y a la espera del proveedor.`}{" "}
                  {pending.open === 1 ? "Quedaría" : "Quedarían"} como «
                  {CASE_STATUS_META[caseResolution(pending.status)].label}». El estado se puede
                  cambiar después en cada caso.
                </DialogDescription>
              </DialogHeader>
              <DialogFooter>
                <Button variant="outline" onClick={() => close("skip")}>
                  {pending.open === 1 ? "Dejarlo abierto" : "Dejarlos abiertos"}
                </Button>
                <Button onClick={() => close("allow")} autoFocus>
                  {pending.open === 1 ? "Resolver el caso" : `Resolver los ${pending.open} casos`}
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
