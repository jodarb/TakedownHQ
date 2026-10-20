import { useEffect, useState } from "react";
import { Check, CheckCheck, Loader2, Sparkles } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { defang } from "@/lib/utils";
import { iocsApi } from "@/services/iocs";
import type { IocKey, IocSuggestion } from "@/types/iocs";

import { useCan } from "../auth/authContext";
import { ToolIcon } from "../tools/ToolIcon";
import { IOC_DEFANG_TYPES, IOC_TYPE_LABELS, iocKey } from "./iocMeta";

/**
 * IOCs propuestos: valores técnicos que han encontrado las herramientas (IPs del DNS, URL raíz,
 * indicadores de kit, destinos de los datos, dominios hermanos del certificado, archivos y paneles
 * de dirbuster) y que aún no están marcados. Nunca se marcan solos: el analista los acepta.
 * No se muestra si no hay propuestas.
 */
export function IocSuggestionsCard({
  assetId,
  reloadKey,
  toolNames,
  onAccepted,
}: {
  assetId: string;
  /** Cambia cuando cambian el activo o sus IOCs: se vuelven a pedir las propuestas. */
  reloadKey: string;
  toolNames: Record<string, string>;
  onAccepted: () => void;
}) {
  const [items, setItems] = useState<IocSuggestion[] | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const canWrite = useCan("ioc.write");

  useEffect(() => {
    const controller = new AbortController();
    iocsApi
      .suggestions(assetId, controller.signal)
      .then(setItems)
      .catch(() => {
        if (!controller.signal.aborted) setItems([]);
      });
    return () => controller.abort();
  }, [assetId, reloadKey]);

  async function accept(keys: IocKey[] | undefined, busyKey: string) {
    setBusy(busyKey);
    setError(null);
    try {
      await iocsApi.acceptSuggestions(assetId, keys);
      onAccepted();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(null);
    }
  }

  if (!items || items.length === 0) return null;

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-sm">
          <Sparkles className="size-4 text-muted-foreground" />
          IOCs propuestos ({items.length})
          {canWrite && (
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
        </CardTitle>
        <p className="text-xs text-muted-foreground">
          Lo que han encontrado las herramientas y aún no es IOC. No se marca solo: elige qué marcar
          (con TLP:AMBER; se cambia en la página IOCs).
        </p>
      </CardHeader>
      <CardContent className="grid gap-2">
        <ul className="grid max-h-80 gap-1.5 overflow-y-auto">
          {items.map((s) => {
            const key = iocKey(s.type, s.value);
            return (
              <li key={key} className="flex items-start gap-2 rounded-md border px-2.5 py-1.5">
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
        {error && <p className="text-xs text-destructive">{error}</p>}
      </CardContent>
    </Card>
  );
}
