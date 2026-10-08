import { useEffect, useState } from "react";
import {
  AlertTriangle,
  ChevronLeft,
  ChevronRight,
  CornerDownRight,
  ImageOff,
  Loader2,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { cn, defang, defangText, formatUtc, summarizeNetError } from "@/lib/utils";
import { assetsApi } from "@/services/assets";
import type { WebCapture, WebHostSummary } from "@/types/webCaptures";

const HISTORY_PAGE = 5;

interface WebsCardProps {
  assetId: string;
  /** Cambia cuando el activo se actualiza (p. ej. al terminar la herramienta «web»). */
  refreshKey: unknown;
}

/**
 * Webs del dominio y sus subdominios (herramienta «web»): última captura por host, cadena de
 * redirecciones, cambios detectados e historial de capturas.
 */
export function WebsCard({ assetId, refreshKey }: WebsCardProps) {
  const [hosts, setHosts] = useState<WebHostSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [preview, setPreview] = useState<WebCapture | null>(null);

  useEffect(() => {
    let cancelled = false;
    assetsApi
      .webHosts(assetId)
      .then((res) => {
        if (!cancelled) setHosts(res);
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(err instanceof Error ? err.message : String(err));
      });
    return () => {
      cancelled = true;
    };
  }, [assetId, refreshKey]);

  const withWeb = hosts?.filter((h) => h.latest.reachable) ?? [];
  const withoutWeb = hosts?.filter((h) => !h.latest.reachable) ?? [];

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-sm">Webs</CardTitle>
      </CardHeader>
      <CardContent className="grid gap-4">
        {error && <p className="text-sm text-destructive">{error}</p>}
        {!hosts && !error && <Loader2 className="size-4 animate-spin text-muted-foreground" />}
        {hosts?.length === 0 && (
          <p className="text-sm text-muted-foreground">
            Sin capturas todavía: ejecuta la herramienta «Webs y capturas».
          </p>
        )}

        {withWeb.length > 0 && (
          <ul className="grid gap-3">
            {withWeb.map((h) => (
              <HostItem
                key={h.host}
                assetId={assetId}
                summary={h}
                refreshKey={refreshKey}
                onPreview={setPreview}
              />
            ))}
          </ul>
        )}

        {withoutWeb.length > 0 && <WithoutWeb hosts={withoutWeb} />}
      </CardContent>

      <Dialog open={preview !== null} onOpenChange={(open) => !open && setPreview(null)}>
        <DialogContent className="max-h-[95dvh] overflow-y-auto sm:max-w-5xl">
          {preview && (
            <>
              <DialogHeader>
                <DialogTitle className="font-mono text-base">{defang(preview.host)}</DialogTitle>
                <DialogDescription className="font-mono text-xs">
                  {formatUtc(preview.captured_at)} · {preview.status_code} ·{" "}
                  {preview.final_url ? defang(preview.final_url) : "—"}
                </DialogDescription>
              </DialogHeader>
              {preview.screenshot_url && (
                <img
                  src={preview.screenshot_url}
                  alt={`Captura de ${preview.host}`}
                  className="w-full rounded-md border"
                />
              )}
            </>
          )}
        </DialogContent>
      </Dialog>
    </Card>
  );
}

