import type { ReactNode } from "react";

import { Badge } from "@/components/ui/badge";
import { defang } from "@/lib/utils";
import type { HostingEntry } from "@/types/assets";

interface HostingFieldProps {
  hosting: HostingEntry[] | null;
  /** Marca de la herramienta que fijó el valor (ToolMarker). */
  marker?: ReactNode;
}

/** IPs del dominio con su red y contacto de abuso; marca las que son de un CDN. */
export function HostingField({ hosting, marker }: HostingFieldProps) {
  if (hosting === null) {
    return (
      <span className="flex flex-wrap items-center gap-2">
        <span className="text-muted-foreground">Sin analizar</span>
        {marker}
      </span>
    );
  }
  if (hosting.length === 0) {
    return (
      <span className="flex flex-wrap items-center gap-2">
        <span className="font-medium text-warning">Sin IPs</span>
        <span className="text-xs text-muted-foreground">(no resuelve)</span>
        {marker}
      </span>
    );
  }
  // Agrupadas por red: varias IPs del mismo proveedor (típico en CDN) se muestran juntas.
  const groups = new Map<string, HostingEntry[]>();
  for (const h of hosting) {
    const key = [h.cdn, h.org ?? h.as_name, h.asn, h.country, h.abuse_email].join("|");
    groups.set(key, [...(groups.get(key) ?? []), h]);
  }

  return (
    <div className="grid gap-2">
      {marker && <span className="flex">{marker}</span>}
      <ul className="grid gap-3">
        {[...groups.entries()].map(([key, entries]) => {
          const h = entries[0] as HostingEntry;
          return (
            <li key={key} className="grid gap-1">
              <span className="flex flex-wrap items-center gap-2">
                <span className="text-sm">{h.org ?? h.as_name ?? "Red desconocida"}</span>
                {h.cdn && (
                  <Badge variant="outline" className="border-transparent bg-info/15 text-info">
                    CDN · {h.cdn}
                  </Badge>
                )}
              </span>
              <span className="text-xs text-muted-foreground">
                {[
                  h.asn ? `AS${h.asn}` : null,
                  h.country,
                  `${entries.length} IP${entries.length === 1 ? "" : "s"}`,
                ]
                  .filter(Boolean)
                  .join(" · ")}
              </span>
              <span className="flex flex-wrap gap-x-3 gap-y-0.5 font-mono text-xs">
                {entries.map((e) => (
                  <span key={e.ip} title={e.cidr ?? undefined}>
                    {defang(e.ip)}
                  </span>
                ))}
              </span>
              {h.abuse_email && (
                <span className="font-mono text-xs text-muted-foreground">
                  abuse: {h.abuse_email}
                </span>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
