import { useContext, useEffect, useState, type ReactNode } from "react";
import {
  ArrowLeft,
  Building2,
  ChevronRight,
  Coins,
  Fingerprint,
  Loader2,
} from "lucide-react";
import { Link, useLocation, useParams } from "react-router";

import { SearchableSelect } from "@/components/common/SearchableSelect";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { cn, defang, formatUtc } from "@/lib/utils";
import { ApiError } from "@/services/api";
import { assetsApi } from "@/services/assets";
import { iocsApi } from "@/services/iocs";
import { casesApi } from "@/services/cases";
import { providersApi } from "@/services/providers";
import { toolsApi } from "@/services/tools";
import { vpsApi } from "@/services/vps";
import type {
  AssetNature,
  AssetPatch,
  AssetRead,
  AssetStatus,
  AssetHistoryEntry,
} from "@/types/assets";
import type { TakedownCase } from "@/types/cases";
import type { ClientRead } from "@/types/clients";
import type { AssetPropertyChange, ToolRead, ToolRun } from "@/types/tools";
import type { Ioc } from "@/types/iocs";
import type { WebCapture, WebHostSummary } from "@/types/webCaptures";

import { useAuth } from "../auth/authContext";
import { upsertCase } from "../cases/caseMeta";
import { TakedownCard } from "../cases/TakedownCard";
import { AssetIocsButton } from "../iocs/AssetIocsButton";
import { useAppSettings } from "../settings/useAppSettings";
import { IocMarksProvider, IocToggle } from "../iocs/IocMarks";
import { AssetChangeLog } from "../tools/AssetChangeLog";
import { AssetToolTile } from "../tools/AssetToolTile";
import { DirectEgressContext } from "../tools/directEgress";
import { isActiveRun } from "../tools/toolMeta";
import { ToolMarker } from "../tools/ToolMarker";
import type { VpsStatus } from "../tools/vpsStatus";

import { AssetHistory } from "./AssetHistory";
import { AssetStatusBadge } from "./AssetStatusBadge";
import { AssetStatusDiagram } from "./AssetStatusDiagram";
import { StatusChangeDialog, STATUS_NOTE_MAX } from "./StatusChangeDialog";
import { ASSET_STATUS_META } from "./assetStatuses";
import { ASSET_NATURES, ASSET_NATURE_META } from "./assetNatures";
import { InlineDateTime } from "./InlineDateTime";
import { InlineText } from "./InlineText";
import { LivenessField } from "./liveness";
import { InlineNotes } from "./InlineNotes";
import { RedirectChain } from "./RedirectChain";
import { flagged as isFlagged, visitsOf } from "./webVisits";
import { ASSET_TYPE_META } from "./assetTypes";
import { CopyButton } from "./CopyButton";
import { DownloadField } from "./DownloadField";
import {
  ReputationField,
  ShortenerField,
  WaybackField,
} from "./ToolResultFields";
import { HostingField } from "./HostingField";
import { DnsRecordsField } from "./DnsRecordsField";
import { SubdomainsField } from "./SubdomainsField";
import { DomainTreeField } from "./DomainTreeField";
import { WebsCard } from "./WebsCard";
import { backSearch } from "./useAssetFilters";

/** Valor de los desplegables para «sin cliente» / «sin determinar». */
const NONE = "none";
/** Máximo del ticket (schemas/asset.py → TICKET_MAX). */
const TICKET_MAX = 500;

interface AssetDetailPageProps {
  clients: ClientRead[];
  /** Se llama tras editar, cambiar de estado o eliminar (p. ej. para refrescar contadores). */
  onChange: () => void;
}