function HostItem({
  assetId,
  summary,
  refreshKey,
  onPreview,
}: {
  assetId: string;
  summary: WebHostSummary;
  refreshKey: unknown;
  onPreview: (capture: WebCapture) => void;
}) {
  const [showHistory, setShowHistory] = useState(false);
  const c = summary.latest;

  return (
    <li className={cn("grid gap-3 rounded-lg border p-3", c.changed && "border-warning/50")}>
      <div className="flex flex-col gap-3 sm:flex-row">
        <Thumbnail capture={c} onClick={() => onPreview(c)} />
        <div className="grid min-w-0 flex-1 content-start gap-1.5">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-sm font-medium">{defang(summary.host)}</span>
            <StatusBadge code={c.status_code} />
            {c.changed && (
              <Badge variant="outline" className="border-transparent bg-warning/15 text-warning">
                Cambió en la última captura
              </Badge>
            )}
          </div>
          {c.title && <p className="truncate text-sm">{c.title}</p>}
          <p className="font-mono text-xs break-all text-muted-foreground">
            {c.final_url ? defang(c.final_url) : "—"}
          </p>
          <RedirectChain capture={c} />
          {c.change_summary && (
            <p className="text-xs text-warning">{defangText(c.change_summary)}</p>
          )}
          <p className="text-xs text-muted-foreground">
            Última captura <span className="font-mono">{formatUtc(c.captured_at)}</span> ·{" "}
            {summary.captures} {summary.captures === 1 ? "captura" : "capturas"}
            {summary.last_change_at && (
              <>
                {" "}
                · último cambio{" "}
                <span className="font-mono">{formatUtc(summary.last_change_at)}</span>
              </>
            )}
          </p>
        </div>
      </div>
      {summary.captures > 1 && (
        <div className="grid gap-2">
          <button
            type="button"
            onClick={() => setShowHistory((o) => !o)}
            aria-expanded={showHistory}
            className="flex w-fit items-center gap-1 rounded-md px-1.5 py-1 -mx-1.5 text-xs font-medium text-primary hover:bg-primary/10"
          >
            <ChevronRight
              className={cn("size-3.5 transition-transform", showHistory && "rotate-90")}
            />
            {showHistory ? "Ocultar historial" : `Ver historial (${summary.captures} capturas)`}
          </button>
          {showHistory && (
            <History
              assetId={assetId}
              host={summary.host}
              refreshKey={refreshKey}
              onPreview={onPreview}
            />
          )}
        </div>
      )}
    </li>
  );
}

/** Historial de capturas de un host, paginado (de la más reciente a la más antigua). */
function History({
  assetId,
  host,
  refreshKey,
  onPreview,
}: {
  assetId: string;
  host: string;
  refreshKey: unknown;
  onPreview: (capture: WebCapture) => void;
}) {
  const [page, setPage] = useState(0);
  const [data, setData] = useState<{ total: number; items: WebCapture[] } | null>(null);

  useEffect(() => {
    let cancelled = false;
    assetsApi
      .webCaptures(assetId, { host, limit: HISTORY_PAGE, offset: page * HISTORY_PAGE })
      .then((res) => {
        if (!cancelled) setData(res);
      })
      .catch(() => {
        if (!cancelled) setData({ total: 0, items: [] });
      });
    return () => {
      cancelled = true;
    };
  }, [assetId, host, page, refreshKey]);

  if (!data) return <Loader2 className="size-4 animate-spin text-muted-foreground" />;
  const pages = Math.max(1, Math.ceil(data.total / HISTORY_PAGE));

  return (
    <div className="grid gap-2 rounded-md bg-muted/30 p-2">
      <ul className="grid gap-2">
        {data.items.map((c) => (
          <li key={c.id} className="flex items-start gap-3">
            <Thumbnail capture={c} small onClick={() => onPreview(c)} />
            <div className="grid min-w-0 gap-0.5 text-xs">
              <span className="flex flex-wrap items-center gap-2">
                <span className="font-mono">{formatUtc(c.captured_at)}</span>
                {c.reachable ? (
                  <StatusBadge code={c.status_code} />
                ) : (
                  <span className="text-muted-foreground">Sin respuesta</span>
                )}
              </span>
              {c.final_url && (
                <span className="font-mono break-all text-muted-foreground">
                  {defang(c.final_url)}
                </span>
              )}
              {c.change_summary ? (
                <span className="text-warning">{defangText(c.change_summary)}</span>
              ) : (
                <span className="text-muted-foreground">Sin cambios respecto a la anterior</span>
              )}
            </div>
          </li>
        ))}
      </ul>
      {pages > 1 && (
        <div className="flex items-center justify-end gap-1 text-xs text-muted-foreground">
          Página {page + 1} de {pages}
          <Button
            variant="ghost"
            size="icon"
            className="size-7"
            disabled={page === 0}
            onClick={() => setPage((p) => p - 1)}
            aria-label="Capturas más recientes"
          >
            <ChevronLeft />
          </Button>
          <Button
            variant="ghost"
            size="icon"
            className="size-7"
            disabled={page >= pages - 1}
            onClick={() => setPage((p) => p + 1)}
            aria-label="Capturas más antiguas"
          >
            <ChevronRight />
          </Button>
        </div>
      )}
    </div>
  );
}

