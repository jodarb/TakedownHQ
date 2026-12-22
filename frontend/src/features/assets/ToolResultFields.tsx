// Campos de «Detalles» que salen de la última ejecución correcta de una herramienta: Reputación,
// Wayback Machine y Expansión de acortadores.
import { useEffect, useState, type ReactNode } from "react";
import { ChevronRight, ExternalLink, Loader2 } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { cn, defang, defangText, formatUtc, formatUtcDate } from "@/lib/utils";
import { assetsApi } from "@/services/assets";
import type { ReputationListing } from "@/types/assets";
import type { ToolRun } from "@/types/tools";

import { RegisterUrl } from "./WebsCard";

/** Ejecuciones recientes que se miran para encontrar la última correcta. */
const RECENT_RUNS = 5;

/** Última ejecución correcta de la herramienta (`run`: `undefined` mientras carga; `null` si no
 * hay) y si se ha ejecutado alguna vez, aunque fallara (`tried`). */
function useLastRunInfo(assetId: string, toolKey: string, refreshKey: unknown) {
  const [info, setInfo] = useState<{ run: ToolRun | null | undefined; tried: boolean }>({
    run: undefined,
    tried: false,
  });
  useEffect(() => {
    let cancelled = false;
    assetsApi
      .toolRuns(assetId, { tool_key: toolKey, limit: RECENT_RUNS })
      .then((res) => {
        if (cancelled) return;
        setInfo({
          run: res.items.find((r) => r.status === "success") ?? null,
          tried: res.items.some((r) => r.status === "success" || r.status === "failed"),
        });
      })
      .catch(() => {
        if (!cancelled) setInfo({ run: null, tried: false });
      });
    return () => {
      cancelled = true;
    };
  }, [assetId, toolKey, refreshKey]);
  return info;
}

/** Última ejecución correcta de la herramienta (`undefined` mientras carga; `null` si no hay). */
function useLastRun(assetId: string, toolKey: string, refreshKey: unknown) {
  return useLastRunInfo(assetId, toolKey, refreshKey).run;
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
 * «Wayback Machine» (dominios y URLs): «Sí» si archive.org tiene alguna copia que muestre la página
 * (guardada con 2xx: la de la última ejecución o las primeras y últimas de la URL y de su host),
 * con un desplegable de los enlaces y su código; si no (o si todas las ejecuciones fallaron), «No». Los errores no se muestran aquí:
 * están en la ejecución.
 */
export function WaybackField({ assetId, refreshKey }: { assetId: string; refreshKey: unknown }) {
  const { run, tried } = useLastRunInfo(assetId, "wayback", refreshKey);
  const [open, setOpen] = useState(false);
  if (run === undefined) return <Loader2 className="size-4 animate-spin text-muted-foreground" />;
  // Ejecutada, pero sin ninguna correcta: no hay datos de archive.org.
  if (run === null) return tried ? <span>No</span> : <Unchecked />;

  const out = run.output ?? {};
  const copies: { label: string; url: string; at: string | null; status: number | null }[] = [];
  const add = (label: string, prefix: string) => {
    const url = text(out, `${prefix}_url`);
    const at = text(out, prefix === "archived" ? "archived_at" : prefix);
    const raw = out[`${prefix}_status`];
    const status = typeof raw === "number" ? raw : null;
    // Solo las copias que muestran la página: las que se guardaron con un 404, un 403 o una
    // redirección no la muestran. Sin código (ejecuciones antiguas o copia aún sin indexar), sí.
    if (status !== null && (status < 200 || status >= 300)) return;
    if (url && !copies.some((c) => c.url === url)) {
      copies.push({ label, url, at: at && /^\d{4}-\d{2}-\d{2}T/.test(at) ? at : null, status });
    }
  };
  add("Copia guardada", "archived");
  add("Primer archivado", "first_archived");
  add("Último archivado", "last_archived");
  add("Primer archivado del host", "host_first_archived");
  add("Último archivado del host", "host_last_archived");

  if (copies.length === 0) return <span>No</span>;
  return (
    <span className="grid gap-1 text-sm">
      <span className="flex flex-wrap items-center gap-2">
        Sí
        <button
          type="button"
          onClick={() => setOpen((o) => !o)}
          aria-expanded={open}
          className="flex w-fit items-center gap-1 text-xs text-primary hover:underline"
        >
          <ChevronRight className={cn("size-3.5 transition-transform", open && "rotate-90")} />
          {copies.length} {copies.length === 1 ? "copia en archive.org" : "copias en archive.org"}
        </button>
      </span>
      {open && (
        <ul className="grid gap-1.5 text-xs">
          {copies.map((c) => (
            <li key={c.url} className="grid gap-0.5">
              <span className="text-muted-foreground">
                {c.label}
                {c.at && <> · {formatUtc(c.at)}</>}
                {c.status !== null && <> · HTTP {c.status}</>}
              </span>
              <OutLink href={c.url}>
                <span className="font-mono break-all">{defangText(c.url)}</span>
              </OutLink>
            </li>
          ))}
        </ul>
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