export function AssetDetailPage({ clients, onChange }: AssetDetailPageProps) {
  const { assetId = "" } = useParams();
  const location = useLocation();
  const backTo = `/${backSearch(location.state)}`;

  const [asset, setAsset] = useState<AssetRead | null>(null);
  const [changes, setChanges] = useState<AssetHistoryEntry[]>([]);
  const [tools, setTools] = useState<ToolRead[]>([]);
  const [runs, setRuns] = useState<ToolRun[]>([]);
  const [propertyChanges, setPropertyChanges] = useState<AssetPropertyChange[]>(
    [],
  );
  const [error, setError] = useState<string | null>(null);
  const [version, setVersion] = useState(0);
  const [patchError, setPatchError] = useState<string | null>(null);
  const [webHosts, setWebHosts] = useState<WebHostSummary[] | null>(null);
  const [discoveredRoutes, setDiscoveredRoutes] = useState<WebCapture[] | null>(
    null,
  );
  const [webHostsError, setWebHostsError] = useState<string | null>(null);
  // Dominios dados de alta desde una URL: cambian sus vías de takedown (las del dominio).
  const [domainsVersion, setDomainsVersion] = useState(0);
  // Sin permiso (lector), cliente, naturaleza, notas, fechas y estado solo se muestran.
  const { can, seesUnassigned } = useAuth();
  const canWrite = can("asset.write");
  const egress = useContext(DirectEgressContext);
  // Casos de takedown del activo (`undefined` = cargando).
  const [cases, setCases] = useState<TakedownCase[] | undefined>(undefined);
  const updateCase = (updated: TakedownCase) =>
    setCases((prev) => upsertCase(prev, updated));
  // Estado elegido en el diagrama del ciclo de vida, pendiente de confirmar.
  const [statusTarget, setStatusTarget] = useState<AssetStatus | null>(null);

  useEffect(() => {
    let cancelled = false;
    casesApi
      .forAsset(assetId)
      .then((c) => {
        if (!cancelled) setCases(c);
      })
      .catch(() => {
        if (!cancelled) setCases([]);
      });
    return () => {
      cancelled = true;
    };
  }, [assetId, version]);

  useEffect(() => {
    let cancelled = false;
    Promise.all([
      assetsApi.get(assetId),
      assetsApi.history(assetId),
      assetsApi.toolRuns(assetId),
      assetsApi.propertyChanges(assetId),
    ])
      .then(([data, history, toolRuns, props]) => {
        if (cancelled) return;
        setAsset(data);
        setChanges(history);
        setRuns(toolRuns.items);
        setPropertyChanges(props);
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        if (
          err instanceof ApiError &&
          (err.status === 404 || err.status === 422)
        ) {
          setError("El activo no existe o ha sido eliminado.");
        } else {
          setError(err instanceof Error ? err.message : String(err));
        }
      });
    return () => {
      cancelled = true;
    };
  }, [assetId, version]);

  // Última captura por host (herramienta «web») y rutas descubiertas («dirbuster»): las usan los
  // recuentos de «Detalles» y la caja de Webs. Se recargan cuando cambia el activo o tras una
  // ejecución de herramienta. Los dominios tienen webs por host; las URLs, solo rutas descubiertas.
  const isWebAsset = asset?.type === "domain" || asset?.type === "url";
  const assetUpdatedAt = asset?.updated_at;
  useEffect(() => {
    if (!isWebAsset) return;
    let cancelled = false;
    Promise.all([
      assetsApi.webHosts(assetId),
      assetsApi.discoveredRoutes(assetId),
    ])
      .then(([hosts, routes]) => {
        if (cancelled) return;
        setWebHosts(hosts);
        setDiscoveredRoutes(routes);
      })
      .catch((err: unknown) => {
        if (!cancelled)
          setWebHostsError(err instanceof Error ? err.message : String(err));
      });
    return () => {
      cancelled = true;
    };
  }, [assetId, isWebAsset, assetUpdatedAt, version]);

  useEffect(() => {
    toolsApi
      .list()
      .then(setTools)
      .catch(() => setTools([]));
  }, []);

  // IOCs marcados en el activo: los botones «IOC» del detalle y el botón «IOCs» de la cabecera.
  const [iocs, setIocs] = useState<Ioc[] | null>(null);
  const [iocsVersion, setIocsVersion] = useState(0);
  useEffect(() => {
    let cancelled = false;
    iocsApi
      .list({ asset_id: assetId, limit: 2000 })
      .then((res) => {
        if (!cancelled) setIocs(res.items);
      })
      .catch(() => {
        if (!cancelled) setIocs([]);
      });
    return () => {
      cancelled = true;
    };
  }, [assetId, iocsVersion]);

  // Nombre del proveedor del catálogo por ASN, para titular los bloques de Hosting (se recarga con
  // el activo: p. ej. tras dar de alta un proveedor desde las vías de takedown).
  const [providerByAsn, setProviderByAsn] = useState<Map<number, string>>(
    new Map(),
  );
  useEffect(() => {
    providersApi
      .list()
      .then((providers) => {
        const map = new Map<number, string>();
        for (const p of providers) {
          if (!p.active) continue;
          for (const asn of p.match_rules.asns)
            if (!map.has(asn)) map.set(asn, p.name);
        }
        setProviderByAsn(map);
      })
      .catch(() => setProviderByAsn(new Map()));
  }, [assetId, version]);

  // Mientras haya ejecuciones en cola o en curso, recargar para ver su resultado.
  const hasActiveRuns = runs.some((r) => isActiveRun(r.status));
  useEffect(() => {
    if (!hasActiveRuns) return;
    const id = setTimeout(() => setVersion((v) => v + 1), 2000);
    return () => clearTimeout(id);
  }, [hasActiveRuns, version]);

  // Disponibilidad del VPS, solo si alguna herramienta de este activo sale por él: la misma
  // comprobación que hace el worker antes de ejecutar (levanta el túnel si hace falta). Se repite
  // cada minuto para que la marca refleje si el túnel cae.
  const usesVps =
    asset !== null &&
    tools.some(
      (t) =>
        t.supports_vps &&
        t.config.use_vps &&
        t.asset_types.includes(asset.type),
    );
  const [vpsStatus, setVpsStatus] = useState<VpsStatus>("checking");

  useEffect(() => {
    if (!usesVps) return;
    let cancelled = false;
    const check = () =>
      vpsApi
        .check()
        .then((res) => !cancelled && setVpsStatus(res))
        .catch(
          (err: unknown) =>
            !cancelled &&
            setVpsStatus({
              configured: false,
              available: false,
              detail: err instanceof Error ? err.message : String(err),
            }),
        );
    void check();
    const id = setInterval(() => void check(), 60_000);
    return () => {
      cancelled = true;
      clearInterval(id);
    };
  }, [usesVps]);
  // Salida de cada herramienta que toca al objetivo: el estado del VPS si sale por él, o «directa».
  // Si la configuración general no permite salir por la IP del servidor, las directas no se pueden
  // ejecutar («direct_blocked»).
  const directEgress = useAppSettings()?.allow_direct_egress ?? true;
  const vpsFor = (tool: ToolRead | undefined): VpsStatus | undefined =>
    !tool?.supports_vps
      ? undefined
      : tool.config.use_vps
        ? vpsStatus
        : directEgress
          ? "direct"
          : "direct_blocked";

  function onUpdated(updated?: AssetRead) {
    if (updated) setAsset(updated);
    setVersion((v) => v + 1);
    onChange();
  }

  /** Cliente, naturaleza, notas o detección: lo único editable del activo (además del estado). */
  async function patchAsset(data: AssetPatch) {
    if (!asset) return;
    setPatchError(null);
    onUpdated(await assetsApi.patch(asset.id, data));
  }

  async function patchFromSelect(data: AssetPatch) {
    try {
      await patchAsset(data);
    } catch (err) {
      setPatchError(err instanceof Error ? err.message : String(err));
    }
  }

  const backLink = (
    <Link
      to={backTo}
      className="flex w-fit items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground"
    >
      <ArrowLeft className="size-4" /> Activos
    </Link>
  );

  if (error) {
    return (
      <section className="flex-1 p-4 sm:p-6">
        {backLink}
        <p className="mt-4 text-sm text-destructive">{error}</p>
      </section>
    );
  }

  if (!asset) {
    return (
      <section className="flex flex-1 items-center justify-center">
        <Loader2 className="size-5 animate-spin text-muted-foreground" />
      </section>
    );
  }

  const meta = ASSET_TYPE_META[asset.type];
  const Icon = meta.icon;
  // «dirbuster» no es una herramienta general del activo: se lanza por web desde la caja «Webs»
  // (si fuera general, en un dominio con muchas webs las recorrería todas a la vez).
  const assetTools = tools.filter(
    (t) => t.asset_types.includes(asset.type) && t.key !== "dirbuster",
  );
  const dirbusterEnabled = tools.some(
    (t) => t.key === "dirbuster" && t.config.enabled,
  );
  const toolNames = Object.fromEntries(tools.map((t) => [t.key, t.name]));
  const shown = meta.defang ? defang(asset.value) : asset.value;
  // Las URLs tienen los mismos datos que un dominio: las herramientas de dominio consultan su host
  // (WHOIS, DNS, Hosting) o su dominio registrado (Subdominios), y «Webs» captura la propia URL.
  const isUrl = asset.type === "url";
  const domainLike = asset.type === "domain" || isUrl;
  const ownHost = isUrl ? hostOf(asset.value) : asset.value;
  // Última captura de la propia URL (herramienta «web»): de ella salen «Redirección» y «URL final».
  const ownCapture = webHosts?.find((h) => h.host === ownHost)?.latest;
  const redirected =
    (ownCapture?.reachable ?? false) &&
    (ownCapture?.redirect_chain.length ?? 0) > 1;

  return (
    <IocMarksProvider
      assetId={asset.id}
      iocs={iocs ?? []}
      onChange={() => setIocsVersion((v) => v + 1)}
    >
      <section className="relative min-h-0 min-w-0 flex-1 overflow-y-auto">
        <div className="mx-auto grid max-w-6xl gap-4 p-4 sm:p-6">
          {backLink}

          {/* 1. Identificación del activo, a todo el ancho. El estado se cambia en el diagrama del
              ciclo de vida. */}
          <div className="grid gap-4">
            <header className="grid min-w-0 content-center gap-4 py-2">
              <div className="flex items-center gap-2 text-sm text-muted-foreground">
                <span
                  className="font-mono font-medium text-foreground"
                  title="ID del activo (no cambia nunca)"
                >
                  #{asset.number}
                </span>
                <Icon className="size-4 text-primary" />
                {meta.label}
                {asset.platform && <> · {asset.platform}</>}
              </div>
              <h2 className="flex items-start gap-1.5 font-mono text-2xl font-semibold tracking-tight break-all">
                {shown}
                <CopyButton value={asset.value} className="mt-1" />
              </h2>
              {/* Cliente y naturaleza se cambian aquí: al pulsar el valor se abre un desplegable con
                buscador. */}
              <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-base">
                <AssetStatusBadge
                  status={asset.status}
                  className="px-3 py-1 text-sm"
                />
                <SearchableSelect
                  value={asset.client?.id ?? NONE}
                  options={[
                    // Quien no ve los activos sin cliente no puede dejarlo sin cliente.
                    ...(seesUnassigned
                      ? [{ value: NONE, label: "Sin cliente", muted: true }]
                      : []),
                    ...clients.map((c) => ({ value: c.id, label: c.name })),
                  ]}
                  onSelect={(v) =>
                    patchFromSelect({ client_id: v === NONE ? null : v })
                  }
                  searchPlaceholder="Buscar cliente…"
                  emptyText="Ningún cliente coincide."
                  ariaLabel="Cambiar cliente"
                  readOnly={!canWrite}
                >
                  <span className="flex items-center gap-1.5">
                    <Building2 className="size-4 shrink-0 text-muted-foreground" />
                    {asset.client?.name ?? (
                      <span className="text-muted-foreground">Sin cliente</span>
                    )}
                  </span>
                </SearchableSelect>
                <SearchableSelect
                  value={asset.nature ?? NONE}
                  options={[
                    { value: NONE, label: "Sin determinar", muted: true },
                    ...ASSET_NATURES.map((n) => ({
                      value: n,
                      label: ASSET_NATURE_META[n].label,
                      description: ASSET_NATURE_META[n].description,
                    })),
                  ]}
                  onSelect={(v) =>
                    patchFromSelect({
                      nature: v === NONE ? null : (v as AssetNature),
                    })
                  }
                  searchPlaceholder="Buscar naturaleza…"
                  ariaLabel="Cambiar naturaleza"
                  readOnly={!canWrite}
                >
                  <span className="flex items-center gap-1.5">
                    <Fingerprint className="size-4 shrink-0 text-muted-foreground" />
                    {asset.nature ? (
                      ASSET_NATURE_META[asset.nature].label
                    ) : (
                      <span className="text-muted-foreground">
                        Naturaleza sin determinar
                      </span>
                    )}
                  </span>
                </SearchableSelect>
                {/* «No consume crédito»: solo si su cliente tiene créditos (y la opción general está
                    activada; si no, el backend no envía `credits`). */}
                {clients.find((c) => c.id === asset.client?.id)?.credits && (
                  <SearchableSelect
                    value={asset.credit_exempt ? "exempt" : "counts"}
                    options={[
                      {
                        value: "counts",
                        label: "Consume crédito",
                        description: "Gasta un crédito del cliente.",
                      },
                      {
                        value: "exempt",
                        label: "No consume crédito",
                        description:
                          "Tras analizarlo, no debe gastar un crédito del cliente.",
                      },
                    ]}
                    onSelect={(v) =>
                      patchFromSelect({ credit_exempt: v === "exempt" })
                    }
                    ariaLabel="Cambiar si consume crédito"
                    readOnly={!canWrite}
                  >
                    <span className="flex items-center gap-1.5">
                      <Coins className="size-4 shrink-0 text-muted-foreground" />
                      {asset.credit_exempt ? (
                        "No consume crédito"
                      ) : (
                        <span className="text-muted-foreground">
                          Consume crédito
                        </span>
                      )}
                    </span>
                  </SearchableSelect>
                )}
                {/* IOCs del activo: marcados y propuestos por las herramientas, en una ventana. */}
                <AssetIocsButton
                  assetId={asset.id}
                  iocs={iocs}
                  reloadKey={`${version}-${iocsVersion}`}
                  toolNames={toolNames}
                  onChange={() => setIocsVersion((v) => v + 1)}
                />
              </div>
              {patchError && (
                <p className="text-sm text-destructive">{patchError}</p>
              )}
              {/* Notas: siempre visibles, aunque estén vacías; se editan al pulsarlas. */}
              <div className="max-w-3xl">
                <InlineNotes
                  notes={asset.notes}
                  onSave={(notes) => patchAsset({ notes })}
                  readOnly={!canWrite}
                />
              </div>
            </header>
          </div>

          {/* 2. Ciclo de vida, con el historial de estados a la derecha (más estrecho y del mismo
              alto: en escritorio ocupa el alto del ciclo de vida y hace scroll por dentro). */}
          <div className="grid gap-4 lg:grid-cols-[1fr_300px]">
            {/* Ciclo de vida: también es donde se cambia el estado (pulsando un estado), con la
                sugerencia de las reglas del ciclo de vida encima. */}
            <Card>
              <CardHeader>
                <CardTitle className="text-sm">Ciclo de vida</CardTitle>
              </CardHeader>
              <CardContent className="grid gap-4">
                {asset.status_suggestion && (
                  <StatusSuggestion
                    asset={asset}
                    onChanged={onUpdated}
                    readOnly={!canWrite}
                  />
                )}
                <AssetStatusDiagram
                  status={asset.status}
                  changes={changes.filter((c) => c.field === "status")}
                  onSelect={canWrite ? setStatusTarget : undefined}
                />
                <StatusChangeDialog
                  asset={asset}
                  to={statusTarget}
                  onOpenChange={(open) => !open && setStatusTarget(null)}
                  onChanged={(updated) => {
                    setStatusTarget(null);
                    onUpdated(updated);
                  }}
                />
              </CardContent>
            </Card>
            <div className="relative min-h-0">
              <Card className="max-h-[28rem] gap-3 lg:absolute lg:inset-0 lg:max-h-none">
                <CardHeader>
                  <CardTitle className="text-sm">
                    Historial de estados
                  </CardTitle>
                </CardHeader>
                <CardContent className="min-h-0 flex-1 overflow-x-hidden overflow-y-auto">
                  <AssetHistory changes={changes} />
                </CardContent>
              </Card>
            </div>
          </div>

          {/* 3. Detalles, a todo el ancho */}
          <Card>
            <CardHeader>
              <CardTitle className="text-sm">Detalles</CardTitle>
            </CardHeader>
            {/* Dos columnas solo si la caja es ancha (container query), si no apiladas. */}
            <CardContent className="@container">
              <div className="grid gap-x-10 gap-y-5 @3xl:grid-cols-2">
                <section className="min-w-0">
                  <h3 className="mb-3 text-xs font-medium tracking-wide text-muted-foreground uppercase">
                    Dato del artefacto
                  </h3>
                  <dl className="grid content-start gap-x-6 gap-y-3 sm:grid-cols-[150px_1fr]">
                    <Field label="Tipo">{meta.label}</Field>
                    <Field label="Valor">
                      <span className="font-mono text-sm break-all">
                        {shown}
                      </span>
                    </Field>
                    {domainLike && (
                      <DomainTreeField
                        label="Dominio"
                        assetId={asset.id}
                        assetType={asset.type}
                        value={asset.value}
                        clientId={asset.client?.id ?? null}
                        onRegistered={() => setDomainsVersion((v) => v + 1)}
                      />
                    )}
                    <Field label="En línea">
                      <span className="flex flex-wrap items-start gap-2">
                        <LivenessField asset={asset} />
                        <ToolMarker
                          field="liveness_state"
                          current={asset.liveness_state}
                          changes={propertyChanges}
                          toolNames={toolNames}
                        />
                      </span>
                    </Field>
                    {domainLike && (
                      <>
                        <Field label="IPv4">
                          <ResolvedIps
                            records={asset.dns_records}
                            rtype="A"
                            marker={
                              <ToolMarker
                                field="dns_records.A"
                                changes={propertyChanges}
                                toolNames={toolNames}
                              />
                            }
                          />
                        </Field>
                        <Field label="IPv6">
                          <ResolvedIps
                            records={asset.dns_records}
                            rtype="AAAA"
                            marker={
                              <ToolMarker
                                field="dns_records.AAAA"
                                changes={propertyChanges}
                                toolNames={toolNames}
                              />
                            }
                          />
                        </Field>
                        {isUrl && (
                          <Field label="Redirección">
                            <Redirection
                              capture={ownCapture}
                              loading={webHosts === null && !webHostsError}
                            />
                          </Field>
                        )}
                        {/* En URLs, «URL final» solo si redirige (si no, es la propia URL). */}
                        {(!isUrl || redirected) && (
                          <Field label={isUrl ? "URL final" : "URL raíz"}>
                            <RootUrl
                              host={ownHost}
                              isUrl={isUrl}
                              hosts={webHosts ?? (webHostsError ? [] : null)}
                            />
                          </Field>
                        )}
                      </>
                    )}
                    {domainLike && (
                      <Field label="Registros DNS">
                        <DnsRecordsField
                          records={asset.dns_records}
                          marker={
                            <ToolMarker
                              field="dns_records"
                              changes={propertyChanges}
                              toolNames={toolNames}
                            />
                          }
                        />
                      </Field>
                    )}
                    {domainLike && (
                      <Field
                        label={
                          isUrl ? "Subdominios del dominio" : "Subdominios"
                        }
                      >
                        <SubdomainsField
                          assetId={asset.id}
                          count={asset.subdomain_count}
                          marker={
                            <ToolMarker
                              field="subdomain_count"
                              current={
                                asset.subdomain_count === null
                                  ? null
                                  : String(asset.subdomain_count)
                              }
                              changes={propertyChanges}
                              toolNames={toolNames}
                            />
                          }
                        />
                      </Field>
                    )}
                    {isUrl && (
                      <Field label="Indicios de phishing">
                        <PhishingCount hosts={webHosts} single />
                      </Field>
                    )}
                    {isUrl && (
                      <Field label="Contenido descargable">
                        <DownloadField
                          assetId={asset.id}
                          refreshKey={version}
                        />
                      </Field>
                    )}
                    {isUrl && (
                      <ShortenerField
                        assetId={asset.id}
                        assetValue={asset.value}
                        clientId={asset.client?.id ?? null}
                        refreshKey={version}
                      />
                    )}
                    {domainLike && (
                      <>
                        <Field label="Reputación">
                          <ReputationField
                            assetId={asset.id}
                            reputation={asset.reputation}
                            refreshKey={version}
                            marker={
                              <ToolMarker
                                field="reputation"
                                changes={propertyChanges}
                                toolNames={toolNames}
                              />
                            }
                          />
                        </Field>
                        <Field label="Wayback Machine">
                          <WaybackField
                            assetId={asset.id}
                            refreshKey={version}
                          />
                        </Field>
                      </>
                    )}
                    {asset.type === "domain" && (
                      <>
                        <Field label="Webs">
                          <WebCount
                            hosts={webHosts}
                            count={countWebs(webHosts, false)}
                          />
                        </Field>
                        <Field label="Webs con código válido">
                          <WebCount
                            hosts={webHosts}
                            count={countWebs(webHosts, true)}
                          />
                        </Field>
                        <Field label="Webs con indicios de phishing">
                          <PhishingCount hosts={webHosts} />
                        </Field>
                      </>
                    )}
                  </dl>
                </section>
                <section className="min-w-0 border-t pt-5 @3xl:border-t-0 @3xl:border-l @3xl:pt-0 @3xl:pl-10">
                  <h3 className="mb-3 text-xs font-medium tracking-wide text-muted-foreground uppercase">
                    Dato del estado
                  </h3>
                  <dl className="grid content-start gap-x-6 gap-y-3 sm:grid-cols-[150px_1fr]">
                    <DateField label="Registro (UTC)" iso={asset.created_at} />
                    <Field label="Detección (UTC)">
                      <InlineDateTime
                        iso={asset.detected_at}
                        onSave={(detected_at) => patchAsset({ detected_at })}
                        ariaLabel="Editar fecha de detección"
                        readOnly={!canWrite}
                      />
                    </Field>
                    <Field label="Solicitado (UTC)">
                      <span className="grid gap-0.5">
                        <InlineDateTime
                          iso={asset.requested_at}
                          onSave={(requested_at) =>
                            patchAsset({ requested_at })
                          }
                          ariaLabel="Editar fecha de solicitud"
                          readOnly={!canWrite}
                        />
                        {!asset.requested_at && canWrite && (
                          <span className="text-xs text-muted-foreground">
                            Se rellena al abrir el primer caso.
                          </span>
                        )}
                      </span>
                    </Field>
                    <Field label="Ticket">
                      <InlineText
                        value={asset.ticket}
                        onSave={(ticket) => patchAsset({ ticket })}
                        ariaLabel="Editar ticket"
                        maxLength={TICKET_MAX}
                        placeholder="Referencia del ticket"
                        emptyLabel="Añadir ticket…"
                        readOnly={!canWrite}
                      />
                    </Field>
                    <Field label="Retirado (UTC)">
                      <span className="grid gap-0.5">
                        <InlineDateTime
                          iso={asset.taken_down_at}
                          onSave={(taken_down_at) =>
                            patchAsset({ taken_down_at })
                          }
                          ariaLabel="Editar fecha de retirada"
                          readOnly={!canWrite}
                        />
                        {!asset.taken_down_at && canWrite && (
                          <span className="text-xs text-muted-foreground">
                            Se rellena al pasar a «Retirado».
                          </span>
                        )}
                      </span>
                    </Field>
                    {domainLike && (
                      <DateField
                        label="Creación WHOIS (UTC)"
                        iso={asset.whois_created_at}
                        marker={
                          <ToolMarker
                            field="whois_created_at"
                            current={asset.whois_created_at}
                            changes={propertyChanges}
                            toolNames={toolNames}
                          />
                        }
                      />
                    )}
                    <DateField
                      label="Última modificación (UTC)"
                      iso={asset.updated_at}
                    />
                  </dl>
                  {/* Quién está detrás del activo: lo que usan las vías de takedown. */}
                  <h3 className="mt-5 mb-3 border-t pt-5 text-xs font-medium tracking-wide text-muted-foreground uppercase">
                    Dato del proveedor
                  </h3>
                  <dl className="grid content-start gap-x-6 gap-y-3 sm:grid-cols-[150px_1fr]">
                    {/* En dominios, solo si está alojado en una plataforma (banco.netlify.app). */}
                    {(isUrl || asset.platform) && (
                      <Field label="Plataforma">
                        <span className="flex flex-wrap items-center gap-2">
                          {asset.platform ?? <Empty />}
                          <ToolMarker
                            field="platform"
                            current={asset.platform}
                            changes={propertyChanges}
                            toolNames={toolNames}
                          />
                        </span>
                      </Field>
                    )}
                    {domainLike ? (
                      <Field label="Registrador">
                        <span className="grid gap-0.5">
                          <span className="flex flex-wrap items-center gap-2">
                            {asset.registrar ?? <Empty />}
                            {asset.registrar_iana_id && (
                              <span className="text-xs text-muted-foreground">
                                IANA {asset.registrar_iana_id}
                              </span>
                            )}
                            <ToolMarker
                              field="registrar"
                              current={asset.registrar}
                              changes={propertyChanges}
                              toolNames={toolNames}
                            />
                          </span>
                          {(asset.registrar_abuse_email ??
                            asset.registrar_abuse_phone) && (
                            <span className="font-mono text-xs text-muted-foreground">
                              abuse:{" "}
                              {[
                                asset.registrar_abuse_email,
                                asset.registrar_abuse_phone,
                              ]
                                .filter(Boolean)
                                .join(" · ")}
                            </span>
                          )}
                        </span>
                      </Field>
                    ) : (
                      <Field label="Plataforma">
                        {asset.platform ?? <Empty />}
                      </Field>
                    )}
                    {domainLike && (
                      <Field label="Registro del TLD">
                        <span className="flex flex-wrap items-center gap-2">
                          {asset.registry_name ?? <Empty />}
                          <ToolMarker
                            field="registry_name"
                            current={asset.registry_name}
                            changes={propertyChanges}
                            toolNames={toolNames}
                          />
                        </span>
                      </Field>
                    )}
                    {(domainLike || asset.type === "ip") && (
                      <Field label="Hosting">
                        <HostingField
                          hosting={asset.hosting}
                          providerByAsn={providerByAsn}
                          marker={
                            <ToolMarker
                              field="hosting"
                              changes={propertyChanges}
                              toolNames={toolNames}
                            />
                          }
                        />
                      </Field>
                    )}
                  </dl>
                </section>
              </div>
            </CardContent>
          </Card>

          {/* Takedown: los casos (cada uno, una petición a una vía), las vías sin caso abierto y
              lo que falta en el catálogo */}
          <TakedownCard
            key={asset.id}
            assetId={asset.id}
            assetValue={asset.value}
            clientId={asset.client?.id ?? null}
            cases={cases}
            onCaseChange={updateCase}
            onCaseDeleted={(id) =>
              setCases((prev) => prev?.filter((c) => c.id !== id))
            }
            focusCaseId={new URLSearchParams(location.search).get("case")}
            onApplySuggestion={async (status) => {
              const updated = await egress.changeStatus(asset, {
                status,
                note: "Sugerido por el caso: ya se ha enviado la petición",
              });
              if (updated) onUpdated(updated);
            }}
            canWrite={canWrite}
            routesKey={`${asset.updated_at}-${domainsVersion}`}
            evidenceKey={version}
            toolNames={toolNames}
          />

          {/* Webs: hosts del dominio (herramienta «web») y rutas descubiertas («dirbuster»).
              En URLs solo hay rutas descubiertas, agrupadas por el host de la URL. */}
          {isWebAsset && (
            <WebsCard
              assetId={asset.id}
              assetType={asset.type}
              assetValue={asset.value}
              hosts={webHosts}
              routes={discoveredRoutes}
              error={webHostsError}
              refreshKey={version}
              clientId={asset.client?.id ?? null}
              dirbusterEnabled={dirbusterEnabled}
              dirbusterRunning={runs.some(
                (r) => r.tool_key === "dirbuster" && isActiveRun(r.status),
              )}
              onRunStarted={() => setVersion((v) => v + 1)}
              dirbusterVps={vpsFor(tools.find((t) => t.key === "dirbuster"))}
              dirbusterUaRotation={
                tools.find((t) => t.key === "dirbuster")?.config.ua_rotation ??
                true
              }
            />
          )}

          {/* 4. Herramientas aplicables al tipo de activo */}
          <section className="grid gap-3" aria-labelledby="asset-tools-title">
            <h3 id="asset-tools-title" className="text-sm font-semibold">
              Herramientas
            </h3>
            {assetTools.length === 0 ? (
              <p className="text-sm text-muted-foreground">
                No hay herramientas para este tipo de activo.
              </p>
            ) : (
              <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
                {assetTools.map((tool) => (
                  <AssetToolTile
                    key={tool.key}
                    assetId={asset.id}
                    assetType={asset.type}
                    assetValue={asset.value}
                    schedule={asset.schedules.find(
                      (s) => s.tool_key === tool.key,
                    )}
                    assetStatus={asset.status}
                    onAssetChanged={onUpdated}
                    tool={tool}
                    activeRun={runs.some(
                      (r) => r.tool_key === tool.key && isActiveRun(r.status),
                    )}
                    refreshKey={version}
                    onRunStarted={() => setVersion((v) => v + 1)}
                    vps={vpsFor(tool)}
                    reserveVpsLine={assetTools.some((t) => t.supports_vps)}
                  />
                ))}
              </div>
            )}
          </section>

          {/* Registro de cambios hechos por herramientas */}
          <ToolChangeLogCard changes={propertyChanges} toolNames={toolNames} />
        </div>
      </section>
    </IocMarksProvider>
  );
}

