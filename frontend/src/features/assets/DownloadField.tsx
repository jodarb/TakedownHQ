import { useEffect, useState } from "react";
import { Loader2 } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { defangText } from "@/lib/utils";
import { assetsApi } from "@/services/assets";
import type { ToolRun } from "@/types/tools";

import { IocToggle } from "../iocs/IocMarks";

/** Ejecuciones recientes que se miran para encontrar la última correcta. */
const RECENT_RUNS = 5;

/**
 * «Contenido descargable» en «Detalles» de una URL: si la última comprobación correcta de la
 * herramienta «download» encontró un fichero, su tipo real, nombre, tamaño y SHA-256 (con su botón
 * IOC); si no, el motivo. El fichero está en Evidencias.
 */
export function DownloadField({ assetId, refreshKey }: { assetId: string; refreshKey: unknown }) {
  const [run, setRun] = useState<ToolRun | null | undefined>(undefined);

  useEffect(() => {
    let cancelled = false;
    assetsApi
      .toolRuns(assetId, { tool_key: "download", limit: RECENT_RUNS })
      .then((res) => {
        if (!cancelled) setRun(res.items.find((r) => r.status === "success") ?? null);
      })
      .catch(() => {
        if (!cancelled) setRun(null);
      });
    return () => {
      cancelled = true;
    };
  }, [assetId, refreshKey]);

  if (run === undefined) return <Loader2 className="size-4 animate-spin text-muted-foreground" />;
  if (run === null) return <span className="text-muted-foreground">Sin comprobar</span>;

  const out = run.output ?? {};
  const text = (key: string) => (typeof out[key] === "string" ? (out[key] as string) : null);
  if (!out.is_file) {
    return (
      <span className="text-muted-foreground">
        No{text("note") && <> · {defangText(text("note") ?? "")}</>}
      </span>
    );
  }

  const filename = text("filename");
  const sha256 = text("sha256");
  return (
    <span className="grid gap-1">
      <span className="flex flex-wrap items-center gap-1.5">
        <Badge variant="outline" className="border-transparent bg-destructive/15 text-destructive">
          Sí
        </Badge>
        <span>{text("kind") ?? text("mime") ?? "Fichero"}</span>
        {text("size_label") && (
          <span className="font-mono text-xs text-muted-foreground">{text("size_label")}</span>
        )}
        {out.macros === true && (
          <Badge variant="outline" className="border-transparent bg-warning/15 text-warning">
            Con macros
          </Badge>
        )}
      </span>
      {filename && (
        <span className="font-mono text-xs break-all text-muted-foreground">
          {defangText(filename)}
        </span>
      )}
      {sha256 ? (
        <span className="flex flex-wrap items-center gap-1.5">
          <span className="font-mono text-xs break-all" title="SHA-256">
            {sha256}
          </span>
          <IocToggle
            type="hash_sha256"
            value={sha256}
            context={`Contenido descargable · ${filename ?? text("kind") ?? "fichero"}`}
          />
        </span>
      ) : (
        text("note") && <span className="text-xs text-warning">{text("note")}</span>
      )}
    </span>
  );
}
