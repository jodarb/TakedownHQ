import { Globe, Loader2, Server } from "lucide-react";
import { Link } from "react-router";

import { cn } from "@/lib/utils";

import { settingsPath } from "../settings/settingsLinks";
import { DIRECT_BLOCKED_REASON, type VpsStatus } from "./vpsStatus";

/**
 * Marca de la salida de una herramienta: verde si sale por el VPS y está disponible, roja si sale
 * por el VPS y no lo está (la ejecución fallaría) o si saldría directa y la configuración general
 * no lo permite, gris mientras se comprueba y neutra si sale directa por la IP del servidor.
 * Enlaza a donde se cambia: el VPS o la config de la herramienta.
 */
export function VpsMark({
  status,
  toolName,
  className,
}: {
  status: VpsStatus;
  toolName: string;
  className?: string;
}) {
  const blocked = status === "direct_blocked";
  const direct = status === "direct" || blocked;
  const checking = status === "checking";
  const available = typeof status === "object" && status.available;
  const title = blocked
    ? `${DIRECT_BLOCKED_REASON} Se cambia en la configuración de la herramienta («Salir por el VPS»).`
    : direct
    ? "Salida directa: el objetivo ve la IP del servidor. Se cambia en la configuración de la herramienta («Salir por el VPS»)."
    : checking
      ? "Sale por el VPS · comprobando disponibilidad…"
      : available
        ? "Sale por el VPS · disponible"
        : `Sale por el VPS · no disponible: la ejecución fallaría (${status.detail ?? "sin detalle"})`;
  const to = direct
    ? settingsPath("herramientas", toolName)
    : settingsPath("vps");
  return (
    <Link
      to={to}
      title={title}
      aria-label={title}
      className={cn(
        "inline-flex w-fit items-center gap-1 rounded-full border px-1.5 py-0.5 text-[11px] leading-none font-medium hover:opacity-80",
        ((direct && !blocked) || checking) && "border-border text-muted-foreground",
        blocked && "border-destructive/40 bg-destructive/15 text-destructive",
        !direct && !checking && available && "border-success/40 bg-success/15 text-success",
        !direct &&
          !checking &&
          !available &&
          "border-destructive/40 bg-destructive/15 text-destructive",
        className,
      )}
    >
      {direct ? (
        <Globe className="size-3" />
      ) : checking ? (
        <Loader2 className="size-3 animate-spin" />
      ) : (
        <Server className="size-3" />
      )}
      {direct ? "Salida directa" : "VPS"}
      {blocked && <span className="font-normal">· bloqueada</span>}
      {!direct && !checking && !available && <span className="font-normal">· no disponible</span>}
    </Link>
  );
}