/**
 * Cambio de estado que sugiere la comprobación de vida («¿Sigue en línea?»): «Retirado» si ha
 * dejado de estar en línea o «Reactivado» si ha vuelto. Se aplica con un clic, con el motivo como
 * nota del historial.
 */
function StatusSuggestion({
  asset,
  onChanged,
  readOnly,
}: {
  asset: AssetRead;
  onChanged: (updated: AssetRead) => void;
  /** Sin permiso para cambiar el estado: el aviso, sin el botón. */
  readOnly: boolean;
}) {
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const egress = useContext(DirectEgressContext);
  const to = asset.status_suggestion;
  if (!to) return null;
  const rule = asset.status_suggestion_rule ?? "?";
  const reason = asset.status_suggestion_reason;

  async function apply() {
    if (!to) return;
    setSubmitting(true);
    setError(null);
    try {
      const note = `Sugerido por la regla «${rule}»${reason ? `: ${reason}` : ""}`;
      const updated = await egress.changeStatus(asset, {
        status: to,
        note: note.slice(0, STATUS_NOTE_MAX),
      });
      if (!updated) {
        setSubmitting(false);
        return;
      }
      onChanged(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setSubmitting(false);
    }
  }

  return (
    <div
      className={cn(
        "grid gap-2 rounded-md border px-3 py-2 text-sm",
        to === "taken_down"
          ? "border-success/40 bg-success/10"
          : to === "reactivated"
            ? "border-destructive/40 bg-destructive/10"
            : "border-info/40 bg-info/10",
      )}
    >
      <p>
        <span className="font-medium">
          {to === "taken_down"
            ? "Posible caída"
            : `Sugerencia: pasar a «${ASSET_STATUS_META[to].label}»`}
        </span>
        <span className="text-muted-foreground"> · regla «{rule}»</span>
        {reason && <span className="text-muted-foreground"> · {reason}</span>}
        {asset.status_suggestion_at && (
          <span className="font-mono text-xs text-muted-foreground">
            {" "}
            ({formatUtc(asset.status_suggestion_at)})
          </span>
        )}
      </p>
      {error && <p className="text-xs text-destructive">{error}</p>}
      {!readOnly && (
        <Button
          size="sm"
          variant="outline"
          className="w-fit"
          onClick={() => void apply()}
          disabled={submitting}
        >
          {submitting && <Loader2 className="animate-spin" />}
          Marcar como {ASSET_STATUS_META[to].label}
        </Button>
      )}
    </div>
  );
}

/**
 * Hosts con web en su última captura (con cualquiera de los user agents); con `validOnly`, solo
 * los que acaban (tras seguir las redirecciones) en un código 2xx con alguno.
 */
function countWebs(
  hosts: WebHostSummary[] | null,
  validOnly: boolean,
): number | null {
  if (!hosts) return null;
  return hosts.filter(({ latest }) =>
    visitsOf(latest).some(
      (v) =>
        v.reachable &&
        (!validOnly ||
          (v.status_code !== null &&
            v.status_code >= 200 &&
            v.status_code < 300)),
    ),
  ).length;
}

function WebCount({
  hosts,
  count,
}: {
  hosts: WebHostSummary[] | null;
  count: number | null;
}) {
  if (hosts === null)
    return <Loader2 className="size-4 animate-spin text-muted-foreground" />;
  if (hosts.length === 0)
    return <span className="text-muted-foreground">Sin analizar</span>;
  return (
    <span className="font-medium">{(count ?? 0).toLocaleString("es-ES")}</span>
  );
}

/**
 * Webs cuya última captura pide datos críticos (contraseña, tarjeta, OTP…) o tiene indicadores
 * de kit, según el análisis de phishing de «Webs y capturas». En rojo si hay alguna.
 */
function PhishingCount({
  hosts,
  single = false,
}: {
  hosts: WebHostSummary[] | null;
  /** Una sola web (la de una URL): «Sí» / «No» en lugar del recuento. */
  single?: boolean;
}) {
  if (hosts === null)
    return <Loader2 className="size-4 animate-spin text-muted-foreground" />;
  const analyzed = hosts.filter((h) =>
    visitsOf(h.latest).some((v) => v.reachable && v.analysis),
  );
  if (analyzed.length === 0) {
    return (
      <span
        className="text-muted-foreground"
        title="Las capturas son anteriores al análisis de phishing: vuelve a ejecutar «Webs y capturas»"
      >
        Sin analizar
      </span>
    );
  }
  // La visita principal y las de otros user agents (un kit que solo se enseña a móviles).
  const reasons = analyzed.flatMap((h) =>
    visitsOf(h.latest)
      .filter((v) => isFlagged(v.analysis))
      .map((v) => {
        const a = v.analysis;
        const parts = [
          a?.critical.length ? `pide ${a.critical.join(", ")}` : null,
          a?.indicators.length
            ? `${a.indicators.length} indicador(es) de kit`
            : null,
        ].filter(Boolean);
        return `${defang(h.host)}${v.label ? ` (${v.label})` : ""}: ${parts.join(" · ")}`;
      }),
  );
  const flagged = analyzed.filter((h) =>
    visitsOf(h.latest).some((v) => isFlagged(v.analysis)),
  );
  return (
    <span
      className={cn("font-medium", flagged.length > 0 && "text-destructive")}
      title={
        reasons.length > 0
          ? reasons.join("\n")
          : "Ninguna web pide datos críticos ni tiene indicadores de kit"
      }
    >
      {single
        ? flagged.length > 0
          ? "Sí"
          : "No"
        : flagged.length.toLocaleString("es-ES")}
    </span>
  );
}

/**
 * ¿La URL redirige? Según su última captura de «Webs y capturas»: «Sí» con la cadena de URLs por
 * las que pasa (desplegable) o «No» con su código HTTP.
 */
function Redirection({
  capture,
  loading,
}: {
  capture: WebCapture | undefined;
  loading: boolean;
}) {
  if (loading)
    return <Loader2 className="size-4 animate-spin text-muted-foreground" />;
  if (!capture) {
    return (
      <span className="text-muted-foreground" title="Ejecuta «Webs y capturas»">
        Sin analizar
      </span>
    );
  }
  if (!capture.reachable)
    return <span className="text-muted-foreground">La URL no responde</span>;
  if (capture.redirect_chain.length < 2) {
    return (
      <span>
        No{" "}
        <span className="text-xs text-muted-foreground">
          · HTTP {capture.status_code ?? "—"} · captura{" "}
          <span className="font-mono">{formatUtc(capture.captured_at)}</span>
        </span>
      </span>
    );
  }
  return (
    <span className="grid gap-1">
      <span className="font-medium">Sí</span>
      <RedirectChain capture={capture} />
    </span>
  );
}

/**
 * Web propia del activo según la última captura de «Webs y capturas»: la raíz del dominio o, en
 * URLs, la propia URL. Muestra la URL final (tras redirecciones) y su código HTTP, con su botón IOC.
 */
function RootUrl({
  host,
  isUrl,
  hosts,
}: {
  host: string;
  isUrl: boolean;
  hosts: WebHostSummary[] | null;
}) {
  if (hosts === null)
    return <Loader2 className="size-4 animate-spin text-muted-foreground" />;
  const root = hosts.find((h) => h.host === host)?.latest;
  if (!root) return <span className="text-muted-foreground">Sin analizar</span>;
  if (!root.reachable || !root.final_url) {
    return (
      <span className="text-muted-foreground">
        {isUrl ? "La URL no responde" : "Sin web en la raíz del dominio"}
      </span>
    );
  }
  return (
    <span className="grid gap-0.5">
      <span className="flex items-start gap-1.5 font-mono text-xs break-all">
        {defang(root.final_url)}
        <IocToggle
          type="url"
          value={root.final_url}
          context={isUrl ? "URL final de la URL" : "URL raíz del dominio"}
        />
      </span>
      <span className="text-xs text-muted-foreground">
        HTTP {root.status_code ?? "—"} · captura {formatUtc(root.captured_at)}
      </span>
    </span>
  );
}

/**
 * IPs a las que resuelve el dominio (registros A o AAAA de la herramienta DNS), defanged y con su
 * botón IOC.
 */
function ResolvedIps({
  records,
  rtype,
  marker,
}: {
  records: AssetRead["dns_records"];
  rtype: "A" | "AAAA";
  marker: ReactNode;
}) {
  if (records === null) {
    return (
      <span className="flex flex-wrap items-center gap-2">
        <span className="text-muted-foreground">Sin analizar</span>
        {marker}
      </span>
    );
  }
  const ips = records[rtype] ?? [];
  return (
    <span className="flex flex-wrap items-start gap-2">
      {ips.length === 0 ? (
        <span className="text-muted-foreground">
          {Object.keys(records).length === 0
            ? "No resuelve"
            : "Sin registros " + rtype}
        </span>
      ) : (
        <span className="grid gap-0.5">
          {ips.map((ip) => (
            <span
              key={ip}
              className="flex items-center gap-1.5 font-mono text-xs"
            >
              {defang(ip)}
              <IocToggle type="ip" value={ip} context={`DNS · ${rtype}`} />
            </span>
          ))}
        </span>
      )}
      {marker}
    </span>
  );
}

/** Host de una URL (en minúsculas y punycode, como lo guarda el backend). */
function hostOf(url: string): string {
  try {
    return new URL(url).hostname.toLowerCase();
  } catch {
    return url.toLowerCase();
  }
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <>
      <dt className="text-xs text-muted-foreground sm:pt-0.5">{label}</dt>
      <dd className="min-w-0 text-sm">{children}</dd>
    </>
  );
}

