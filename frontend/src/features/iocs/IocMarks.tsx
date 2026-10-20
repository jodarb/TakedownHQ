import { createContext, useContext, useState, type ReactNode } from "react";
import { Crosshair, Loader2 } from "lucide-react";

import { cn } from "@/lib/utils";
import { iocsApi } from "@/services/iocs";
import type { Ioc, IocType } from "@/types/iocs";

import { useCan } from "../auth/authContext";
import { iocKey, TLP_META } from "./iocMeta";

interface IocMarksValue {
  assetId: string;
  /** IOCs del activo por `iocKey`. */
  marked: Map<string, Ioc>;
  toggle: (type: IocType, value: string, context: string) => Promise<void>;
}

const IocMarksContext = createContext<IocMarksValue | null>(null);

/**
 * IOCs marcados en un activo, para los botones «IOC» de su detalle. Fuera de este proveedor los
 * botones no se muestran (los componentes de campo se pueden usar sin él).
 */
export function IocMarksProvider({
  assetId,
  iocs,
  onChange,
  children,
}: {
  assetId: string;
  iocs: Ioc[];
  /** Se llama tras marcar o desmarcar, para recargar los IOCs del activo. */
  onChange: () => void;
  children: ReactNode;
}) {
  const marked = new Map(iocs.map((i) => [iocKey(i.type, i.value), i]));

  async function toggle(type: IocType, value: string, context: string) {
    const existing = marked.get(iocKey(type, value));
    if (existing) await iocsApi.unmark(existing.id, assetId);
    else await iocsApi.mark({ type, value, asset_id: assetId, context });
    onChange();
  }

  return (
    <IocMarksContext.Provider value={{ assetId, marked, toggle }}>
      {children}
    </IocMarksContext.Provider>
  );
}

/** Botón para marcar o desmarcar un valor del activo como IOC. */
export function IocToggle({
  type,
  value,
  context,
  className,
}: {
  type: IocType;
  value: string;
  /** Dónde se ve el valor en el activo («Hosting», «DNS · NS»…). */
  context: string;
  className?: string;
}) {
  const ctx = useContext(IocMarksContext);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const canWrite = useCan("ioc.write");
  if (!ctx) return null;
  const ioc = ctx.marked.get(iocKey(type, value));
  // Sin permiso para marcar IOCs: solo la marca de los ya marcados, sin botón.
  if (!canWrite) {
    if (!ioc) return null;
    return (
      <span
        className={cn(
          "inline-flex shrink-0 items-center gap-1 rounded-md border border-destructive bg-destructive px-1.5 py-0.5 font-sans text-[11px] leading-4 font-medium text-white",
          className,
        )}
        title={`Marcado como IOC (${TLP_META[ioc.tlp].label})`}
      >
        <Crosshair className="size-3" />
        IOC
        <span className="opacity-80">· {TLP_META[ioc.tlp].label.replace("TLP:", "")}</span>
      </span>
    );
  }

  async function onClick() {
    if (!ctx) return;
    setBusy(true);
    setError(null);
    try {
      await ctx.toggle(type, value, context);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <button
      type="button"
      onClick={() => void onClick()}
      disabled={busy}
      className={cn(
        // Recuadro con tono rojizo: marcar un IOC es señalar algo peligroso.
        "inline-flex shrink-0 items-center gap-1 rounded-md border px-1.5 py-0.5 font-sans text-[11px] leading-4 font-medium transition-colors",
        ioc
          ? "border-destructive bg-destructive text-white hover:bg-destructive/85"
          : "border-destructive/40 bg-destructive/10 text-destructive hover:border-destructive/70 hover:bg-destructive/20",
        error && "ring-2 ring-destructive/50",
        className,
      )}
      title={
        error ??
        (ioc
          ? `Marcado como IOC (${TLP_META[ioc.tlp].label}). Pulsa para desmarcarlo en este activo.`
          : "Marcar como IOC")
      }
      aria-pressed={!!ioc}
    >
      {busy ? <Loader2 className="size-3 animate-spin" /> : <Crosshair className="size-3" />}
      IOC
      {/* Ya marcado: su TLP («AMBER», «RED»…). */}
      {ioc && <span className="opacity-80">· {TLP_META[ioc.tlp].label.replace("TLP:", "")}</span>}
    </button>
  );
}