/** Cadena de redirecciones desde la URL pedida hasta la final (si hubo más de un salto). */
function RedirectChain({ capture }: { capture: WebCapture }) {
  const [open, setOpen] = useState(false);
  if (capture.redirect_chain.length < 2) return null;
  return (
    <div className="grid gap-1">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className="flex w-fit items-center gap-1 text-xs text-primary hover:underline"
      >
        <ChevronRight className={cn("size-3.5 transition-transform", open && "rotate-90")} />
        {capture.redirect_chain.length - 1}{" "}
        {capture.redirect_chain.length === 2 ? "redirección" : "redirecciones"}
      </button>
      {open && (
        <ol className="grid gap-0.5 font-mono text-xs">
          {capture.redirect_chain.map((hop, i) => (
            <li
              key={`${i}-${hop.url}`}
              className="flex items-start gap-1.5"
              style={{ paddingLeft: `${i * 12}px` }}
            >
              {i > 0 && (
                <CornerDownRight className="mt-0.5 size-3 shrink-0 text-muted-foreground" />
              )}
              <span className="break-all">{defang(hop.url)}</span>
              <span className="shrink-0 text-muted-foreground">
                {hop.status ?? (hop.via === "browser" ? "JS/meta" : "")}
              </span>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}

function Thumbnail({
  capture,
  small = false,
  onClick,
}: {
  capture: WebCapture;
  small?: boolean;
  onClick: () => void;
}) {
  const size = small ? "h-16 w-28" : "h-28 w-48";
  if (!capture.screenshot_url) {
    return (
      <div
        className={cn(
          size,
          "flex shrink-0 items-center justify-center rounded-md border bg-muted/40 text-muted-foreground",
        )}
      >
        <ImageOff className="size-4" />
      </div>
    );
  }
  return (
    <button
      type="button"
      onClick={onClick}
      className={cn(
        size,
        "shrink-0 overflow-hidden rounded-md border hover:ring-2 hover:ring-primary/50",
      )}
      title="Ver captura completa"
    >
      <img
        src={capture.screenshot_url}
        alt={`Captura de ${capture.host}`}
        loading="lazy"
        className="size-full object-cover object-top"
      />
    </button>
  );
}

function StatusBadge({ code }: { code: number | null }) {
  if (code === null) return null;
  const tone =
    code < 300
      ? "bg-success/15 text-success"
      : code < 400
        ? "bg-info/15 text-info"
        : "bg-warning/15 text-warning";
  return (
    <Badge variant="outline" className={cn("border-transparent font-mono", tone)}>
      {code}
    </Badge>
  );
}

/** Hosts revisados sin web, plegados por defecto. */
function WithoutWeb({ hosts }: { hosts: WebHostSummary[] }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="grid gap-2">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className="flex w-fit items-center gap-1 text-xs font-medium text-muted-foreground hover:text-foreground"
      >
        <ChevronRight className={cn("size-3.5 transition-transform", open && "rotate-90")} />
        Sin web ({hosts.length})
      </button>
      {open && (
        <ul className="grid gap-1.5 text-xs">
          {hosts.map((h) => (
            <li key={h.host} className="grid gap-0.5">
              <span className="flex items-center gap-2">
                <span className="font-mono">{defang(h.host)}</span>
                {h.latest.changed && (
                  <span className="flex items-center gap-1 text-warning">
                    <AlertTriangle className="size-3" /> {defangText(h.latest.change_summary ?? "")}
                  </span>
                )}
              </span>
              {h.latest.error && (
                <span className="text-muted-foreground" title={defangText(h.latest.error)}>
                  {summarizeNetError(h.latest.error)}
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
