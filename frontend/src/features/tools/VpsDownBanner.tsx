import { useCallback, useEffect, useState } from "react";
import { Loader2, ServerOff } from "lucide-react";
import { Link } from "react-router";

import { Button } from "@/components/ui/button";
import { toolsApi } from "@/services/tools";
import { vpsApi } from "@/services/vps";
import type { ToolRead } from "@/types/tools";

import { useCan } from "../auth/authContext";
import { settingsPath } from "../settings/settingsLinks";

/** Cada cuánto se comprueba el VPS (la misma comprobación que hace el worker antes de ejecutar). */
const CHECK_EVERY_MS = 60_000;
/** Problema que el usuario ya ha decidido mantener (por pestaña): no se vuelve a avisar hasta que
 * cambie o el VPS se recupere. */
const DISMISSED_KEY = "takedownhq.vpsDownDismissed";

interface Problem {
  tools: ToolRead[];
  reason: string;
}

function readDismissed(): string | null {
  try {
    return sessionStorage.getItem(DISMISSED_KEY);
  } catch {
    return null;
  }
}

function writeDismissed(value: string | null) {
  try {
    if (value) sessionStorage.setItem(DISMISSED_KEY, value);
    else sessionStorage.removeItem(DISMISSED_KEY);
  } catch {
    // Sin almacenamiento: se volverá a avisar en la siguiente comprobación.
  }
}

/**
 * Aviso global cuando hay herramientas que salen por el VPS y este deja de estar configurado o
 * disponible. Sus ejecuciones fallan (nunca salen por la IP del servidor), así que el usuario decide
 * si desactivarlas hasta revisarlo o mantenerlas (fallarán hasta que el VPS vuelva).
 */
export function VpsDownBanner() {
  const [problem, setProblem] = useState<Problem | null>(null);
  const [dismissed, setDismissed] = useState<string | null>(readDismissed);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Desactivar herramientas es cambiar la configuración: solo admins. El resto solo ve el aviso.
  const canManage = useCan("settings.manage");

  const check = useCallback(async () => {
    try {
      const tools = (await toolsApi.list()).filter(
        (t) => t.config.enabled && t.supports_vps && t.config.use_vps,
      );
      if (tools.length === 0) {
        setProblem(null);
        return;
      }
      const vps = await vpsApi.get();
      if (!vps.configured) {
        setProblem({ tools, reason: "No hay ningún VPS de salida configurado." });
        return;
      }
      const status = await vpsApi.check();
      setProblem(
        status.available
          ? null
          : {
              tools,
              reason: `El VPS de salida no está disponible: ${status.detail ?? "sin detalle"}.`,
            },
      );
    } catch {
      // API caída: ya lo indica el estado de salud de la cabecera.
    }
  }, []);

  useEffect(() => {
    void check();
    const id = setInterval(() => void check(), CHECK_EVERY_MS);
    return () => clearInterval(id);
  }, [check]);

  // Recuperado: la próxima caída vuelve a avisar.
  useEffect(() => {
    if (problem === null && dismissed !== null) {
      setDismissed(null);
      writeDismissed(null);
    }
  }, [problem, dismissed]);

  if (!problem) return null;
  const signature = `${problem.tools.map((t) => t.key).join(",")}|${problem.reason}`;
  if (dismissed === signature) return null;

  function keep() {
    setDismissed(signature);
    writeDismissed(signature);
  }

  async function disable() {
    if (!problem) return;
    setBusy(true);
    setError(null);
    try {
      for (const t of problem.tools) {
        const { updated_at: _, ...config } = t.config;
        await toolsApi.updateConfig(t.key, { ...config, enabled: false });
      }
      await check();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  const names = problem.tools.map((t) => `«${t.name}»`).join(", ");
  const one = problem.tools.length === 1;
  return (
    <div
      role="alert"
      className="flex flex-wrap items-center gap-x-4 gap-y-2 border-b border-warning/40 bg-warning/10 px-4 py-2.5 text-sm sm:px-6"
    >
      <ServerOff className="size-4 shrink-0 text-warning" />
      <p className="min-w-0 flex-1">
        <span className="font-medium">{problem.reason}</span>{" "}
        {one ? `${names} sale` : `${names} salen`} por él: mientras tanto sus ejecuciones fallarán
        (nunca salen por la IP del servidor).{" "}
        {canManage ? (
          <>
            ¿{one ? "Desactivarla" : "Desactivarlas"} hasta revisarlo?{" "}
            <Link to={settingsPath("vps")} className="font-medium text-primary hover:underline">
              Revisar el VPS
            </Link>
          </>
        ) : (
          "Avisa a un admin para que lo revise."
        )}
        {error && <span className="block text-destructive">{error}</span>}
      </p>
      <div className="flex shrink-0 gap-2">
        <Button size="sm" variant="outline" onClick={keep} disabled={busy}>
          {canManage ? (one ? "Mantenerla" : "Mantenerlas") : "Entendido"}
        </Button>
        {canManage && (
          <Button
            size="sm"
            className="bg-warning text-black hover:bg-warning/90"
            onClick={() => void disable()}
            disabled={busy}
          >
            {busy && <Loader2 className="animate-spin" />}
            {one ? "Desactivarla" : "Desactivarlas"}
          </Button>
        )}
      </div>
    </div>
  );
}
