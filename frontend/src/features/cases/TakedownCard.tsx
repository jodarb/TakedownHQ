import { useContext, useEffect, useState, type ReactNode } from "react";
import {
  AlertTriangle,
  BookPlus,
  BookUser,
  Check,
  ChevronRight,
  Copy,
  ExternalLink,
  FolderOpen,
  Globe,
  Loader2,
  Mail,
  Phone,
  Plus,
  Send,
  Star,
  type LucideIcon,
} from "lucide-react";
import { Link, useNavigate } from "react-router";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { cn, defang } from "@/lib/utils";
import { assetsApi } from "@/services/assets";
import { providersApi } from "@/services/providers";
import type { AssetStatus } from "@/types/assets";
import type { TakedownCase } from "@/types/cases";
import type { Evidence } from "@/types/evidence";
import { mergeProvider, type ProviderCreate, type ProviderRead } from "@/types/providers";
import type { ChannelKind, TakedownChannel, TakedownRoute, TakedownRoutes } from "@/types/takedown";

import { ASSET_NATURE_META } from "../assets/assetNatures";
import { ASSET_STATUS_META } from "../assets/assetStatuses";
import { useAuth } from "../auth/authContext";
import { ProviderFormDialog } from "../providers/ProviderFormDialog";
import { DirectEgressContext } from "../tools/directEgress";
import { ToolIcon } from "../tools/ToolIcon";

import { AssetFiles } from "./CaseEvidence";
import { CaseDialog } from "./CaseDialog";
import { CaseItem } from "./CaseItem";
import { CASE_STATUS_META, caseRouteKey, isOpen, routeKey, ROUTE_KIND_LABELS as KIND_LABELS } from "./caseMeta";

const CHANNEL_ICONS: Record<ChannelKind, LucideIcon> = {
  email: Mail,
  form: ExternalLink,
  web: Globe,
  phone: Phone,
};

function keyOf(route: TakedownRoute): string {
  return routeKey(route.provider_id, route.kind, route.provider);
}

interface TakedownCardProps {
  assetId: string;
  assetValue: string;
  /** Cliente del activo: se hereda al registrar el dominio sugerido. */
  clientId: string | null;
  /** Los casos del activo, ya ordenados (`undefined` = cargando). */
  cases: TakedownCase[] | undefined;
  /** Un caso nuevo o cambiado (sustituye al de su id o se añade). */
  onCaseChange: (updated: TakedownCase) => void;
  onCaseDeleted: (caseId: string) => void;
  /** Aplica la sugerencia de estado de un caso («Solicitado») con el cambio de estado normal. */
  onApplySuggestion: (status: AssetStatus) => Promise<void>;
  canWrite: boolean;
  /** Caso que se abre desplegado (p. ej. al llegar desde la lista de casos). */
  focusCaseId?: string | null;
  /** Cambia cuando el activo se actualiza: se recalculan las vías. */
  routesKey: unknown;
  /** Cambia tras una ejecución de herramienta (puede haber guardado ficheros): se recargan. */
  evidenceKey: unknown;
  toolNames: Record<string, string>;
}

/**
 * Takedown del activo, en una sola caja: arriba, los **casos abiertos** (cada uno, una petición de
 * retirada, con vía o sin ella) con lo esencial a la vista y desplegables; debajo, **todas las
 * vías**, siempre, cada una con sus casos y «Abrir caso» (abrir uno no la quita de la lista); y
 * plegados, los casos resueltos, los proveedores por completar en el catálogo y los ficheros del
 * activo que aún no son de ningún caso.
 */
