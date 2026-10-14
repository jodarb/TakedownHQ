import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { ArrowLeft, Building2, Fingerprint, Loader2 } from "lucide-react";
import { Link, useLocation, useParams } from "react-router";

import { SearchableSelect } from "@/components/common/SearchableSelect";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { cn, defang, formatUtc } from "@/lib/utils";
import { ApiError } from "@/services/api";
import { assetsApi } from "@/services/assets";
import { iocsApi } from "@/services/iocs";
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
import type { ClientRead } from "@/types/clients";
import type { AssetPropertyChange, ToolRead, ToolRun } from "@/types/tools";
import type { Ioc } from "@/types/iocs";
import type { WebCapture, WebHostSummary } from "@/types/webCaptures";

import { AssetIocsCard } from "../iocs/AssetIocsCard";
import { IocMarksProvider, IocToggle } from "../iocs/IocMarks";
import { IocSuggestionsCard } from "../iocs/IocSuggestionsCard";
import { AssetChangeLog } from "../tools/AssetChangeLog";
import { AssetToolTile } from "../tools/AssetToolTile";
import { isActiveRun } from "../tools/toolMeta";
import { ToolMarker } from "../tools/ToolMarker";
import type { VpsStatus } from "../tools/vpsStatus";

import { AssetHistory } from "./AssetHistory";
import { AssetStatusBadge } from "./AssetStatusBadge";
import { AssetStatusDiagram } from "./AssetStatusDiagram";
import { ASSET_STATUSES, ASSET_STATUS_META } from "./assetStatuses";
import { ASSET_NATURES, ASSET_NATURE_META } from "./assetNatures";
import { InlineDateTime } from "./InlineDateTime";
import { LivenessField } from "./liveness";
import { InlineNotes } from "./InlineNotes";
import { ASSET_TYPE_META } from "./assetTypes";
import { CopyButton } from "./CopyButton";
import { EvidenceCard } from "./EvidenceCard";
import { HostingField } from "./HostingField";
import { DnsRecordsField } from "./DnsRecordsField";
import { SubdomainsField } from "./SubdomainsField";
import { TakedownRoutesCard } from "./TakedownRoutesCard";
import { WebsCard } from "./WebsCard";
import { backSearch } from "./useAssetFilters";

