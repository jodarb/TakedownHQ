import { useContext, useEffect, useState, type ReactNode } from "react";
import {
  AlertTriangle,
  ArrowRight,
  Camera,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  FolderSearch,
  ImageOff,
  Loader2,
  Plus,
  Smartphone,
  Users,
} from "lucide-react";
import { Link } from "react-router";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { cn, defang, defangText, formatUtc, summarizeNetError } from "@/lib/utils";
import { ApiError } from "@/services/api";
import { assetsApi } from "@/services/assets";
import type { AssetType } from "@/types/assets";
import type { WebCapture, WebCaptureVariant, WebHostSummary } from "@/types/webCaptures";

import { useCan } from "../auth/authContext";
import { DirectEgressContext } from "../tools/directEgress";
import { VpsMark } from "../tools/VpsMark";
import {
  DirbusterVpsContext,
  vpsBlocked,
  vpsBlockedReason,
  type VpsStatus,
} from "../tools/vpsStatus";

import { PhishingAnalysis } from "./PhishingAnalysis";
import { RedirectChain } from "./RedirectChain";
import { TlsCertificate } from "./TlsCertificate";
import { DirbusterUaRotationContext, reachableAny } from "./webVisits";

const HISTORY_PAGE = 5;

/** Captura que se amplía: la principal o la de una variante (con el user agent en `uaLabel`). */
type Preview = WebCapture & { uaLabel?: string };

function variantPreview(capture: WebCapture, v: WebCaptureVariant): Preview {
  return {
    ...capture,
    status_code: v.status_code,
    final_url: v.final_url,
    screenshot_url: v.screenshot_url,
    uaLabel: v.label,
  };
}

interface WebsCardProps {
  assetId: string;
  assetType: AssetType;
  /** Valor del activo (para URLs, la propia URL, que es su web identificada). */
  assetValue: string;
  /** Última captura por host (`GET /assets/{id}/web-hosts`), cargada en el detalle del activo. */
  hosts: WebHostSummary[] | null;
  /** Rutas descubiertas por «dirbuster» (`GET /assets/{id}/discovered-routes`). */
  routes: WebCapture[] | null;
  error: string | null;
  /** Cambia cuando el activo se actualiza o termina una ejecución de herramienta. */
  refreshKey: unknown;
  /** Cliente del activo: se hereda al registrar un dominio hermano del certificado. */
  clientId: string | null;
  /** «dirbuster» activo en la configuración (si no, no se ofrece buscar rutas). */
  dirbusterEnabled: boolean;
  /** Hay una ejecución de «dirbuster» en cola o en curso (deshabilita los botones de búsqueda). */
  dirbusterRunning: boolean;
  /** Se llama al lanzar una búsqueda de rutas o la captura de una (para refrescar el detalle). */
  onRunStarted: () => void;
  /** Salida de «dirbuster» (VPS o directa): marca junto a «Buscar rutas» y bloqueo si el VPS no está disponible. */
  dirbusterVps?: VpsStatus;
  /** Rotación de user agents en la configuración de «dirbuster» (opción por defecto de «Capturar»). */
  dirbusterUaRotation?: boolean;
}

/** Nombre de «dirbuster» en los avisos (marca de salida y confirmación de salida directa). */
const DIRBUSTER_NAME = "Descubrimiento de rutas";

function hostOf(url: string): string {
  try {
    return new URL(url).hostname.toLowerCase();
  } catch {
    return url.toLowerCase();
  }
}

/**
 * Webs del activo: los host del dominio y sus subdominios (herramienta «web») con su última
 * captura, redirecciones, cambios e historial; y, anidadas bajo cada host, las rutas descubiertas
 * por «dirbuster». En URLs, la web es la captura de la propia URL (guardada como la del host de la
 * URL); hasta que se captura, el host sale solo con sus rutas.
 */
