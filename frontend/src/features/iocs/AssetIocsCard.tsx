import { useState } from "react";
import { Crosshair, Loader2, X } from "lucide-react";
import { Link } from "react-router";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { defang } from "@/lib/utils";
import { iocsApi } from "@/services/iocs";
import type { Ioc } from "@/types/iocs";

import { useCan } from "../auth/authContext";
import { IOC_DEFANG_TYPES, IOC_TYPE_LABELS, TLP_META } from "./iocMeta";

/**
 * IOCs marcados en el activo con los botones «IOC» de «Detalles» (IPv4, IPv6 y URL raíz), con su
 * TLP y en cuántos otros activos aparecen. Se gestionan en detalle en la página IOCs.
 */
export function AssetIocsCard({
  assetId,
  iocs,
  onChange,
}: {
  assetId: string;
  iocs: Ioc[] | null;
  onChange: () => void;
}) {
  const [error, setError] = useState<string | null>(null);
  const canWrite = useCan("ioc.write");

  async function unmark(ioc: Ioc) {
    setError(null);
    try {
      await iocsApi.unmark(ioc.id, assetId);
      onChange();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-sm">
          <Crosshair className="size-4 text-muted-foreground" />
          IOCs{iocs && iocs.length > 0 ? ` (${iocs.length})` : ""}
          <Link to="/iocs" className="ml-auto text-xs font-normal text-primary hover:underline">
            Ver todos los IOCs
          </Link>
        </CardTitle>
      </CardHeader>
      <CardContent className="grid gap-3">
        <p className="text-xs text-muted-foreground">
          Se marcan con el botón <Crosshair className="inline size-3" /> IOC de «Detalles», junto a
          las IPv4, las IPv6 y la URL raíz del dominio.
        </p>
        {error && <p className="text-xs text-destructive">{error}</p>}

        {!iocs && <Loader2 className="size-4 animate-spin text-muted-foreground" />}
        {iocs?.length === 0 && (
          <p className="text-sm text-muted-foreground">Ningún IOC marcado en este activo.</p>
        )}
        {iocs && iocs.length > 0 && (
          <ul className="grid max-h-80 gap-1.5 overflow-y-auto pr-1">
            {iocs.map((ioc) => {
              const here = ioc.sightings.find((s) => s.asset_id === assetId);
              const others = ioc.sightings.length - (here ? 1 : 0);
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
                  {here?.context && <span className="text-muted-foreground">{here.context}</span>}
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
                      onClick={() => void unmark(ioc)}
                      aria-label="Desmarcar en este activo"
                      title="Desmarcar en este activo"
                    >
                      <X />
                    </Button>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
