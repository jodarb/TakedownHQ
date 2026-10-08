import { useState, type ReactNode } from "react";
import { ChevronRight } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { defang } from "@/lib/utils";

/** Orden de presentación (el mismo que consulta la herramienta). */
const RECORD_ORDER = ["A", "AAAA", "CNAME", "MX", "NS", "TXT", "SOA", "CAA"];
/** Tipos cuyos valores son IPs o nombres de host: se muestran defanged. */
const DEFANG_TYPES = new Set(["A", "AAAA", "CNAME", "MX", "NS"]);

interface DnsRecordsFieldProps {
  records: Record<string, string[]> | null;
  /** Marca de la herramienta que fijó el valor (ToolMarker). */
  marker?: ReactNode;
}

/** Resumen de registros DNS por tipo; al pulsarlo se despliega la tabla con los valores. */
export function DnsRecordsField({ records, marker }: DnsRecordsFieldProps) {
  const [open, setOpen] = useState(false);

  if (records === null) {
    return (
      <span className="flex flex-wrap items-center gap-2">
        <span className="text-muted-foreground">Sin analizar</span>
        {marker}
      </span>
    );
  }

  const types = Object.keys(records).sort((a, b) => order(a) - order(b) || a.localeCompare(b));

  if (types.length === 0) {
    return (
      <span className="flex flex-wrap items-center gap-2">
        <span className="font-medium text-warning">No resuelve</span>
        <span className="text-xs text-muted-foreground">(NXDOMAIN o sin registros)</span>
        {marker}
      </span>
    );
  }

  return (
    <div className="grid gap-2">
      <span className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={() => setOpen((o) => !o)}
          aria-expanded={open}
          title={open ? "Ocultar registros" : "Ver registros"}
          className="flex flex-wrap items-center gap-x-1.5 gap-y-1 rounded-md text-left font-medium text-primary underline-offset-4 hover:underline"
        >
          <ChevronRight
            className={`size-3.5 shrink-0 transition-transform ${open ? "rotate-90" : ""}`}
          />
          {types.map((t, i) => (
            <span key={t} className="whitespace-nowrap">
              {t} <span className="font-mono text-xs">{records[t]?.length ?? 0}</span>
              {i < types.length - 1 && <span className="text-muted-foreground"> ·</span>}
            </span>
          ))}
        </button>
        {marker}
      </span>

      {open && (
        <dl className="grid max-h-80 grid-cols-[auto_1fr] gap-x-3 gap-y-2 overflow-y-auto rounded-md border bg-muted/30 p-2">
          {types.map((t) => (
            <div key={t} className="contents">
              <dt>
                <Badge variant="secondary" className="font-mono">
                  {t}
                </Badge>
              </dt>
              <dd className="grid min-w-0 gap-0.5 font-mono text-xs">
                {(records[t] ?? []).map((v) => (
                  <span key={v} className="break-all">
                    {DEFANG_TYPES.has(t) ? defang(v) : v}
                  </span>
                ))}
              </dd>
            </div>
          ))}
        </dl>
      )}
    </div>
  );
}

function order(type: string): number {
  const i = RECORD_ORDER.indexOf(type);
  return i === -1 ? RECORD_ORDER.length : i;
}
