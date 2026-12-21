import { useEffect, useState } from "react";
import { Check, CheckCheck, Crosshair, Loader2, Sparkles, X } from "lucide-react";
import { Link } from "react-router";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { defang } from "@/lib/utils";
import { iocsApi } from "@/services/iocs";
import type { Ioc, IocKey, IocSuggestion } from "@/types/iocs";

import { useCan } from "../auth/authContext";
import { ToolIcon } from "../tools/ToolIcon";
import { IOC_DEFANG_TYPES, IOC_TYPE_LABELS, TLP_META, iocKey } from "./iocMeta";

/**
 * Botón «IOCs» de la cabecera del activo. Abre una ventana con:
 * - los IOCs ya marcados en el activo (con su TLP y en cuántos otros activos aparecen), que se
 *   pueden desmarcar;
 * - los IOCs propuestos: valores técnicos que han encontrado las herramientas (IPs del DNS, URL
 *   raíz, indicadores de kit, destinos de los datos, dominios hermanos del certificado, archivos y
 *   paneles de dirbuster) y que aún no están marcados. Nunca se marcan solos: el analista los acepta.
 * El botón muestra cuántos hay marcados y, resaltado, cuántos propuestos.
 */
export function AssetIocsButton({
  assetId,
  iocs,
  reloadKey,
  toolNames,
  onChange,
}: {
  assetId: string;
  iocs: Ioc[] | null;
  /** Cambia cuando cambian el activo o sus IOCs: se vuelven a pedir las propuestas. */
  reloadKey: string;
  toolNames: Record<string, string>;
  onChange: () => void;
}) {
  const [suggestions, setSuggestions] = useState<IocSuggestion[] | null>(null);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const canWrite = useCan("ioc.write");

  useEffect(() => {
    const controller = new AbortController();
    iocsApi
      .suggestions(assetId, controller.signal)
      .then(setSuggestions)
      .catch(() => {
        if (!controller.signal.aborted) setSuggestions([]);
      });
    return () => controller.abort();
  }, [assetId, reloadKey]);

  async function run(busyKey: string, action: () => Promise<unknown>) {
    setBusy(busyKey);
    setError(null);
    try {
      await action();
      onChange();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(null);
    }
  }

  const accept = (keys: IocKey[] | undefined, busyKey: string) =>
    run(busyKey, () => iocsApi.acceptSuggestions(assetId, keys));
  const unmark = (ioc: Ioc) => run(`unmark-${ioc.id}`, () => iocsApi.unmark(ioc.id, assetId));

  const marked = iocs?.length ?? 0;
  const proposed = suggestions?.length ?? 0;

  return (
    <>
      <Button size="sm" className="h-8" onClick={() => setOpen(true)}>
        <Crosshair className="size-4" />
        IOCs
        <Badge
          variant="secondary"
          className="ml-0.5 px-1.5 text-[11px]"
          title={`${marked} marcado${marked === 1 ? "" : "s"}`}
        >
          {marked}
        </Badge>
        {proposed > 0 && (
          <Badge
            className="gap-0.5 border-transparent bg-warning px-1.5 text-[11px] text-black"
            title={`${proposed} propuesto${proposed === 1 ? "" : "s"}`}
          >
            <Sparkles className="size-3" />+{proposed}
          </Badge>
        )}
      </Button>
      <Dialog open={open} onOpenChange={(o) => busy === null && setOpen(o)}>
        <DialogContent className="sm:max-w-2xl">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <Crosshair className="size-4 text-muted-foreground" />
              IOCs del activo
              <Link
                to="/iocs"
                className="ml-auto mr-6 text-xs font-normal text-primary hover:underline"
              >
                Ver todos los IOCs
              </Link>
            </DialogTitle>
            <DialogDescription>
              Los marcados en este activo y los que proponen las herramientas. También se marcan con
              el botón <Crosshair className="inline size-3" /> IOC de «Detalles».
            </DialogDescription>
          </DialogHeader>

          <div className="grid max-h-[70vh] gap-5 overflow-y-auto pr-1">
            {/* IOCs marcados */}
            <section className="grid gap-2">
              <h3 className="flex items-center gap-2 text-sm font-medium">
                <Crosshair className="size-4 text-muted-foreground" />
                Marcados ({marked})
              </h3>
              {!iocs && <Loader2 className="size-4 animate-spin text-muted-foreground" />}
              {iocs?.length === 0 && (
                <p className="text-sm text-muted-foreground">Ningún IOC marcado en este activo.</p>
              )}
              {iocs && iocs.length > 0 && (
                <ul className="grid gap-1.5">
                  {iocs.map((ioc) => {
                    const here = ioc.sightings.find((s) => s.asset_id === assetId);
                    const others = ioc.sightings.length - (here ? 1 : 0);
                    const key = `unmark-${ioc.id}`;
                    return (
                      <li
                        key={ioc.id}
                        className="flex min-w-0 flex-wrap items-center gap-2 rounded-md border px-2.5 py-1.5 text-xs"
                      >
                        <Badge variant="secondary">{IOC_TYPE_LABELS[ioc.type]}</Badge>
                        <span className="min-w-0 font-mono break-all">
                          {IOC_DEFANG_TYPES.has(ioc.type) ? defang(ioc.value) : ioc.value}
                        </span>
                        <Badge
                          variant="outline"
                          className={TLP_META[ioc.tlp].className}
                          title={TLP_META[ioc.tlp].description}
                        >
                          {TLP_META[ioc.tlp].label}
                        </Badge>
                        {here?.context && (
                          <span className="text-muted-foreground">{here.context}</span>
                        )}
                        {others > 0 && (
                          <Link
                            to={`/iocs?q=${encodeURIComponent(ioc.value)}`}
                            className="text-primary hover:underline"
                            title="Ver en qué otros activos aparece"
                          >
                            también en {others} activo{others === 1 ? "" : "s"}
                          </Link>
                        )}
                        {canWrite && (
                          <Button
                            variant="ghost"
                            size="icon"
                            className="ml-auto size-6"
                            disabled={busy !== null}
                            onClick={() => void unmark(ioc)}
                            aria-label="Desmarcar en este activo"
                            title="Desmarcar en este activo"
                          >
                            {busy === key ? <Loader2 className="animate-spin" /> : <X />}
                          </Button>
                        )}
                      </li>
                    );
                  })}
                </ul>
              )}
            </section>

            {/* IOCs propuestos */}
            <section className="grid gap-2">
              <div className="flex items-center gap-2">
                <h3 className="flex items-center gap-2 text-sm font-medium">
                  <Sparkles className="size-4 text-warning" />
                  Propuestos ({proposed})
                </h3>
                {canWrite && proposed > 0 && (
                  <Button
                    size="sm"
                    variant="outline"
                    className="ml-auto h-7"
                    disabled={busy !== null}
                    onClick={() => void accept(undefined, "all")}
                  >
                    {busy === "all" ? (
                      <Loader2 className="size-3.5 animate-spin" />
                    ) : (
                      <CheckCheck className="size-3.5" />
                    )}
                    Marcar todos
                  </Button>
                )}
              </div>
              <p className="text-xs text-muted-foreground">
                Lo que han encontrado las herramientas y aún no es IOC. No se marca solo: elige qué
                marcar (con el TLP por defecto de la configuración; se cambia en la página IOCs).
              </p>
              {!suggestions && <Loader2 className="size-4 animate-spin text-muted-foreground" />}
              {suggestions?.length === 0 && (
                <p className="text-sm text-muted-foreground">No hay IOCs propuestos.</p>
              )}
              {suggestions && suggestions.length > 0 && (
                <ul className="grid gap-1.5">
                  {suggestions.map((s) => {
                    const key = iocKey(s.type, s.value);
                    return (
                      <li
                        key={key}
                        className="flex items-start gap-2 rounded-md border px-2.5 py-1.5"
                      >
                        <div className="grid min-w-0 flex-1 gap-0.5">
                          <div className="flex min-w-0 items-center gap-1.5">
                            <Badge variant="secondary" className="shrink-0 text-[11px]">
                              {IOC_TYPE_LABELS[s.type]}
                            </Badge>
                            <span className="truncate font-mono text-xs" title={s.value}>
                              {IOC_DEFANG_TYPES.has(s.type) ? defang(s.value) : s.value}
                            </span>
                          </div>
                          <span className="flex items-center gap-1 text-[11px] text-muted-foreground">
                            <ToolIcon toolKey={s.source} className="size-3 shrink-0" />
                            <span className="truncate">
                              {toolNames[s.source] ?? s.source} · {s.context}
                            </span>
                          </span>
                        </div>
                        {canWrite && (
                          <Button
                            size="sm"
                            variant="ghost"
                            className="h-7 shrink-0"
                            disabled={busy !== null}
                            onClick={() => void accept([{ type: s.type, value: s.value }], key)}
                          >
                            {busy === key ? (
                              <Loader2 className="size-3.5 animate-spin" />
                            ) : (
                              <Check className="size-3.5" />
                            )}
                            Marcar
                          </Button>
                        )}
                      </li>
                    );
                  })}
                </ul>
              )}
            </section>
          </div>
          {error && <p className="text-xs text-destructive">{error}</p>}
        </DialogContent>
      </Dialog>
    </>
  );
}
