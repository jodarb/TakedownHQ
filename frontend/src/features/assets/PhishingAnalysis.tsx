import { useState, type ReactNode } from "react";
import { AlertTriangle, ChevronRight } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { cn, defang } from "@/lib/utils";
import type { IocType } from "@/types/iocs";
import type { PhishingAnalysis as Analysis, PhishingField } from "@/types/webCaptures";

import { IocToggle } from "../iocs/IocMarks";

/** Etiquetas de los datos que piden los campos (claves de tools/phishing.py). */
const FIELD_KIND_LABELS: Record<string, string> = {
  password: "Contraseña",
  card: "Tarjeta",
  cvv: "CVV",
  expiry: "Caducidad",
  otp: "Código OTP/SMS",
  id_document: "DNI/NIE",
  iban: "IBAN/cuenta",
  email: "Correo",
  phone: "Teléfono",
  user: "Usuario",
};

/** Tipo de IOC con el que se marca cada indicador de kit. */
const INDICATOR_IOC: Record<string, IocType> = {
  telegram_bot: "telegram_bot",
  telegram_chat: "telegram_chat",
  webhook: "webhook",
  form_service: "url",
  backend_service: "url",
};

/**
 * Análisis de phishing de una captura (herramienta «web»): qué datos pide, adónde los envía e
 * indicadores de kit. Nada se marca como IOC solo: cada hallazgo tiene su botón para que el
 * analista decida.
 */
export function PhishingAnalysis({ analysis: a, host }: { analysis: Analysis; host: string }) {
  const hasFindings =
    a.sensitive.length > 0 || a.data_destinations.length > 0 || a.indicators.length > 0;
  if (!hasFindings && a.forms.length === 0) {
    return <p className="text-xs text-muted-foreground">Sin formularios ni indicadores de kit.</p>;
  }

  return (
    <div className="grid gap-2 rounded-md border bg-muted/30 p-2.5 text-xs">
      {a.sensitive.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5">
          {a.critical.length > 0 && <AlertTriangle className="size-3.5 text-destructive" />}
          <span className="text-muted-foreground">Pide:</span>
          {a.sensitive.map((k) => (
            <Badge
              key={k}
              variant="outline"
              className={cn(
                "border-transparent",
                a.critical.includes(k)
                  ? "bg-destructive/15 text-destructive"
                  : "bg-muted text-muted-foreground",
              )}
            >
              {FIELD_KIND_LABELS[k] ?? k}
            </Badge>
          ))}
        </div>
      )}

      {a.indicators.length > 0 && (
        <div className="grid gap-1">
          <span className="font-medium text-destructive">Indicadores de kit</span>
          {a.indicators.map((i) => (
            <span key={`${i.kind}-${i.value}`} className="flex flex-wrap items-center gap-1.5">
              <Badge variant="secondary">{i.label}</Badge>
              <span className="font-mono break-all">{defang(i.value)}</span>
              <IocToggle
                type={INDICATOR_IOC[i.kind] ?? "other"}
                value={i.value}
                context={`Web · ${host} · ${i.label}`}
              />
              <span className="w-full truncate pl-1 text-muted-foreground" title={i.source}>
                en {defang(i.source)}
              </span>
            </span>
          ))}
        </div>
      )}

      {a.data_destinations.length > 0 && (
        <div className="grid gap-1">
          <span className="font-medium">Adónde envía los datos</span>
          {a.data_destinations.map((d) => (
            <span key={d.url} className="flex flex-wrap items-center gap-1.5">
              <Badge variant="outline" className="font-mono">
                {d.method}
              </Badge>
              <span className="font-mono break-all">{defang(d.url)}</span>
              {d.form && <span className="text-muted-foreground">(formulario)</span>}
              <IocToggle type="url" value={d.url} context={`Web · ${host} · destino de datos`} />
            </span>
          ))}
        </div>
      )}

      {a.forms.length > 0 && (
        <Collapsible title={`Formularios (${a.forms.length})`}>
          <ul className="grid gap-2">
            {a.forms.map((f, i) => (
              <li key={i} className="grid gap-0.5">
                <span className="flex flex-wrap items-center gap-1.5">
                  <Badge variant="outline" className="font-mono">
                    {f.method.toUpperCase()}
                  </Badge>
                  <span className="font-mono break-all">{f.action ? defang(f.action) : "—"}</span>
                  {f.external && (
                    <Badge
                      variant="outline"
                      className="border-transparent bg-warning/15 text-warning"
                    >
                      Otro sitio
                    </Badge>
                  )}
                </span>
                <Fields fields={f.fields} />
              </li>
            ))}
          </ul>
        </Collapsible>
      )}
      {a.loose_fields.length > 0 && (
        <Collapsible title={`Campos fuera de formularios (${a.loose_fields.length})`}>
          <Fields fields={a.loose_fields} />
        </Collapsible>
      )}

      {a.third_party_hosts.length > 0 && (
        <Collapsible title={`Dominios de terceros (${a.third_party_hosts.length})`}>
          <ul className="grid gap-0.5">
            {a.third_party_hosts.map(([h, count]) => (
              <li key={h} className="flex items-center gap-1.5">
                <span className="font-mono">{defang(h)}</span>
                <span className="text-muted-foreground">· {count}</span>
                <IocToggle type="domain" value={h} context={`Web · ${host} · tercero`} />
              </li>
            ))}
          </ul>
        </Collapsible>
      )}
    </div>
  );
}

function Fields({ fields }: { fields: PhishingField[] }) {
  if (fields.length === 0) return null;
  return (
    <span className="flex flex-wrap gap-1 pl-1">
      {fields.map((fd, i) => {
        const kind = fd.kinds[0];
        return (
          <span
            key={i}
            className={cn(
              "rounded border px-1 font-mono",
              kind ? "border-destructive/40 text-destructive" : "text-muted-foreground",
            )}
            title={[fd.type, fd.placeholder, fd.label].filter(Boolean).join(" · ")}
          >
            {fd.name || fd.type || fd.tag}
            {kind && ` · ${FIELD_KIND_LABELS[kind] ?? kind}`}
          </span>
        );
      })}
    </span>
  );
}

function Collapsible({ title, children }: { title: string; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="grid gap-1">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className="flex w-fit items-center gap-1 font-medium text-muted-foreground hover:text-foreground"
      >
        <ChevronRight className={cn("size-3.5 transition-transform", open && "rotate-90")} />
        {title}
      </button>
      {open && children}
    </div>
  );
}
