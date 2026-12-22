// Campos de «Detalles» que salen de la última ejecución correcta de una herramienta: Reputación,
// Wayback Machine y Expansión de acortadores.
import { useEffect, useState, type ReactNode } from "react";
import { ExternalLink, Loader2 } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { defang, defangText, formatUtc, formatUtcDate } from "@/lib/utils";
import { assetsApi } from "@/services/assets";
import type { ReputationListing } from "@/types/assets";
import type { ToolRun } from "@/types/tools";

import { RegisterUrl } from "./WebsCard";

/** Ejecuciones recientes que se miran para encontrar la última correcta. */
const RECENT_RUNS = 5;

/** Última ejecución correcta de la herramienta (`undefined` mientras carga; `null` si no hay). */
function useLastRun(assetId: string, toolKey: string, refreshKey: unknown) {
  const [run, setRun] = useState<ToolRun | null | undefined>(undefined);
  useEffect(() => {
    let cancelled = false;
    assetsApi
      .toolRuns(assetId, { tool_key: toolKey, limit: RECENT_RUNS })
      .then((res) => {
        if (!cancelled) setRun(res.items.find((r) => r.status === "success") ?? null);
      })
      .catch(() => {
        if (!cancelled) setRun(null);
      });
    return () => {
      cancelled = true;
    };
  }, [assetId, toolKey, refreshKey]);
  return run;
}

function text(out: Record<string, unknown>, key: string): string | null {
  const value = out[key];
  return typeof value === "string" && value ? value : null;
}

function Unchecked() {
  return <span className="text-muted-foreground">Sin comprobar</span>;
}

function OutLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a
      href={href}
      target="_blank"
      rel="noreferrer noopener"
      className="inline-flex items-center gap-1 text-primary hover:underline"
    >
      {children}
      <ExternalLink className="size-3" />
    </a>
  );
}

interface SourceSummary {
  name: string;
  status: "listed" | "clean" | "error";
  summary?: string;
}

/**
 * «Reputación» (dominios y URLs): en qué servicios aparece ya como malicioso, con su veredicto y
 * desde cuándo; de la última ejecución, cuántas fuentes se pudieron consultar (las caídas, en el
 * tooltip). Las fuentes sin clave no se consultan y no salen.
 */
export function ReputationField({
  assetId,
  reputation,
  refreshKey,
  marker,
}: {
  assetId: string;
  reputation: ReputationListing[] | null;
  refreshKey: unknown;
  marker?: ReactNode;
}) {
  const run = useLastRun(assetId, "reputation", refreshKey);
  if (reputation === null) return <Unchecked />;

  const sources = (Array.isArray(run?.output?.sources) ? run.output.sources : []) as SourceSummary[];
  const consulted = sources.filter((s) => s.status === "listed" || s.status === "clean");
  // Ejecuciones de antes guardaban también las fuentes sin clave («disabled»): no se muestran.
  const shown = sources.filter((s) => (s.status as string) !== "disabled");
  const skipped = shown.filter((s) => s.status === "error");

  return (
    <span className="grid gap-1.5">
      <span className="flex flex-wrap items-center gap-1.5">
        {reputation.length === 0 ? (
          <span className="text-muted-foreground">No aparece en ninguna</span>
        ) : (
          reputation.map((entry) => (
            <Badge
              key={entry.source}
              variant="outline"
              className="border-transparent bg-destructive/15 text-destructive"
              title={[
                entry.verdict,
                entry.since && `desde ${formatUtc(entry.since)}`,
                entry.engines?.length && `Motores: ${entry.engines.join(", ")}`,
              ]
                .filter(Boolean)
                .join(" · ")}
            >
              {entry.name}
              {entry.since && <span className="font-normal">· {formatUtcDate(entry.since)}</span>}
            </Badge>
          ))
        )}
        {marker}
      </span>
      {reputation.some((e) => e.link) && (
        <span className="flex flex-wrap gap-x-3 gap-y-1 text-xs">
          {reputation
            .filter((e) => e.link)
            .map((e) => (
              <OutLink key={e.source} href={e.link!}>
                {e.name}
              </OutLink>
            ))}
        </span>
      )}
      {run && shown.length > 0 && (
        <span
          className="text-xs text-muted-foreground"
          title={skipped.map((s) => s.summary ?? s.name).join("\n") || undefined}
        >
          {consulted.length} de {shown.length} fuentes consultadas
          {run.finished_at && <> · {formatUtc(run.finished_at)}</>}
          {skipped.length > 0 && <> · sin consultar: {skipped.map((s) => s.name).join(", ")}</>}
        </span>
      )}
    </span>
  );
}