/** Valor de los desplegables para «sin cliente» / «sin determinar». */
const NONE = "none";
/** Máximo de la nota de un cambio de estado (STATUS_NOTE_MAX en backend/app/schemas/asset.py). */
const STATUS_NOTE_MAX = 500;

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
  const [propertyChanges, setPropertyChanges] = useState<AssetPropertyChange[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [version, setVersion] = useState(0);
  const [patchError, setPatchError] = useState<string | null>(null);
  const [webHosts, setWebHosts] = useState<WebHostSummary[] | null>(null);
  const [discoveredRoutes, setDiscoveredRoutes] = useState<WebCapture[] | null>(null);
  const [webHostsError, setWebHostsError] = useState<string | null>(null);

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
        if (err instanceof ApiError && (err.status === 404 || err.status === 422)) {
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
    Promise.all([assetsApi.webHosts(assetId), assetsApi.discoveredRoutes(assetId)])
      .then(([hosts, routes]) => {
        if (cancelled) return;
        setWebHosts(hosts);
        setDiscoveredRoutes(routes);
      })
      .catch((err: unknown) => {
        if (!cancelled) setWebHostsError(err instanceof Error ? err.message : String(err));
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

  // IOCs marcados en el activo: los botones «IOC» del detalle y la caja de IOCs.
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
  const [providerByAsn, setProviderByAsn] = useState<Map<number, string>>(new Map());
  useEffect(() => {
    providersApi
      .list()
      .then((providers) => {
        const map = new Map<number, string>();
        for (const p of providers) {
          if (!p.active) continue;
          for (const asn of p.match_rules.asns) if (!map.has(asn)) map.set(asn, p.name);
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
    tools.some((t) => t.supports_vps && t.config.use_vps && t.asset_types.includes(asset.type));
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
  const vpsFor = (tool: ToolRead | undefined): VpsStatus | undefined =>
    !tool?.supports_vps ? undefined : tool.config.use_vps ? vpsStatus : "direct";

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
  const dirbusterEnabled = tools.some((t) => t.key === "dirbuster" && t.config.enabled);
  const toolNames = Object.fromEntries(tools.map((t) => [t.key, t.name]));
  const shown = meta.defang ? defang(asset.value) : asset.value;

  return (
    <IocMarksProvider
      assetId={asset.id}
      iocs={iocs ?? []}
      onChange={() => setIocsVersion((v) => v + 1)}
    >
      <section className="min-h-0 min-w-0 flex-1 overflow-y-auto">
        <div className="mx-auto grid max-w-6xl gap-4 p-4 sm:p-6">
          {backLink}

          {/* 1. Identificación del activo + cambio de estado */}
          {/* Sin items-start: la tarjeta de estado se estira al alto de la cabecera. */}
          <div className="grid gap-4 lg:grid-cols-[1fr_340px]">
            <header className="grid min-w-0 content-center gap-4 py-2">
              <div className="flex items-center gap-2 text-sm text-muted-foreground">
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
                <AssetStatusBadge status={asset.status} className="px-3 py-1 text-sm" />
                <SearchableSelect
                  value={asset.client?.id ?? NONE}
                  options={[
                    { value: NONE, label: "Sin cliente", muted: true },
                    ...clients.map((c) => ({ value: c.id, label: c.name })),
                  ]}
                  onSelect={(v) => patchFromSelect({ client_id: v === NONE ? null : v })}
                  searchPlaceholder="Buscar cliente…"
                  emptyText="Ningún cliente coincide."
                  ariaLabel="Cambiar cliente"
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
                    patchFromSelect({ nature: v === NONE ? null : (v as AssetNature) })
                  }
                  searchPlaceholder="Buscar naturaleza…"
                  ariaLabel="Cambiar naturaleza"
                >
                  <span className="flex items-center gap-1.5">
                    <Fingerprint className="size-4 shrink-0 text-muted-foreground" />
                    {asset.nature ? (
                      ASSET_NATURE_META[asset.nature].label
                    ) : (
                      <span className="text-muted-foreground">Naturaleza sin determinar</span>
                    )}
                  </span>
                </SearchableSelect>
              </div>
              {patchError && <p className="text-sm text-destructive">{patchError}</p>}
              {/* Notas: siempre visibles, aunque estén vacías; se editan al pulsarlas. */}
              <div className="max-w-3xl">
                <InlineNotes notes={asset.notes} onSave={(notes) => patchAsset({ notes })} />
              </div>
            </header>

            {/* Caja de acción: fondo con el tono primario para distinguirla de las informativas. */}
            <Card className="justify-center gap-3 border-primary/15 bg-primary/5 py-4">
              <CardHeader>
                <CardTitle className="text-sm">Cambiar estado</CardTitle>
              </CardHeader>
              <CardContent className="grid gap-3">
                {asset.status_suggestion && (
                  <StatusSuggestion asset={asset} onChanged={onUpdated} />
                )}
                <StatusChangeForm key={asset.status} asset={asset} onChanged={onUpdated} />
              </CardContent>
            </Card>
          </div>

          {/* 2. Detalles + ciclo de vida, con el historial de estados a la derecha */}
          <div className="grid gap-4 lg:grid-cols-[1fr_340px]">
            <div className="grid min-w-0 content-start gap-4">
              <Card>
                <CardHeader>
                  <CardTitle className="text-sm">Detalles</CardTitle>
                </CardHeader>
                {/* Dos columnas solo si la caja es ancha (container query), si no apiladas. */}
                <CardContent className="@container">
                  <div className="grid gap-x-10 gap-y-5 @3xl:grid-cols-2">
                    <dl className="grid content-start gap-x-6 gap-y-3 sm:grid-cols-[150px_1fr]">
                      <Field label="Tipo">{meta.label}</Field>
                      <Field label="Valor">
                        <span className="font-mono text-sm break-all">{shown}</span>
                      </Field>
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
                      {asset.type === "domain" && (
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
                          <Field label="URL raíz">
                            <RootUrl
                              domain={asset.value}
                              hosts={webHosts ?? (webHostsError ? [] : null)}
                            />
                          </Field>
                        </>
                      )}
                      {asset.type === "domain" ? (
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
                            {(asset.registrar_abuse_email ?? asset.registrar_abuse_phone) && (
                              <span className="font-mono text-xs text-muted-foreground">
                                abuse:{" "}
                                {[asset.registrar_abuse_email, asset.registrar_abuse_phone]
                                  .filter(Boolean)
                                  .join(" · ")}
                              </span>
                            )}
                          </span>
                        </Field>
                      ) : (
                        <Field label="Plataforma">{asset.platform ?? <Empty />}</Field>
                      )}
                      {asset.type === "domain" && (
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
                      {(asset.type === "domain" || asset.type === "ip") && (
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
                      {asset.type === "domain" && (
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
                      {asset.type === "domain" && (
                        <Field label="Subdominios">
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
                      {asset.type === "domain" && (
                        <>
                          <Field label="Webs">
                            <WebCount hosts={webHosts} count={countWebs(webHosts, false)} />
                          </Field>
                          <Field label="Webs con código válido">
                            <WebCount hosts={webHosts} count={countWebs(webHosts, true)} />
                          </Field>
                          <Field label="Webs con indicios de phishing">
                            <PhishingCount hosts={webHosts} />
                          </Field>
                        </>
                      )}
                    </dl>
                    <dl className="grid content-start gap-x-6 gap-y-3 border-t pt-5 sm:grid-cols-[150px_1fr] @3xl:border-t-0 @3xl:border-l @3xl:pt-0 @3xl:pl-10">
                      <DateField label="Registro (UTC)" iso={asset.created_at} />
                      <Field label="Detección (UTC)">
                        <InlineDateTime
                          iso={asset.detected_at}
                          onSave={(detected_at) => patchAsset({ detected_at })}
                          ariaLabel="Editar fecha de detección"
                        />
                      </Field>
                      {asset.type === "domain" && (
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
                      <DateField label="Última modificación (UTC)" iso={asset.updated_at} />
                    </dl>
                  </div>
                </CardContent>
              </Card>

              {/* 3. Diagrama del ciclo de vida */}
              <Card>
                <CardHeader>
                  <CardTitle className="text-sm">Ciclo de vida</CardTitle>
                </CardHeader>
                <CardContent>
                  <AssetStatusDiagram
                    status={asset.status}
                    changes={changes.filter((c) => c.field === "status")}
                  />
                </CardContent>
              </Card>

              {/* Evidencias subidas por el analista (ficheros con título y nota) */}
              <EvidenceCard assetId={asset.id} />

              {/* IOCs marcados en el activo */}
              <AssetIocsCard
                assetId={asset.id}
                iocs={iocs}
                onChange={() => setIocsVersion((v) => v + 1)}
              />

              {/* IOCs propuestos por las herramientas (se aceptan a mano) */}
              <IocSuggestionsCard
                assetId={asset.id}
                reloadKey={`${version}-${iocsVersion}`}
                toolNames={toolNames}
                onAccepted={() => setIocsVersion((v) => v + 1)}
              />
            </div>

            {/* En escritorio ocupa el alto de la columna izquierda y hace scroll por dentro. */}
            <div className="relative min-h-0">
              <Card className="max-h-[28rem] lg:absolute lg:inset-0 lg:max-h-none">
                <CardHeader>
                  <CardTitle className="text-sm">Historial de estados</CardTitle>
                </CardHeader>
                <CardContent className="min-h-0 flex-1 overflow-x-hidden overflow-y-auto">
                  <AssetHistory changes={changes} />
                </CardContent>
              </Card>
            </div>
          </div>

          {/* Vías de takedown sugeridas a partir de los datos de las herramientas */}
          <TakedownRoutesCard
            assetId={asset.id}
            clientId={asset.client?.id ?? null}
            refreshKey={asset.updated_at}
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
                    tool={tool}
                    activeRun={runs.some((r) => r.tool_key === tool.key && isActiveRun(r.status))}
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
          <Card>
            <CardHeader>
              <CardTitle className="text-sm">Registro de cambios por herramientas</CardTitle>
            </CardHeader>
            <CardContent>
              <AssetChangeLog changes={propertyChanges} toolNames={toolNames} />
            </CardContent>
          </Card>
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
}: {
  asset: AssetRead;
  onChanged: (updated: AssetRead) => void;
}) {
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const to = asset.status_suggestion;
  if (!to) return null;
  const reactivated = to === "reactivated";

  async function apply() {
    if (!to) return;
    setSubmitting(true);
    setError(null);
    try {
      const note = `Sugerido por «¿Sigue en línea?»: ${asset.liveness_reason ?? ""}`;
      onChanged(
        await assetsApi.changeStatus(asset.id, {
          status: to,
          note: note.slice(0, STATUS_NOTE_MAX),
        }),
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setSubmitting(false);
    }
  }

  return (
    <div
      className={cn(
        "grid gap-2 rounded-md border px-3 py-2 text-sm",
        reactivated ? "border-destructive/40 bg-destructive/10" : "border-success/40 bg-success/10",
      )}
    >
      <p>
        {reactivated ? "Ha vuelto a estar en línea" : "Ya no está en línea"}
        {asset.liveness_reason && (
          <span className="text-muted-foreground"> · {asset.liveness_reason}</span>
        )}
        {asset.liveness_checked_at && (
          <span className="font-mono text-xs text-muted-foreground">
            {" "}
            ({formatUtc(asset.liveness_checked_at)})
          </span>
        )}
      </p>
      {error && <p className="text-xs text-destructive">{error}</p>}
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
    </div>
  );
}

function StatusChangeForm({
  asset,
  onChanged,
}: {
  asset: AssetRead;
  onChanged: (updated: AssetRead) => void;
}) {
  const [status, setStatus] = useState<AssetStatus | null>(null);
  const [note, setNote] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!status) return;
    setSubmitting(true);
    setError(null);
    try {
      onChanged(
        await assetsApi.changeStatus(asset.id, {
          status,
          note: note.trim() || null,
        }),
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setSubmitting(false);
    }
  }

  return (
    <form onSubmit={onSubmit} className="grid gap-2.5">
      <div className="flex gap-2">
        <Select value={status ?? ""} onValueChange={(v) => setStatus(v as AssetStatus)}>
          <SelectTrigger
            className="min-w-0 flex-1 bg-paper text-paper-foreground hover:bg-paper/90 data-[placeholder]:text-paper-foreground/55 dark:bg-paper dark:hover:bg-paper/90 [&_svg:not([class*='text-'])]:text-paper-foreground/55"
            aria-label="Nuevo estado"
          >
            {/* Solo el nombre: la descripción, que alarga el selector, queda en la lista. */}
            <SelectValue placeholder="Nuevo estado…">
              {status ? ASSET_STATUS_META[status].label : undefined}
            </SelectValue>
          </SelectTrigger>
          <SelectContent>
            {ASSET_STATUSES.filter((s) => s !== asset.status).map((s) => (
              <SelectItem key={s} value={s}>
                {ASSET_STATUS_META[s].label}
                <span className="text-xs text-muted-foreground">
                  · {ASSET_STATUS_META[s].description}
                </span>
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Button type="submit" disabled={!status || submitting}>
          {submitting && <Loader2 className="animate-spin" />}
          Cambiar
        </Button>
      </div>
      <Input
        value={note}
        onChange={(e) => setNote(e.target.value)}
        maxLength={STATUS_NOTE_MAX}
        placeholder={`Nota (opcional, máx ${STATUS_NOTE_MAX}), p. ej. ticket #1234`}
        aria-label="Nota del cambio de estado (opcional)"
        className="border-note-border bg-note text-note-foreground shadow-sm placeholder:text-note-foreground/55 dark:bg-note"
      />
      <p
        className={`-mt-1 text-right font-mono text-xs ${
          note.length >= STATUS_NOTE_MAX ? "text-warning" : "text-muted-foreground"
        }`}
      >
        {note.length} / {STATUS_NOTE_MAX}
      </p>
      {error && <p className="text-sm text-destructive">{error}</p>}
    </form>
  );
}

/**
 * Hosts con web en su última captura; con `validOnly`, solo los que acaban (tras seguir las
 * redirecciones) en un código 2xx.
 */
function countWebs(hosts: WebHostSummary[] | null, validOnly: boolean): number | null {
  if (!hosts) return null;
  return hosts.filter(
    ({ latest }) =>
      latest.reachable &&
      (!validOnly ||
        (latest.status_code !== null && latest.status_code >= 200 && latest.status_code < 300)),
  ).length;
}

function WebCount({ hosts, count }: { hosts: WebHostSummary[] | null; count: number | null }) {
  if (hosts === null) return <Loader2 className="size-4 animate-spin text-muted-foreground" />;
  if (hosts.length === 0) return <span className="text-muted-foreground">Sin analizar</span>;
  return <span className="font-medium">{(count ?? 0).toLocaleString("es-ES")}</span>;
}

/**
 * Webs cuya última captura pide datos críticos (contraseña, tarjeta, OTP…) o tiene indicadores
 * de kit, según el análisis de phishing de «Webs y capturas». En rojo si hay alguna.
 */
function PhishingCount({ hosts }: { hosts: WebHostSummary[] | null }) {
  if (hosts === null) return <Loader2 className="size-4 animate-spin text-muted-foreground" />;
  const analyzed = hosts.filter((h) => h.latest.reachable && h.latest.analysis);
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
  const flagged = analyzed.filter(
    (h) =>
      (h.latest.analysis?.critical.length ?? 0) > 0 ||
      (h.latest.analysis?.indicators.length ?? 0) > 0,
  );
  const reasons = flagged.map((h) => {
    const a = h.latest.analysis;
    const parts = [
      a?.critical.length ? `pide ${a.critical.join(", ")}` : null,
      a?.indicators.length ? `${a.indicators.length} indicador(es) de kit` : null,
    ].filter(Boolean);
    return `${defang(h.host)}: ${parts.join(" · ")}`;
  });
  return (
    <span
      className={cn("font-medium", flagged.length > 0 && "text-destructive")}
      title={
        reasons.length > 0
          ? reasons.join("\n")
          : "Ninguna web pide datos críticos ni tiene indicadores de kit"
      }
    >
      {flagged.length.toLocaleString("es-ES")}
    </span>
  );
}

/**
 * Web en la raíz del dominio según la última captura de «Webs y capturas» para ese host: la URL
 * final (tras redirecciones) y su código HTTP, con su botón IOC.
 */
function RootUrl({ domain, hosts }: { domain: string; hosts: WebHostSummary[] | null }) {
  if (hosts === null) return <Loader2 className="size-4 animate-spin text-muted-foreground" />;
  const root = hosts.find((h) => h.host === domain)?.latest;
  if (!root) return <span className="text-muted-foreground">Sin analizar</span>;
  if (!root.reachable || !root.final_url) {
    return <span className="text-muted-foreground">Sin web en la raíz del dominio</span>;
  }
  return (
    <span className="grid gap-0.5">
      <span className="flex items-start gap-1.5 font-mono text-xs break-all">
        {defang(root.final_url)}
        <IocToggle type="url" value={root.final_url} context="URL raíz del dominio" />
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
          {Object.keys(records).length === 0 ? "No resuelve" : "Sin registros " + rtype}
        </span>
      ) : (
        <span className="grid gap-0.5">
          {ips.map((ip) => (
            <span key={ip} className="flex items-center gap-1.5 font-mono text-xs">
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
          <span className="font-mono text-xs whitespace-nowrap">{formatUtc(iso)}</span>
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
