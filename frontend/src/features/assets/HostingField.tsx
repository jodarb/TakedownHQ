import { useState, type ReactNode } from "react";

import { Badge } from "@/components/ui/badge";
import { defang } from "@/lib/utils";
import type { HostingEntry } from "@/types/assets";

/** IPs que se muestran por bloque antes de «+N IPs». */
const SHOWN_IPS = 3;

interface HostingFieldProps {
  hosting: HostingEntry[] | null;
  /** Nombre del proveedor del catálogo por ASN: tiene prioridad sobre el de RDAP. */
  providerByAsn?: Map<number, string>;
  /** Marca de la herramienta que fijó el valor (ToolMarker). */
  marker?: ReactNode;
}

interface HostingGroup {
  key: string;
  name: string;
  asn: number | null;
  country: string | null;
  cdn: string | null;
  abuse: string[];
  entries: HostingEntry[];
}

/** Objeto *maintainer* de RIPE («RAIOLANETWORKS-MNT»): no es el nombre de la organización. */
function isMaintainer(name: string): boolean {
  return /-MNT$/i.test(name.trim());
}

/** «RaiolaNetworks - Raiola Networks S.L., ES» → «Raiola Networks S.L.» (como as_org del backend). */
function asOrg(asName: string): string {
  const name = asName.split(" - ").slice(1).join(" - ").trim() || asName.trim();
  return name.replace(/,\s*[A-Z]{2}$/, "").trim();
}

/** Un bloque por ASN (o por IP si no hay ASN), con un único nombre, país y contactos de abuso. */
function groupByAsn(hosting: HostingEntry[], providerByAsn?: Map<number, string>): HostingGroup[] {
  const groups = new Map<string, HostingEntry[]>();
  for (const h of hosting) {
    const key = h.asn ? `as${h.asn}` : `ip${h.ip}`;
    groups.set(key, [...(groups.get(key) ?? []), h]);
  }
  return [...groups.entries()]
    .map(([key, entries]) => {
      const first = entries[0] as HostingEntry;
      // Nombre: catálogo → organización de RDAP (sin maintainers) → nombre del AS → IP.
      const org = entries.map((e) => e.org).find((o) => o && !isMaintainer(o));
      const asName = entries.map((e) => e.as_name).find(Boolean);
      const name =
        (first.asn ? providerByAsn?.get(first.asn) : undefined) ??
        org ??
        (asName ? asOrg(asName) : undefined) ??
        "Red desconocida";
      return {
        key,
        name,
        asn: first.asn,
        country: entries.map((e) => e.country).find(Boolean) ?? null,
        cdn: entries.map((e) => e.cdn).find(Boolean) ?? null,
        abuse: [...new Set(entries.map((e) => e.abuse_email).filter((a): a is string => !!a))],
        entries,
      };
    })
    .sort((a, b) => b.entries.length - a.entries.length);
}

/** Hosting del activo agrupado por ASN: proveedor, AS y país, sus IPs y el contacto de abuso. */
export function HostingField({ hosting, providerByAsn, marker }: HostingFieldProps) {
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

  return (
    <div className="grid gap-2">
      {marker && <span className="flex">{marker}</span>}
      <ul className="grid gap-3">
        {groupByAsn(hosting, providerByAsn).map((g) => (
          <HostingBlock key={g.key} group={g} />
        ))}
      </ul>
    </div>
  );
}

function HostingBlock({ group: g }: { group: HostingGroup }) {
  const [expanded, setExpanded] = useState(false);
  const shown = expanded ? g.entries : g.entries.slice(0, SHOWN_IPS);
  const hidden = g.entries.length - shown.length;

  return (
    <li className="grid gap-1">
      <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <span className="text-sm font-medium">{g.name}</span>
        {g.cdn && (
          <Badge variant="outline" className="border-transparent bg-info/15 text-info">
            CDN · {g.cdn}
          </Badge>
        )}
        <span className="ml-auto text-xs text-muted-foreground">
          {[g.asn ? `AS${g.asn}` : null, g.country].filter(Boolean).join(" · ")}
        </span>
      </span>
      <ul className="grid gap-0.5">
        {shown.map((e) => (
          <li
            key={e.ip}
            className="flex items-center gap-2 font-mono text-xs"
            title={[e.network, e.cidr].filter(Boolean).join(" · ") || undefined}
          >
            <span>{defang(e.ip)}</span>
            <span className="text-[10px] text-muted-foreground">
              {e.ip.includes(":") ? "IPv6" : "IPv4"}
            </span>
          </li>
        ))}
      </ul>
      {(hidden > 0 || expanded) && g.entries.length > SHOWN_IPS && (
        <button
          type="button"
          onClick={() => setExpanded((x) => !x)}
          className="w-fit text-xs text-primary hover:underline"
        >
          {expanded ? "Ver menos" : `+${hidden} IP${hidden === 1 ? "" : "s"}`}
        </button>
      )}
      {g.abuse.map((a) => (
        <span key={a} className="font-mono text-xs text-muted-foreground">
          abuse: {a}
        </span>
      ))}
    </li>
  );
}