/**
 * «Wayback Machine» (dominios y URLs): la copia guardada en archive.org (evidencia externa con
 * fecha) y el primer archivado, que ayuda a fechar la campaña.
 */
export function WaybackField({ assetId, refreshKey }: { assetId: string; refreshKey: unknown }) {
  const run = useLastRun(assetId, "wayback", refreshKey);
  if (run === undefined) return <Loader2 className="size-4 animate-spin text-muted-foreground" />;
  if (run === null) return <Unchecked />;

  const out = run.output ?? {};
  const archived = text(out, "archived_url");
  const archivedAt = text(out, "archived_at");
  const first = text(out, "first_archived");
  const firstUrl = text(out, "first_archived_url");
  const hostFirst = text(out, "host_first_archived");
  const hostFirstUrl = text(out, "host_first_archived_url");
  const isDate = (v: string | null) => !!v && /^\d{4}-\d{2}-\d{2}T/.test(v);

  return (
    <span className="grid gap-1 text-sm">
      {archived ? (
        <span>
          <OutLink href={archived}>Copia guardada</OutLink>
          {archivedAt && isDate(archivedAt) && (
            <span className="text-muted-foreground"> · {formatUtc(archivedAt)}</span>
          )}
        </span>
      ) : (
        out.saved === false && (
          <span className="text-xs text-warning">
            No se pudo guardar{text(out, "save_error") && <>: {text(out, "save_error")}</>}
          </span>
        )
      )}
      {first && (
        <span>
          <span className="text-muted-foreground">Primer archivado: </span>
          {isDate(first) ? (
            firstUrl ? (
              <OutLink href={firstUrl}>{formatUtcDate(first)}</OutLink>
            ) : (
              formatUtcDate(first)
            )
          ) : (
            first
          )}
        </span>
      )}
      {hostFirst && isDate(hostFirst) && (
        <span className="text-xs">
          <span className="text-muted-foreground">Primer archivado del host: </span>
          {hostFirstUrl ? (
            <OutLink href={hostFirstUrl}>{formatUtcDate(hostFirst)}</OutLink>
          ) : (
            formatUtcDate(hostFirst)
          )}
        </span>
      )}
    </span>
  );
}

/**
 * «Acortador» (URLs): si la última ejecución de «Expansión de acortadores» vio que la URL es de un
 * acortador, su destino final con el botón para darlo de alta como activo URL. Nada si la URL no
 * es de un acortador o la herramienta no se ha ejecutado.
 */
export function ShortenerField({
  assetId,
  assetValue,
  clientId,
  refreshKey,
}: {
  assetId: string;
  assetValue: string;
  clientId: string | null;
  refreshKey: unknown;
}) {
  const run = useLastRun(assetId, "shortener", refreshKey);
  const out = run?.output ?? {};
  const destination = text(out, "destination");
  const [existingId, setExistingId] = useState<string | null>(null);

  useEffect(() => {
    setExistingId(null);
    if (!destination) return;
    let cancelled = false;
    assetsApi
      .list({ type: "url", q: destination, limit: 20 })
      .then((page) => {
        const same = (v: string) => v.replace(/\/$/, "") === destination.replace(/\/$/, "");
        const found =
          page.items.find((a) => same(a.value) && (a.client?.id ?? null) === clientId) ??
          page.items.find((a) => same(a.value));
        if (!cancelled) setExistingId(found?.id ?? null);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [destination, clientId]);

  if (!run || out.is_shortener !== true) return null;
  // Fila completa (etiqueta y valor) para no dejar la etiqueta sola en las URLs que no son de un
  // acortador. Mismas clases que `Field` de AssetDetailPage.
  return (
    <>
      <dt className="text-xs text-muted-foreground sm:pt-0.5">Acortador</dt>
      <dd className="min-w-0 text-sm">
    <span className="grid gap-1">
      <span className="text-sm">{text(out, "shortener")}</span>
      {destination ? (
        <span className="flex flex-wrap items-center gap-2">
          <span className="text-muted-foreground">Destino:</span>
          <span className="font-mono text-xs break-all">{defang(destination)}</span>
          <RegisterUrl
            url={destination}
            note={`Destino del acortador ${defang(assetValue)}`}
            clientId={clientId}
            existingId={existingId}
            onRegistered={setExistingId}
          />
        </span>
      ) : (
        text(out, "note") && (
          <span className="text-xs text-muted-foreground">{defangText(text(out, "note") ?? "")}</span>
        )
      )}
    </span>
      </dd>
    </>
  );
}