export function TakedownCard({
  assetId,
  assetValue,
  clientId,
  cases,
  onCaseChange,
  onCaseDeleted,
  onApplySuggestion,
  canWrite,
  focusCaseId,
  routesKey,
  evidenceKey,
  toolNames,
}: TakedownCardProps) {
  const navigate = useNavigate();
  const egress = useContext(DirectEgressContext);
  const { can } = useAuth();
  const canWriteProvider = can("provider.write");
  const [data, setData] = useState<TakedownRoutes | null>(null);
  const [routesReload, setRoutesReload] = useState(0);
  const [evidence, setEvidence] = useState<Evidence[] | null>(null);
  const [evidenceReload, setEvidenceReload] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // Casos desplegados: al llegar, el pedido en la URL.
  const [expanded, setExpanded] = useState<Set<string>>(
    () => new Set(focusCaseId ? [focusCaseId] : []),
  );
  const [dialog, setDialog] = useState<{ route: TakedownRoute | null } | null>(null);
  // Alta (`provider` nulo) o edición de un proveedor existente con lo descubierto ya añadido.
  const [providerForm, setProviderForm] = useState<{
    provider: ProviderRead | null;
    data: ProviderCreate;
  } | null>(null);

  useEffect(() => {
    let cancelled = false;
    assetsApi
      .takedownRoutes(assetId)
      .then((res) => {
        if (!cancelled) setData(res);
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(err instanceof Error ? err.message : String(err));
      });
    return () => {
      cancelled = true;
    };
  }, [assetId, routesKey, routesReload]);

  useEffect(() => {
    let cancelled = false;
    assetsApi
      .evidence(assetId)
      .then((res) => {
        if (!cancelled) setEvidence(res);
      })
      .catch(() => {
        if (!cancelled) setEvidence([]);
      });
    return () => {
      cancelled = true;
    };
  }, [assetId, evidenceKey, evidenceReload]);

  const reloadEvidence = () => setEvidenceReload((v) => v + 1);

  function toggle(caseId: string) {
    setExpanded((prev) => {
      const next = new Set(prev);
      if (next.has(caseId)) next.delete(caseId);
      else next.add(caseId);
      return next;
    });
  }

  async function addToExisting(id: string, found: ProviderCreate) {
    setError(null);
    try {
      const existing = await providersApi.get(id);
      setProviderForm({ provider: existing, data: mergeProvider(existing, found) });
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  /** Registra como activo el dominio sugerido (con el mismo cliente) y abre su detalle. */
  async function registerDomain(domain: string) {
    setError(null);
    try {
      const created = await egress.createAsset({
        type: "domain",
        value: domain,
        status: "detected",
        platform: null,
        client_id: clientId,
        notes: null,
        detected_at: null,
        whois_created_at: null,
        registrar: null,
        nature: null,
      });
      if (created) navigate(`/assets/${created.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  const openCases = cases?.filter((c) => isOpen(c.status)) ?? [];
  const closedCases = cases?.filter((c) => !isOpen(c.status)) ?? [];
  const applicable = data?.applicable ?? false;
  // Vías a las que se puede pedir (las que sugieren registrar un dominio no lo son).
  const routes = applicable ? (data?.routes ?? []).filter((r) => !r.suggest_domain) : [];
  // Para «Nuevo caso»: por defecto, la primera vía que aún no tiene un caso abierto.
  const withOpenCase = new Set(openCases.map(caseRouteKey));
  const firstFreeRoute = routes.find((r) => !withOpenCase.has(keyOf(r))) ?? null;
  const caseEvidence = (caseId: string) => (evidence ?? []).filter((e) => e.case_id === caseId);
  const assetFiles = (evidence ?? []).filter((e) => e.case_id === null);
  const suggestion = openCases.find((c) => c.status_suggestion)?.status_suggestion ?? null;
  const ctx = data?.context;
  const hasContext =
    applicable &&
    !!ctx &&
    (ctx.nature !== null ||
      ctx.domain_age_days !== null ||
      ctx.resolves !== null ||
      ctx.behind_cdn.length > 0);

  // Proveedores por completar: lo que no es una vía a la que pedir, sino mantenimiento del
  // catálogo (alta de proveedores descubiertos, sin canal, dominio por registrar, herramientas
  // que faltan).
  const toComplete = applicable
    ? [
        ...(data?.routes ?? []).filter(
          (r) => r.suggest_domain || (!r.provider_id && r.suggest_provider),
        ),
        ...(data?.without_channel ?? []),
      ]
    : [];
  const missingTools = applicable ? (data?.missing_tools ?? []) : [];
  const pendingCount = toComplete.length + (missingTools.length > 0 ? 1 : 0);

  function caseItem(c: TakedownCase) {
    return (
      <CaseItem
        key={c.id}
        assetId={assetId}
        takedownCase={c}
        expanded={expanded.has(c.id)}
        onToggle={() => toggle(c.id)}
        evidence={caseEvidence(c.id)}
        assetFiles={assetFiles}
        canWrite={canWrite}
        toolNames={toolNames}
        onChange={onCaseChange}
        onDeleted={() => {
          onCaseDeleted(c.id);
          reloadEvidence();
        }}
        onEvidenceChange={reloadEvidence}
      />
    );
  }

  return (
    <Card>
      <CardHeader className="flex flex-row flex-wrap items-center gap-2 space-y-0">
        <CardTitle className="flex items-center gap-2 text-sm">
          <FolderOpen className="size-4 text-muted-foreground" />
          Takedown
        </CardTitle>
        {cases && cases.length > 0 && (
          <span className="text-xs text-muted-foreground">
            {openCases.length} {openCases.length === 1 ? "caso abierto" : "casos abiertos"} ·{" "}
            {closedCases.length} {closedCases.length === 1 ? "resuelto" : "resueltos"}
          </span>
        )}
        {canWrite && (
          <Button
            size="sm"
            className="ml-auto h-7 text-xs"
            disabled={cases === undefined}
            onClick={() => setDialog({ route: null })}
          >
            <Plus /> Nuevo caso
          </Button>
        )}
      </CardHeader>
      <CardContent className="grid gap-4">
        {error && <p className="text-sm text-destructive">{error}</p>}

        {ctx && hasContext && (
          <div className="flex flex-wrap items-center gap-2 text-xs">
            {ctx.nature && (
              <Badge
                variant="outline"
                className="border-transparent bg-primary/15 text-primary"
                title={ASSET_NATURE_META[ctx.nature].description}
              >
                {ASSET_NATURE_META[ctx.nature].label}
              </Badge>
            )}
            {ctx.domain_age_days !== null && (
              <Badge
                variant="outline"
                className={cn(
                  "border-transparent",
                  ctx.recently_registered
                    ? "bg-warning/15 text-warning"
                    : "bg-muted text-muted-foreground",
                )}
              >
                Creado hace {ctx.domain_age_days.toLocaleString("es-ES")} días
                {ctx.recently_registered && " · registro reciente"}
              </Badge>
            )}
            {ctx.resolves !== null && (
              <Badge
                variant="outline"
                className={cn(
                  "border-transparent",
                  ctx.resolves ? "bg-muted text-muted-foreground" : "bg-success/15 text-success",
                )}
              >
                {ctx.resolves ? "Resuelve" : "No resuelve"}
              </Badge>
            )}
            {ctx.behind_cdn.map((cdn) => (
              <Badge
                key={cdn}
                variant="outline"
                className="border-transparent bg-info/15 text-info"
              >
                Detrás de {cdn}
              </Badge>
            ))}
          </div>
        )}

        {suggestion && (
          <div className="flex flex-wrap items-center gap-3 rounded-md bg-primary/10 px-3 py-2 text-sm">
            <span>
              Ya se ha enviado una petición: ¿pasar el activo a «
              {ASSET_STATUS_META[suggestion].label}»?
            </span>
            {canWrite && (
              <Button
                size="sm"
                className="h-7 text-xs"
                disabled={busy}
                onClick={() => {
                  setBusy(true);
                  onApplySuggestion(suggestion).finally(() => setBusy(false));
                }}
              >
                Marcar como {ASSET_STATUS_META[suggestion].label}
              </Button>
            )}
          </div>
        )}

        {/* Casos abiertos: lo principal. */}
        <section className="grid gap-2">
          <h4 className="text-xs font-medium tracking-wide text-muted-foreground uppercase">
            Casos abiertos
          </h4>
          {cases === undefined ? (
            <Loader2 className="size-4 animate-spin text-muted-foreground" />
          ) : openCases.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              Sin casos abiertos. Abre uno desde una vía o con «Nuevo caso»; si ya enviaste el
              correo, arrástralo en el caso nuevo y se rellena solo.
            </p>
          ) : (
            <ul className="grid gap-2">{openCases.map(caseItem)}</ul>
          )}
        </section>

        {/* Vías: todas, siempre. Abrir un caso desde una vía no la quita de la lista; cada vía
            muestra sus casos. */}
        {applicable && (
          <section className="grid gap-2">
            <h4 className="text-xs font-medium tracking-wide text-muted-foreground uppercase">
              Vías
            </h4>
            {!data && <Loader2 className="size-4 animate-spin text-muted-foreground" />}
            {data && routes.length === 0 && (
              <p className="text-sm text-muted-foreground">
                Aún no hay ninguna vía con canal de reporte identificado.
              </p>
            )}
            {routes.length > 0 && (
              <ol className="grid gap-2">
                {routes.map((route, i) => (
                  <RouteRow
                    key={keyOf(route)}
                    route={route}
                    position={i + 1}
                    toolNames={toolNames}
                    cases={(cases ?? []).filter((c) => caseRouteKey(c) === keyOf(route))}
                    onShowCase={(caseId) => setExpanded((prev) => new Set(prev).add(caseId))}
                    onOpenCase={canWrite ? () => setDialog({ route }) : undefined}
                    onAddProvider={
                      canWriteProvider
                        ? (d) => setProviderForm({ provider: null, data: d })
                        : undefined
                    }
                    onAddToExisting={
                      canWriteProvider ? (id, d) => void addToExisting(id, d) : undefined
                    }
                  />
                ))}
              </ol>
            )}
          </section>
        )}

        {closedCases.length > 0 && (
          <Folded title={`Resueltos (${closedCases.length})`}>
            <ul className="grid gap-2">{closedCases.map(caseItem)}</ul>
          </Folded>
        )}

        {pendingCount > 0 && (
          <Folded title={`Proveedores por completar (${pendingCount})`}>
            <div className="grid gap-1.5">
              <p className="text-xs text-muted-foreground">
                Lo que falta para tener más vías: dar de alta en el catálogo los proveedores
                descubiertos (o su canal de reporte) y completar los datos del activo.
              </p>
              {missingTools.length > 0 && (
                <p className="flex items-start gap-2 rounded-md bg-warning/10 px-3 py-2 text-xs text-warning">
                  <AlertTriangle className="mt-px size-3.5 shrink-0" />
                  Faltan datos para completar las vías: ejecuta{" "}
                  {missingTools.map((k) => toolNames[k] ?? k).join(", ")}.
                </p>
              )}
              <ul className="grid gap-1.5">
                {toComplete.map((r) => (
                  <PendingProvider
                    key={`${r.kind}-${r.provider}-${r.suggest_domain}`}
                    route={r}
                    toolNames={toolNames}
                    onAddProvider={
                      canWriteProvider
                        ? (d) => setProviderForm({ provider: null, data: d })
                        : undefined
                    }
                    onAddToExisting={
                      canWriteProvider ? (id, d) => void addToExisting(id, d) : undefined
                    }
                    onRegisterDomain={canWrite ? (d) => void registerDomain(d) : undefined}
                  />
                ))}
              </ul>
            </div>
          </Folded>
        )}

        {assetFiles.length > 0 && (
          <Folded title={`Ficheros del activo sin caso (${assetFiles.length})`}>
            <p className="text-xs text-muted-foreground">
              Los guardan las herramientas (p. ej. «Contenido descargable»). Se anexan a un caso
              desde el propio caso.
            </p>
            <AssetFiles items={assetFiles} toolNames={toolNames} />
          </Folded>
        )}
      </CardContent>

      <CaseDialog
        open={dialog !== null}
        // Por defecto, la vía pulsada o la primera sin caso abierto; el correo puede elegir otra.
        initialRoute={dialog?.route ?? firstFreeRoute}
        routes={routes}
        assetId={assetId}
        assetValue={assetValue}
        assetFiles={assetFiles}
        onOpenChange={(open) => !open && setDialog(null)}
        onCreated={(created) => {
          onCaseChange(created);
          setExpanded((prev) => new Set(prev).add(created.id));
          setDialog(null);
          reloadEvidence();
        }}
      />
      <ProviderFormDialog
        open={providerForm !== null}
        onOpenChange={(open) => !open && setProviderForm(null)}
        provider={providerForm?.provider ?? null}
        initial={providerForm?.data}
        onSaved={() => setRoutesReload((r) => r + 1)}
      />
    </Card>
  );
}

/** Sección plegada, con menos protagonismo. */
function Folded({ title, children }: { title: string; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="grid gap-2 border-t pt-3">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className="flex w-fit items-center gap-1 text-xs font-medium text-muted-foreground hover:text-foreground"
      >
        <ChevronRight className={cn("size-3.5 transition-transform", open && "rotate-90")} />
        {title}
      </button>
      {open && children}
    </div>
  );
}

/** Una vía: quién, por qué, sus canales, sus casos (abiertos y resueltos) y «Abrir caso». */
function RouteRow({
  route,
  position,
  toolNames,
  cases,
  onShowCase,
  onOpenCase,
  onAddProvider,
  onAddToExisting,
}: {
  route: TakedownRoute;
  position: number;
  toolNames: Record<string, string>;
  /** Casos de esta vía, abiertos y resueltos. */
  cases: TakedownCase[];
  /** Despliega un caso abierto en «Casos abiertos». */
  onShowCase: (caseId: string) => void;
  onOpenCase?: () => void;
  onAddProvider?: (data: ProviderCreate) => void;
  onAddToExisting?: (providerId: string, data: ProviderCreate) => void;
}) {
  const first = position === 1;
  // Proveedor descubierto que no está en el catálogo: se puede dar de alta desde la propia vía.
  const suggestion = route.provider_id ? null : route.suggest_provider;
  const existingId = route.suggest_existing_provider_id;
  return (
    <li
      className={cn(
        "grid list-none gap-2 rounded-lg border p-3",
        first && "border-primary/40 bg-primary/5",
      )}
    >
      <div className="flex flex-wrap items-center gap-2">
        <span
          className={cn(
            "flex size-6 shrink-0 items-center justify-center rounded-full text-xs font-semibold",
            first ? "bg-primary text-primary-foreground" : "bg-muted text-muted-foreground",
          )}
          title="Orden recomendado"
        >
          {position}
        </span>
        <Badge variant="secondary">{KIND_LABELS[route.kind]}</Badge>
        {route.also_kinds.map((k) => (
          <Badge
            key={k}
            variant="outline"
            title={`El mismo proveedor también es el ${KIND_LABELS[k].toLowerCase()} del activo`}
          >
            + {KIND_LABELS[k]}
          </Badge>
        ))}
        {route.provider &&
          (route.provider_id ? (
            <Link
              to={`/providers?id=${route.provider_id}`}
              className="text-sm font-medium hover:underline"
              title="Ver en el catálogo de proveedores"
            >
              {route.provider}
            </Link>
          ) : (
            <span className="text-sm font-medium">{route.provider}</span>
          ))}
        {route.found_by.map((source) => (
          <FoundBy key={source} source={source} toolNames={toolNames} />
        ))}
        {first && <span className="text-xs text-primary">Recomendada</span>}
        <div className="ml-auto flex flex-wrap items-center gap-2">
          {/* Si ya hay un proveedor equivalente en el catálogo, se propone añadirle lo descubierto
              (la opción principal) y, como alternativa, crear uno nuevo. */}
          {suggestion && existingId && onAddToExisting && (
            <Button
              size="sm"
              variant="outline"
              className="h-7 border-warning/40 text-xs text-warning hover:bg-warning/10 hover:text-warning"
              onClick={() => onAddToExisting(existingId, suggestion)}
              title="Parece un proveedor del catálogo: añadirle lo descubierto para reconocerlo en adelante"
            >
              <BookPlus /> Añadir a {route.suggest_existing_provider}
            </Button>
          )}
          {suggestion && onAddProvider && (
            <Button
              size="sm"
              variant="outline"
              className={cn(
                "h-7 text-xs",
                existingId
                  ? "text-muted-foreground"
                  : "border-warning/40 text-warning hover:bg-warning/10 hover:text-warning",
              )}
              onClick={() => onAddProvider(suggestion)}
              title="Proveedor descubierto que no está en el catálogo: darlo de alta para reconocerlo en adelante"
            >
              <BookPlus /> {existingId ? "Crear nuevo" : "Añadir al catálogo"}
            </Button>
          )}
          {onOpenCase && (
            <Button size="sm" variant="outline" className="h-7 text-xs" onClick={onOpenCase}>
              <Send /> Abrir caso
            </Button>
          )}
        </div>
      </div>
      <p className="text-sm text-muted-foreground">{route.reason}</p>
      {cases.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5 text-xs">
          {cases.map((c) => {
            const meta = CASE_STATUS_META[c.status];
            return isOpen(c.status) ? (
              <button
                key={c.id}
                type="button"
                onClick={() => onShowCase(c.id)}
                className={cn("rounded-md px-2 py-0.5 hover:underline", meta.className)}
                title="Ver el caso arriba, en «Casos abiertos»"
              >
                Caso {c.number} · {meta.label.toLowerCase()}
              </button>
            ) : (
              <span key={c.id} className={cn("rounded-md px-2 py-0.5 opacity-70", meta.className)}>
                Caso {c.number} · {meta.label.toLowerCase()}
              </span>
            );
          })}
        </div>
      )}
      {route.via_asset_id && route.via_asset_value && (
        <p className="text-xs text-muted-foreground">
          Vía del dominio{" "}
          <Link to={`/assets/${route.via_asset_id}`} className="font-mono hover:underline">
            {defang(route.via_asset_value)}
          </Link>
        </p>
      )}
      {route.notes.length > 0 && (
        <p className="text-xs text-muted-foreground">{route.notes.join(" · ")}</p>
      )}
      {route.channels.length > 0 ? (
        <div className="flex flex-wrap gap-2">
          {route.channels.map((c) => (
            <ChannelChip key={`${c.kind}-${c.value}`} channel={c} />
          ))}
        </div>
      ) : (
        <p className="flex items-center gap-1.5 text-xs text-warning">
          <AlertTriangle className="size-3.5 shrink-0" />
          Sin canal de reporte conocido: se puede abrir el caso con uno a mano (y completarlo en
          «Proveedores por completar»).
        </p>
      )}
    </li>
  );
}

/** Proveedor por completar: descubierto y no está en el catálogo, sin canal de reporte, o un
 * dominio que conviene registrar como activo. */
function PendingProvider({
  route: r,
  toolNames,
  onAddProvider,
  onAddToExisting,
  onRegisterDomain,
}: {
  route: TakedownRoute;
  toolNames: Record<string, string>;
  onAddProvider?: (data: ProviderCreate) => void;
  onAddToExisting?: (providerId: string, data: ProviderCreate) => void;
  onRegisterDomain?: (domain: string) => void;
}) {
  const suggestion = r.provider_id ? null : r.suggest_provider;
  const existingId = r.suggest_existing_provider_id;
  const status = r.suggest_domain
    ? "el dominio no está registrado como activo"
    : r.provider_id
      ? "en el catálogo, sin canal de reporte"
      : r.channels.length > 0
        ? "no está en el catálogo"
        : "no está en el catálogo ni tiene canal";
  return (
    <li className="flex flex-wrap items-center gap-2 rounded-md bg-muted/40 px-2.5 py-1.5 text-xs">
      <Badge variant="secondary">{KIND_LABELS[r.kind]}</Badge>
      {r.suggest_domain ? (
        <span className="font-mono">{defang(r.suggest_domain)}</span>
      ) : r.provider_id ? (
        <Link to={`/providers?id=${r.provider_id}`} className="font-medium hover:underline">
          {r.provider}
        </Link>
      ) : (
        <span className="font-medium">{r.provider}</span>
      )}
      {r.found_by.map((source) => (
        <FoundBy key={source} source={source} toolNames={toolNames} />
      ))}
      <span className="text-muted-foreground">{status}</span>
      {r.suggest_domain && onRegisterDomain && (
        <Button
          size="sm"
          variant="outline"
          className="ml-auto h-6 text-xs"
          onClick={() => onRegisterDomain(r.suggest_domain ?? "")}
        >
          <Plus /> Registrar como activo
        </Button>
      )}
      {suggestion && existingId && onAddToExisting && (
        <Button
          size="sm"
          variant="outline"
          className="ml-auto h-6 text-xs"
          onClick={() => onAddToExisting(existingId, suggestion)}
          title="Parece un proveedor del catálogo: añadirle lo descubierto"
        >
          <BookPlus /> Añadir a {r.suggest_existing_provider}
        </Button>
      )}
      {suggestion && onAddProvider && (
        <Button
          size="sm"
          variant="outline"
          className={cn("h-6 text-xs", !existingId && "ml-auto")}
          onClick={() => onAddProvider(suggestion)}
        >
          <BookPlus /> {existingId ? "Crear nuevo" : "Añadir al catálogo"}
        </Button>
      )}
    </li>
  );
}

/** Herramienta (o el catálogo) con la que se identificó la vía, con su icono. */
function FoundBy({ source, toolNames }: { source: string; toolNames: Record<string, string> }) {
  const catalog = source === "catalog";
  const name = catalog ? "Catálogo" : (toolNames[source] ?? source);
  return (
    <span
      className="inline-flex items-center gap-1 rounded-full bg-primary/15 px-1.5 py-0.5 text-[11px] text-primary"
      title={
        catalog
          ? "Identificada con el catálogo de proveedores (TLD, plataforma o tipo de activo)"
          : `Identificada con la herramienta ${name}`
      }
    >
      {catalog ? <BookUser className="size-3" /> : <ToolIcon toolKey={source} className="size-3" />}
      {name}
    </span>
  );
}

/** Canal de contacto: los formularios y webs se abren; emails y teléfonos se copian o abren. */
function ChannelChip({ channel }: { channel: TakedownChannel }) {
  const Icon = CHANNEL_ICONS[channel.kind];
  const [copied, setCopied] = useState(false);

  async function copy() {
    await navigator.clipboard.writeText(channel.value);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  }

  if (channel.kind === "form" || channel.kind === "web") {
    return (
      <a
        href={channel.value}
        target="_blank"
        rel="noopener noreferrer"
        title={channel.value}
        className={cn(
          "inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs hover:bg-accent",
          // Enlace de referencia (no de denuncia): más discreto.
          channel.informational && "border-dashed text-muted-foreground",
        )}
      >
        <Icon className={cn("size-3.5", channel.informational ? "" : "text-primary")} />
        {channel.label}
        {channel.preferred && <PreferredStar />}
      </a>
    );
  }

  const href = channel.kind === "email" ? `mailto:${channel.value}` : `tel:${channel.value}`;
  return (
    <span className="inline-flex items-center rounded-md border text-xs" title={channel.label}>
      <a href={href} className="inline-flex items-center gap-1.5 px-2.5 py-1 hover:bg-accent">
        <Icon className="size-3.5 text-primary" />
        <span className="font-mono">{channel.value}</span>
        {channel.preferred && <PreferredStar />}
      </a>
      <Button
        variant="ghost"
        size="icon"
        className="size-6 rounded-l-none border-l [&_svg]:size-3"
        onClick={() => void copy()}
        aria-label={`Copiar ${channel.value}`}
      >
        {copied ? <Check className="text-success" /> : <Copy />}
      </Button>
    </span>
  );
}

function PreferredStar() {
  return (
    <span title="Canal preferido según el catálogo">
      <Star className="size-3 fill-warning text-warning" aria-label="Canal preferido" />
    </span>
  );
}