export function WebsCard({
  assetId,
  assetType,
  assetValue,
  hosts,
  routes,
  error,
  refreshKey,
  clientId,
  dirbusterEnabled,
  dirbusterRunning,
  onRunStarted,
  dirbusterVps,
  dirbusterUaRotation = true,
}: WebsCardProps) {
  const [preview, setPreview] = useState<Preview | null>(null);
  // Webs del dominio ya registradas como activos URL (URL visitada → id del activo).
  const [urlAssets, setUrlAssets] = useState<Map<string, string>>(new Map());

  const isUrl = assetType === "url";

  useEffect(() => {
    let cancelled = false;
    assetsApi
      .webAssets(assetId)
      .then((items) => {
        if (!cancelled) setUrlAssets(new Map(items.map((i) => [i.url, i.asset_id])));
      })
      .catch(() => {
        if (!cancelled) setUrlAssets(new Map());
      });
    return () => {
      cancelled = true;
    };
  }, [assetId, refreshKey]);

  // Cada web de un dominio y cada ruta descubierta (también en URLs) se puede dar de alta como
  // activo URL para seguir analizándola con las herramientas de URL (p. ej. «Contenido
  // descargable»). Nunca la propia URL del activo.
  const registerUrl = (url: string | null, note: string) =>
    url && url !== assetValue ? (
      <RegisterUrl
        url={url}
        note={note}
        clientId={clientId}
        existingId={urlAssets.get(url) ?? null}
        onRegistered={(id) => setUrlAssets((m) => new Map(m).set(url, id))}
      />
    ) : null;
  const routeNote = (r: WebCapture) =>
    `Ruta descubierta en ${defang(r.host)} (${isUrl ? "URL" : "dominio"} ${defang(assetValue)})`;
  const registerRoute = (r: WebCapture) => registerUrl(r.requested_url, routeNote(r));
  const urlHost = isUrl ? hostOf(assetValue) : null;

  // En URLs, la captura de la propia URL va aparte (siempre la primera, aunque no responda).
  const urlSummary = isUrl ? hosts?.find((h) => h.host === urlHost) : undefined;
  const others = hosts?.filter((h) => !isUrl || h.host !== urlHost) ?? [];
  // Una web que solo responde a otro user agent (p. ej. solo a móviles) también es una web.
  const withWeb = others.filter((h) => reachableAny(h.latest));
  const withoutWeb = others.filter((h) => !reachableAny(h.latest));

  // Rutas descubiertas agrupadas por host.
  const routesByHost = new Map<string, WebCapture[]>();
  for (const r of routes ?? []) {
    const list = routesByHost.get(r.host) ?? [];
    list.push(r);
    routesByHost.set(r.host, list);
  }
  const summaryHosts = new Set((hosts ?? []).map((h) => h.host));
  // Hosts que solo tienen rutas descubiertas y no son la web de una URL: sin captura de raíz.
  const routeOnlyHosts = [...routesByHost.keys()]
    .filter((h) => !summaryHosts.has(h) && h !== urlHost)
    .sort();

  // Lanzador de «dirbuster» por web (desde cada web identificada; nunca sobre todas a la vez).
  const launcher = (params?: Record<string, unknown>) =>
    dirbusterEnabled ? (
      <LaunchRoutes
        assetId={assetId}
        params={params}
        target={(params?.targets as string[] | undefined)?.[0] ?? assetValue}
        running={dirbusterRunning}
        onRunStarted={onRunStarted}
      />
    ) : null;

  const loading = !hosts && !routes && !error;
  const empty = !isUrl && hosts?.length === 0 && routeOnlyHosts.length === 0;

  return (
    <DirbusterVpsContext value={dirbusterVps}>
      <DirbusterUaRotationContext value={dirbusterUaRotation}>
      <Card>
        <CardHeader>
          <CardTitle className="text-sm">Webs</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4">
          {error && <p className="text-sm text-destructive">{error}</p>}
          {loading && <Loader2 className="size-4 animate-spin text-muted-foreground" />}
          {empty && (
            <p className="text-sm text-muted-foreground">
              Sin webs todavía: ejecuta «Webs y capturas». Después podrás buscar rutas en cada una.
            </p>
          )}

          {(withWeb.length > 0 || routeOnlyHosts.length > 0 || isUrl) && (
            <ul className="grid gap-3">
              {isUrl && urlSummary && (
                <HostItem
                  assetId={assetId}
                  clientId={clientId}
                  summary={urlSummary}
                  label={defang(assetValue)}
                  routes={routesByHost.get(urlHost ?? "") ?? []}
                  refreshKey={refreshKey}
                  launcher={launcher()}
                  registerRoute={registerRoute}
                  onPreview={setPreview}
                  onRunStarted={onRunStarted}
                />
              )}
              {isUrl && !urlSummary && (
                <RouteOnlyHost
                  assetId={assetId}
                  clientId={clientId}
                  host={urlHost ?? assetValue}
                  label={defang(assetValue)}
                  routes={routesByHost.get(urlHost ?? "") ?? []}
                  launcher={launcher()}
                  registerRoute={registerRoute}
                  onPreview={setPreview}
                  onRunStarted={onRunStarted}
                />
              )}
              {withWeb.map((h) => (
                <HostItem
                  key={h.host}
                  assetId={assetId}
                  clientId={clientId}
                  summary={h}
                  routes={routesByHost.get(h.host) ?? []}
                  refreshKey={refreshKey}
                  launcher={launcher({ targets: [h.host] })}
                  register={registerUrl(
                    h.latest.requested_url ?? `https://${h.host}/`,
                    `Web de ${defang(h.host)} (dominio ${defang(assetValue)})`,
                  )}
                  registerRoute={registerRoute}
                  onPreview={setPreview}
                  onRunStarted={onRunStarted}
                />
              ))}
              {routeOnlyHosts.map((host) => (
                <RouteOnlyHost
                  key={host}
                  assetId={assetId}
                  clientId={clientId}
                  host={host}
                  routes={routesByHost.get(host) ?? []}
                  launcher={launcher({ targets: [host] })}
                  registerRoute={registerRoute}
                  onPreview={setPreview}
                  onRunStarted={onRunStarted}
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
                    {preview.uaLabel ?? preview.user_agent ? (
                      <span className="font-sans">{preview.uaLabel ?? preview.user_agent} · </span>
                    ) : null}
                    {formatUtc(preview.captured_at)} · {preview.status_code ?? "—"} ·{" "}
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
      </DirbusterUaRotationContext>
    </DirbusterVpsContext>
  );
}

function HostItem({
  assetId,
  clientId,
  summary,
  label,
  routes,
  refreshKey,
  launcher,
  register,
  registerRoute,
  onPreview,
  onRunStarted,
}: {
  assetId: string;
  clientId: string | null;
  summary: WebHostSummary;
  /** Texto de la cabecera (por defecto, el host defanged). */
  label?: string;
  routes: WebCapture[];
  refreshKey: unknown;
  launcher: ReactNode;
  /** Alta de esta web como activo URL (solo en dominios). */
  register?: ReactNode;
  /** Ídem para cada ruta descubierta. */
  registerRoute?: (route: WebCapture) => ReactNode;
  onPreview: (capture: WebCapture) => void;
  onRunStarted: () => void;
}) {
  const [showHistory, setShowHistory] = useState(false);
  const c = summary.latest;

  return (
    <li className={cn("grid gap-3 rounded-lg border p-3", c.changed && "border-warning/50")}>
      <div className="flex flex-col gap-3 sm:flex-row">
        <Thumbnail capture={c} onClick={() => onPreview(c)} />
        <div className="grid min-w-0 flex-1 content-start gap-1.5">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-sm font-medium break-all">
              {label ?? defang(summary.host)}
            </span>
            <StatusBadge code={c.status_code} />
            {c.changed && (
              <Badge variant="outline" className="border-transparent bg-warning/15 text-warning">
                Cambió en la última captura
              </Badge>
            )}
            <span className="ml-auto inline-flex flex-wrap items-center gap-2">
              {register}
              {launcher}
            </span>
          </div>
          {c.title && <p className="truncate text-sm">{c.title}</p>}
          <p className="font-mono text-xs break-all text-muted-foreground">
            {c.final_url ? defang(c.final_url) : "—"}
          </p>
          {!c.reachable && c.error && (
            <p className="text-xs text-muted-foreground">No responde: {defangText(c.error)}</p>
          )}
          <RedirectChain capture={c} />
          {c.analysis && <PhishingAnalysis analysis={c.analysis} host={summary.host} />}
          {c.tls && <TlsCertificate tls={c.tls} host={summary.host} clientId={clientId} />}
          <UaVariants capture={c} onPreview={onPreview} />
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
      <DiscoveredRoutes
        assetId={assetId}
        clientId={clientId}
        routes={routes}
        registerRoute={registerRoute}
        onPreview={onPreview}
        onRunStarted={onRunStarted}
      />
    </li>
  );
}

/** Web sin captura de raíz (la URL de un activo tipo URL, o un host con solo rutas): su cabecera,
 * el botón de buscar rutas y sus rutas descubiertas. */
function RouteOnlyHost({
  assetId,
  clientId,
  host,
  label,
  routes,
  launcher,
  registerRoute,
  onPreview,
  onRunStarted,
}: {
  assetId: string;
  clientId: string | null;
  host: string;
  label?: string;
  routes: WebCapture[];
  launcher?: ReactNode;
  registerRoute?: (route: WebCapture) => ReactNode;
  onPreview: (capture: WebCapture) => void;
  onRunStarted: () => void;
}) {
  return (
    <li className="grid gap-3 rounded-lg border p-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-mono text-sm font-medium break-all">{label ?? defang(host)}</span>
        {launcher && <span className="ml-auto">{launcher}</span>}
      </div>
      {routes.length === 0 ? (
        <p className="text-xs text-muted-foreground">
          Sin rutas descubiertas todavía. Pulsa «Buscar rutas» para recorrer el diccionario.
        </p>
      ) : (
        <DiscoveredRoutes
          assetId={assetId}
          clientId={clientId}
          routes={routes}
          registerRoute={registerRoute}
          onPreview={onPreview}
          onRunStarted={onRunStarted}
          defaultOpen
        />
      )}
    </li>
  );
}

/** Botón «Buscar rutas»: lanza «dirbuster» sobre una web concreta (nunca sobre todas a la vez). */
function LaunchRoutes({
  assetId,
  params,
  target,
  running,
  onRunStarted,
}: {
  assetId: string;
  params?: Record<string, unknown>;
  /** Web que se va a recorrer (host o URL), para el aviso de salida directa. */
  target: string;
  running: boolean;
  onRunStarted: () => void;
}) {
  const vps = useContext(DirbusterVpsContext);
  const { confirm: confirmDirect } = useContext(DirectEgressContext);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const canRun = useCan("tool.run");
  const busy = starting || running;

  async function launch() {
    if (vps === "direct" && !(await confirmDirect({ toolName: DIRBUSTER_NAME, target }))) return;
    setStarting(true);
    setError(null);
    try {
      await assetsApi.runTool(assetId, "dirbuster", params);
      onRunStarted();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setStarting(false);
    }
  }

  if (!canRun) return null;

  return (
    <span className="inline-flex items-center gap-2">
      {error && <span className="text-xs text-destructive">{error}</span>}
      {vps && <VpsMark status={vps} toolName={DIRBUSTER_NAME} />}
      <Button
        type="button"
        size="sm"
        variant="outline"
        className="h-7 px-2 text-xs"
        disabled={busy || vpsBlocked(vps)}
        onClick={() => void launch()}
        title={vpsBlockedReason(vps) ?? "Recorrer el diccionario sobre esta web (en un contenedor aislado)"}
      >
        {busy ? <Loader2 className="animate-spin" /> : <FolderSearch />}
        Buscar rutas
      </Button>
    </span>
  );
}

/** Sublista «Rutas descubiertas» (dirbuster) anidada bajo un host. */
function DiscoveredRoutes({
  assetId,
  clientId,
  routes,
  registerRoute,
  onPreview,
  onRunStarted,
  defaultOpen = false,
}: {
  assetId: string;
  clientId: string | null;
  routes: WebCapture[];
  registerRoute?: (route: WebCapture) => ReactNode;
  onPreview: (capture: WebCapture) => void;
  onRunStarted: () => void;
  defaultOpen?: boolean;
}) {
  const [open, setOpen] = useState(defaultOpen);
  if (routes.length === 0) return null;
  return (
    <div className="grid gap-2 border-t pt-3">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className="flex w-fit items-center gap-1 rounded-md px-1.5 py-1 -mx-1.5 text-xs font-medium text-primary hover:bg-primary/10"
      >
        <FolderSearch className="size-3.5" />
        Rutas descubiertas ({routes.length})
        <ChevronRight className={cn("size-3.5 transition-transform", open && "rotate-90")} />
      </button>
      {open && (
        <ul className="grid gap-2">
          {routes.map((r) => (
            <RouteItem
              key={r.id}
              assetId={assetId}
              clientId={clientId}
              route={r}
              register={registerRoute?.(r)}
              onPreview={onPreview}
              onRunStarted={onRunStarted}
            />
          ))}
        </ul>
      )}
    </div>
  );
}

/** Una ruta descubierta: datos del sondeo y, si se ha capturado, pantallazo, phishing y TLS. */
function RouteItem({
  assetId,
  clientId,
  route,
  register,
  onPreview,
  onRunStarted,
}: {
  assetId: string;
  clientId: string | null;
  route: WebCapture;
  /** Alta de la ruta como activo URL (solo en dominios). */
  register?: ReactNode;
  onPreview: (capture: WebCapture) => void;
  onRunStarted: () => void;
}) {
  const vps = useContext(DirbusterVpsContext);
  const defaultRotation = useContext(DirbusterUaRotationContext);
  const { confirm: confirmDirect } = useContext(DirectEgressContext);
  const [capturing, setCapturing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const canRun = useCan("tool.run");
  const captured = Boolean(route.screenshot_url || route.analysis || route.tls);

  async function capture(uaRotation: boolean) {
    const url = route.final_url || route.requested_url;
    if (!url) return;
    if (vps === "direct" && !(await confirmDirect({ toolName: DIRBUSTER_NAME, target: url }))) {
      return;
    }
    setCapturing(true);
    setError(null);
    try {
      await assetsApi.runTool(assetId, "dirbuster", { capture_url: url, ua_rotation: uaRotation });
      onRunStarted();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setCapturing(false);
    }
  }

  return (
    <li className="grid gap-2 rounded-md bg-muted/30 p-2">
      <div className="flex flex-col gap-2 sm:flex-row">
        {captured && <Thumbnail capture={route} small onClick={() => onPreview(route)} />}
        <div className="grid min-w-0 flex-1 content-start gap-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-xs font-medium break-all">{defang(route.path ?? "/")}</span>
            <StatusBadge code={route.status_code} />
            {route.content_type && (
              <span className="text-xs text-muted-foreground">{route.content_type}</span>
            )}
            {route.content_length != null && (
              <span className="font-mono text-xs text-muted-foreground">
                {route.content_length.toLocaleString("es-ES")} B
              </span>
            )}
          </div>
          <span className="font-mono text-xs break-all text-muted-foreground">
            {defang(route.final_url || route.requested_url || "")}
          </span>
          {route.analysis && <PhishingAnalysis analysis={route.analysis} host={route.host} />}
          {route.tls && <TlsCertificate tls={route.tls} host={route.host} clientId={clientId} />}
          <UaVariants capture={route} onPreview={onPreview} />
          {error && <span className="text-xs text-destructive">{error}</span>}
        </div>
        {register && <span className="shrink-0 self-start">{register}</span>}
        {canRun && (
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button
                type="button"
                size="sm"
                variant="ghost"
                className="h-7 shrink-0 self-start px-2 text-xs"
                disabled={capturing || vpsBlocked(vps)}
                title={
                  vpsBlockedReason(vps) ??
                  "Captura completa de esta ruta (pantallazo, phishing y TLS)"
                }
              >
                {capturing ? <Loader2 className="animate-spin" /> : <Camera />}
                {captured ? "Recapturar" : "Capturar"}
                <ChevronDown className="size-3 opacity-60" />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
              {[true, false].map((rotation) => (
                <DropdownMenuItem key={String(rotation)} onSelect={() => void capture(rotation)}>
                  <Users />
                  {rotation ? "Con todos los user agents" : "Solo con el principal"}
                  {rotation === defaultRotation && (
                    <span className="ml-auto pl-3 text-xs text-muted-foreground">por defecto</span>
                  )}
                </DropdownMenuItem>
              ))}
            </DropdownMenuContent>
          </DropdownMenu>
        )}
      </div>
    </li>
  );
}

/** Alta de una web del dominio (o de una ruta descubierta) como activo de tipo URL, con el mismo
 * cliente. Si ya está registrada, enlace a su activo. */
export function RegisterUrl({
  url,
  note,
  clientId,
  existingId,
  onRegistered,
}: {
  url: string;
  note: string;
  clientId: string | null;
  existingId: string | null;
  onRegistered: (id: string) => void;
}) {
  const egress = useContext(DirectEgressContext);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const canWrite = useCan("asset.write");

  if (existingId) {
    return (
      <Link
        to={`/assets/${existingId}`}
        className="inline-flex items-center gap-1 text-xs text-primary hover:underline"
        title={`Ya es un activo URL: ${defang(url)}`}
      >
        Ver activo URL <ArrowRight className="size-3" />
      </Link>
    );
  }
  if (!canWrite) return null;

  async function register() {
    setBusy(true);
    setError(null);
    try {
      const created = await egress.createAsset({
        type: "url",
        value: url,
        status: "detected",
        platform: null,
        client_id: clientId,
        notes: note,
        detected_at: null,
        whois_created_at: null,
        registrar: null,
        nature: null,
      });
      if (created) onRegistered(created.id);
    } catch (err) {
      setError(
        err instanceof ApiError && err.status === 409
          ? "Ya está registrada"
          : err instanceof Error
            ? err.message
            : String(err),
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <span className="inline-flex items-center gap-2">
      {error && <span className="text-xs text-destructive">{error}</span>}
      <Button
        type="button"
        size="sm"
        variant="outline"
        className="h-7 px-2 text-xs"
        disabled={busy}
        onClick={() => void register()}
        title={`Registrar ${defang(url)} como activo de tipo URL (con el mismo cliente), para seguir analizándola con las herramientas de URL`}
      >
        {busy ? <Loader2 className="animate-spin" /> : <Plus />}
        Activo
      </Button>
    </span>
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
              {c.ua_variants.length > 0 && (
                <span className="flex flex-wrap items-center gap-1.5">
                  <span className="text-warning">Contenido distinto con:</span>
                  {c.ua_variants.map((v) => (
                    <button
                      key={v.label}
                      type="button"
                      disabled={!v.screenshot_url}
                      onClick={() => onPreview(variantPreview(c, v))}
                      className="rounded border px-1 hover:bg-muted disabled:cursor-default disabled:hover:bg-transparent"
                      title={v.differences.join("\n")}
                    >
                      {v.label}
                    </button>
                  ))}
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

/**
 * Rotación de user agents de una captura: con qué user agents se visitó y, si alguno vio un
 * contenido distinto del principal (cloaking), esa visita con su captura, lo que la distingue y su
 * análisis de phishing.
 */
function UaVariants({
  capture,
  onPreview,
}: {
  capture: WebCapture;
  onPreview: (capture: WebCapture) => void;
}) {
  const checked = capture.user_agents_checked;
  if (checked.length < 2) return null;
  const variants = capture.ua_variants;
  const checkedTitle = `Principal: ${checked[0]}\nOtros: ${checked.slice(1).join(", ")}`;
  if (variants.length === 0) {
    return (
      <p className="flex items-center gap-1 text-xs text-muted-foreground" title={checkedTitle}>
        <Users className="size-3.5" />
        Mismo contenido con {checked.length} user agents
      </p>
    );
  }
  return (
    <div className="grid gap-2 rounded-md border border-warning/40 bg-warning/5 p-2">
      <p className="flex items-center gap-1 text-xs font-medium text-warning" title={checkedTitle}>
        <Users className="size-3.5" />
        Contenido distinto según el user agent ({variants.length} de {checked.length - 1}; principal:{" "}
        {checked[0]})
      </p>
      <ul className="grid gap-2">
        {variants.map((v) => (
          <li key={v.label} className="flex flex-col gap-2 sm:flex-row">
            <Thumbnail
              capture={variantPreview(capture, v)}
              small
              onClick={() => onPreview(variantPreview(capture, v))}
            />
            <div className="grid min-w-0 flex-1 content-start gap-1 text-xs">
              <span className="flex flex-wrap items-center gap-2">
                <span className="inline-flex items-center gap-1 font-medium" title={v.user_agent ?? ""}>
                  {v.mobile && <Smartphone className="size-3.5 text-muted-foreground" />}
                  {v.label}
                </span>
                {v.reachable ? (
                  <StatusBadge code={v.status_code} />
                ) : (
                  <span className="text-muted-foreground">Sin respuesta</span>
                )}
                {v.title && <span className="truncate">{v.title}</span>}
              </span>
              {v.final_url && (
                <span className="font-mono break-all text-muted-foreground">
                  {defang(v.final_url)}
                </span>
              )}
              {!v.reachable && v.error && (
                <span className="text-muted-foreground" title={defangText(v.error)}>
                  {summarizeNetError(v.error)}
                </span>
              )}
              <span className="text-warning">{defangText(v.differences.join(" · "))}</span>
              {v.analysis && <PhishingAnalysis analysis={v.analysis} host={capture.host} />}
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Miniatura de una captura (pulsar para ampliarla). */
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
