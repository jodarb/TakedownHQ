import { useContext, useState, type ReactNode } from "react";
import { ChevronRight, Loader2, Lock, Plus } from "lucide-react";
import { Link } from "react-router";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { cn, defang, formatUtc } from "@/lib/utils";
import { ApiError } from "@/services/api";
import type { TlsCertificate as Cert } from "@/types/webCaptures";

import { settingsPath } from "../settings/settingsLinks";
import { IocToggle } from "../iocs/IocMarks";
import { useCan } from "../auth/authContext";
import { DirectEgressContext } from "../tools/directEgress";

const DAY_MS = 24 * 3600 * 1000;

/**
 * Certificado TLS de una web (herramienta «web»): emisor, fechas y nombres alternativos (SAN).
 * Los «dominios hermanos» (SAN de otros dominios) se destacan: suelen ser del mismo kit. Cada uno
 * se puede marcar como IOC o registrar como activo; nada se crea solo. Los que están en la lista de
 * dominios legítimos (o todos, si la propia web es de un dominio legítimo) van plegados aparte.
 */
export function TlsCertificate({
  tls,
  host,
  clientId,
}: {
  tls: Cert;
  host: string;
  /** Cliente del activo: se hereda al registrar un dominio hermano. */
  clientId: string | null;
}) {
  if (tls.error) {
    return (
      <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
        <Lock className="size-3.5" /> {tls.error}
      </p>
    );
  }
  // «Emitido hace N días» depende de la hora actual a propósito.
  // oxlint-disable-next-line react/purity
  const issuedDays = Math.floor((Date.now() - Date.parse(tls.not_before)) / DAY_MS);
  const issuer =
    [tls.issuer_org, tls.issuer_cn].filter(Boolean).join(" · ") || "Emisor desconocido";

  return (
    <div className="grid gap-1.5 rounded-md border bg-muted/30 p-2.5 text-xs">
      <div className="flex flex-wrap items-center gap-1.5">
        <Lock className="size-3.5 text-muted-foreground" />
        <span className="font-medium">Certificado TLS</span>
        <span className="text-muted-foreground">{issuer}</span>
        {tls.self_signed && (
          <Badge variant="outline" className="border-transparent bg-warning/15 text-warning">
            Autofirmado
          </Badge>
        )}
        {tls.expired && (
          <Badge
            variant="outline"
            className="border-transparent bg-destructive/15 text-destructive"
          >
            Caducado
          </Badge>
        )}
      </div>
      <div className="flex flex-wrap gap-x-3 gap-y-0.5 text-muted-foreground">
        <span>
          Emitido <span className="font-mono">{formatUtc(tls.not_before)}</span> (hace{" "}
          {issuedDays.toLocaleString("es-ES")} días)
        </span>
        <span>
          Caduca <span className="font-mono">{formatUtc(tls.not_after)}</span>
        </span>
        {tls.subject_cn && (
          <span>
            CN <span className="font-mono">{defang(tls.subject_cn)}</span>
          </span>
        )}
      </div>

      {tls.foreign_sans.length > 0 && (
        <div className="grid gap-1">
          <span className="font-medium text-destructive">
            Dominios hermanos en el certificado ({tls.foreign_sans.length})
          </span>
          {tls.foreign_sans.map((d) => (
            <Sibling key={d} domain={d} host={host} clientId={clientId} />
          ))}
        </div>
      )}

      {(tls.legit_sans?.length ?? 0) > 0 && (
        <Collapsible
          title={
            tls.legit_host
              ? `${tls.legit_sans?.length} dominios hermanos ocultos: ${tls.legit_host} es un dominio legítimo`
              : `${tls.legit_sans?.length} dominios hermanos ocultos por ser dominios legítimos`
          }
        >
          <p className="text-muted-foreground">
            {tls.legit_host
              ? "El certificado es de una plataforma legítima: sus otros dominios no apuntan a la campaña."
              : "Están en la lista de dominios legítimos: no se proponen como IOC."}{" "}
            <Link to={settingsPath("legitimos")} className="text-primary hover:underline">
              Editar la lista
            </Link>
          </p>
          <ul className="grid max-h-40 gap-0.5 overflow-y-auto font-mono text-muted-foreground">
            {tls.legit_sans?.map((s) => (
              <li key={s}>{defang(s)}</li>
            ))}
          </ul>
        </Collapsible>
      )}

      <Collapsible title={`Nombres del certificado (SAN, ${tls.san_count})`}>
        <ul className="grid max-h-40 gap-0.5 overflow-y-auto font-mono">
          {tls.sans.map((s) => (
            <li key={s}>{defang(s)}</li>
          ))}
          {tls.san_count > tls.sans.length && (
            <li className="font-sans text-muted-foreground">
              y {tls.san_count - tls.sans.length} más
            </li>
          )}
        </ul>
        <p className="font-mono break-all text-muted-foreground" title="Huella SHA-256">
          SHA-256 {tls.sha256}
        </p>
      </Collapsible>
    </div>
  );
}

/** Dominio hermano: botón IOC y alta como activo (con el cliente del activo actual). */
function Sibling({
  domain,
  host,
  clientId,
}: {
  domain: string;
  host: string;
  clientId: string | null;
}) {
  const [state, setState] = useState<
    | { kind: "idle" }
    | { kind: "busy" }
    | { kind: "created"; id: string }
    | { kind: "error"; msg: string }
  >({ kind: "idle" });
  const egress = useContext(DirectEgressContext);
  const canWrite = useCan("asset.write");

  async function register() {
    setState({ kind: "busy" });
    try {
      const created = await egress.createAsset({
        type: "domain",
        value: domain,
        status: "detected",
        platform: null,
        client_id: clientId,
        notes: `Dominio hermano en el certificado TLS de ${host}`,
        detected_at: null,
        whois_created_at: null,
        registrar: null,
        nature: null,
      });
      setState(created ? { kind: "created", id: created.id } : { kind: "idle" });
    } catch (err) {
      const msg =
        err instanceof ApiError && err.status === 409
          ? "Ya está registrado"
          : err instanceof Error
            ? err.message
            : String(err);
      setState({ kind: "error", msg });
    }
  }

  return (
    <span className="flex flex-wrap items-center gap-1.5">
      <span className="font-mono">{defang(domain)}</span>
      <IocToggle type="domain" value={domain} context={`Certificado TLS de ${host}`} />
      {state.kind === "created" ? (
        <Link to={`/assets/${state.id}`} className="text-primary hover:underline">
          Registrado: ver activo
        </Link>
      ) : (
        canWrite && (
          <Button
            size="sm"
            variant="outline"
            className="h-6 px-1.5 text-[11px]"
            onClick={() => void register()}
            disabled={state.kind === "busy"}
            title="Registrar como activo (con el mismo cliente)"
          >
            {state.kind === "busy" ? <Loader2 className="animate-spin" /> : <Plus />}
            Activo
          </Button>
        )
      )}
      {state.kind === "error" && (
        <span
          className={cn(
            "text-muted-foreground",
            state.msg !== "Ya está registrado" && "text-destructive",
          )}
        >
          {state.msg}
        </span>
      )}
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
        className="flex w-fit items-center gap-1 text-muted-foreground hover:text-foreground"
      >
        <ChevronRight className={cn("size-3.5 transition-transform", open && "rotate-90")} />
        {title}
      </button>
      {open && children}
    </div>
  );
}