function DateField({
  label,
  iso,
  marker,
}: {
  label: string;
  iso: string | null;
  marker?: ReactNode;
}) {
  return (
    <Field label={label}>
      <span className="flex flex-wrap items-center gap-2">
        {iso ? (
          <span className="font-mono text-xs whitespace-nowrap">
            {formatUtc(iso)}
          </span>
        ) : (
          <Empty />
        )}
        {marker}
      </span>
    </Field>
  );
}

function Empty({ text = "—" }: { text?: string }) {
  return <span className="text-muted-foreground">{text}</span>;
}

/**
 * Registro de cambios hechos por herramientas, plegado por defecto: la cabecera muestra cuántos
 * cambios hay y el más reciente, y el usuario lo despliega para verlos todos.
 */
function ToolChangeLogCard({
  changes,
  toolNames,
}: {
  changes: AssetPropertyChange[];
  toolNames: Record<string, string>;
}) {
  const [open, setOpen] = useState(false);
  const empty = changes.length === 0;
  const latest = changes[0];
  return (
    <Card>
      <CardHeader>
        <button
          type="button"
          onClick={() => setOpen((o) => !o)}
          aria-expanded={open}
          disabled={empty}
          className="flex w-full items-center gap-2 text-left disabled:cursor-default"
        >
          {!empty && (
            <ChevronRight
              className={cn(
                "size-4 shrink-0 text-muted-foreground transition-transform",
                open && "rotate-90",
              )}
            />
          )}
          <CardTitle className="text-sm">
            Registro de cambios por herramientas
          </CardTitle>
          {!empty && (
            <span className="ml-auto text-xs text-muted-foreground">
              {changes.length} {changes.length === 1 ? "cambio" : "cambios"}
              {latest && (
                <>
                  {" "}
                  · último{" "}
                  <span className="font-mono">
                    {formatUtc(latest.changed_at)}
                  </span>
                </>
              )}
            </span>
          )}
        </button>
      </CardHeader>
      {(open || empty) && (
        <CardContent>
          <AssetChangeLog changes={changes} toolNames={toolNames} />
        </CardContent>
      )}
    </Card>
  );
}
