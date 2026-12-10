import { useContext, useEffect, useState } from "react";
import {
  AlertTriangle,
  BookPlus,
  BookUser,
  Check,
  ChevronRight,
  Copy,
  ExternalLink,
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
import { mergeProvider, type ProviderCreate, type ProviderRead } from "@/types/providers";
import type { TakedownRequest } from "@/types/cases";
import type {
  ChannelKind,
  TakedownChannel,
  TakedownRoute,
  TakedownRoutes,
} from "@/types/takedown";

import { useAuth } from "../auth/authContext";
import { ProviderFormDialog } from "../providers/ProviderFormDialog";
import { DirectEgressContext } from "../tools/directEgress";
import { ToolIcon } from "../tools/ToolIcon";

import { REQUEST_STATUS_META, routeKey, ROUTE_KIND_LABELS as KIND_LABELS } from "../cases/caseMeta";

import { ASSET_NATURE_META } from "./assetNatures";

const CHANNEL_ICONS: Record<ChannelKind, LucideIcon> = {
  email: Mail,
  form: ExternalLink,
  web: Globe,
  phone: Phone,
};

interface TakedownRoutesCardProps {
  assetId: string;
  /** Cliente del activo: se hereda al registrar el dominio sugerido. */
  clientId: string | null;
  /** Cambia cuando el activo se actualiza (p. ej. al terminar una herramienta). */
  refreshKey: unknown;
  /** Nombre visible de cada herramienta por clave, para el aviso de datos que faltan. */
  toolNames: Record<string, string>;
  /** Solicitudes del caso del activo: cada vía muestra las suyas. */
  requests?: TakedownRequest[];
  /** «Crear solicitud» en cada vía (sin permiso, no se muestra). */
  onCreateRequest?: (route: TakedownRoute) => void;
}

/** Vías de takedown sugeridas para el activo, ordenadas por prioridad y con su motivo. */
export function TakedownRoutesCard({
  assetId,
  clientId,
  refreshKey,
  toolNames,
  requests = [],
  onCreateRequest,
}: TakedownRoutesCardProps) {
  const navigate = useNavigate();
  const [data, setData] = useState<TakedownRoutes | null>(null);
  const [error, setError] = useState<string | null>(null);
  // Proveedor descubierto que se está dando de alta en el catálogo; al guardarlo se recalculan
  // las vías para que la vía quede enlazada a él.
  // Alta (`provider` nulo) o edición de uno existente con lo descubierto ya añadido.
  const [providerForm, setProviderForm] = useState<{
    provider: ProviderRead | null;
    data: ProviderCreate;
  } | null>(null);
  const [reload, setReload] = useState(0);
  const { can } = useAuth();
  // Sin permiso, los botones de alta (activo o proveedor) no aparecen.
  const canWriteProvider = can("provider.write");
  const canWriteAsset = can("asset.write");

  /** Abre la ficha del proveedor existente con el tipo, las reglas y los canales descubiertos. */
  async function addToExisting(id: string, found: ProviderCreate) {
    setError(null);
    try {
      const existing = await providersApi.get(id);
      setProviderForm({ provider: existing, data: mergeProvider(existing, found) });
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  const egress = useContext(DirectEgressContext);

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
  }, [assetId, refreshKey, reload]);

  if (data && !data.applicable) return null;

  const main = data?.routes.filter((r) => !r.complementary) ?? [];
  const parallel = data?.routes.filter((r) => r.complementary) ?? [];
  const ctx = data?.context;
  const hasContext =
    !!ctx &&
    (ctx.nature !== null ||
      ctx.domain_age_days !== null ||
      ctx.resolves !== null ||
      ctx.behind_cdn.length > 0);

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-sm">Vías de takedown</CardTitle>
      </CardHeader>
      <CardContent className="grid gap-4">
        {error && <p className="text-sm text-destructive">{error}</p>}
        {!data && !error && <Loader2 className="size-4 animate-spin text-muted-foreground" />}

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

        {data && data.missing_tools.length > 0 && (
          <p className="flex items-start gap-2 rounded-md bg-warning/10 px-3 py-2 text-xs text-warning">
            <AlertTriangle className="mt-px size-3.5 shrink-0" />
            Faltan datos para completar las vías: ejecuta{" "}
            {data.missing_tools.map((k) => toolNames[k] ?? k).join(", ")}.
          </p>
        )}

        {data && main.length === 0 && (
          <p className="text-sm text-muted-foreground">
            Aún no hay ninguna vía con canal de reporte identificado.
          </p>
        )}

        {main.length > 0 && (
          <ol className="grid gap-3">
            {main.map((route, i) => (
              <RouteItem
                key={`${route.kind}-${route.provider}-${route.via_asset_id}`}
                route={route}
                toolNames={toolNames}
                position={i + 1}
                first={i === 0}
                requests={requests}
                onCreateRequest={onCreateRequest}
                onRegisterDomain={canWriteAsset ? (d) => void registerDomain(d) : undefined}
                onAddProvider={
                  canWriteProvider
                    ? (proposal) => setProviderForm({ provider: null, data: proposal })
                    : undefined
                }
                onAddToExisting={
                  canWriteProvider
                    ? (id, proposal) => void addToExisting(id, proposal)
                    : undefined
                }
              />
            ))}
          </ol>
        )}

        {parallel.length > 0 && (
          <div className="grid gap-2">
            <h4 className="text-xs font-medium text-muted-foreground">En paralelo</h4>
            {parallel.map((route) => (
              <RouteItem
                key={route.kind}
                route={route}
                toolNames={toolNames}
                requests={requests}
                onCreateRequest={onCreateRequest}
              />
            ))}
          </div>
        )}

        {data && data.without_channel.length > 0 && (
          <WithoutChannel
            routes={data.without_channel}
            toolNames={toolNames}
            onAddProvider={(d) => setProviderForm({ provider: null, data: d })}
            onAddToExisting={(id, d) => void addToExisting(id, d)}
            canAdd={canWriteProvider}
          />
        )}
      </CardContent>

      <ProviderFormDialog
        open={providerForm !== null}
        onOpenChange={(open) => !open && setProviderForm(null)}
        provider={providerForm?.provider ?? null}
        initial={providerForm?.data}
        onSaved={() => setReload((r) => r + 1)}
      />
    </Card>
  );
}

function RouteItem({
  route,
  position,
  first = false,
  onRegisterDomain,
  onAddProvider,
  onAddToExisting,
  toolNames,
  requests = [],
  onCreateRequest,
}: {
  route: TakedownRoute;
  toolNames: Record<string, string>;
  requests?: TakedownRequest[];
  onCreateRequest?: (route: TakedownRoute) => void;
  position?: number;
  first?: boolean;
  onRegisterDomain?: (domain: string) => void;
  onAddProvider?: (data: ProviderCreate) => void;
  onAddToExisting?: (providerId: string, data: ProviderCreate) => void;
}) {
  const existingId = route.suggest_existing_provider_id;
  const suggestion = route.provider_id ? null : route.suggest_provider;
  // Solicitudes ya creadas a esta vía (por proveedor del catálogo o, si no, por tipo y nombre).
  const key = routeKey(route.provider_id, route.kind, route.provider);
  const sent = requests.filter((r) => routeKey(r.provider_id, r.route_kind, r.provider_name) === key);
  return (
    <li
      className={cn(
        "grid list-none gap-2 rounded-lg border p-3",
        first && "border-primary/40 bg-primary/5",
      )}
    >
      <div className="flex flex-wrap items-center gap-2">
        {position !== undefined && (
          <span
            className={cn(
              "flex size-6 shrink-0 items-center justify-center rounded-full text-xs font-semibold",
              first ? "bg-primary text-primary-foreground" : "bg-muted text-muted-foreground",
            )}
          >
            {position}
          </span>
        )}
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
        {/* Si ya hay un proveedor equivalente en el catálogo, se propone añadirle lo descubierto
            (la opción principal) y, como alternativa, crear uno nuevo. */}
        {suggestion && existingId && onAddToExisting && (
          <Button
            size="sm"
            variant="outline"
            className="ml-auto h-7 border-warning/40 text-xs text-warning hover:bg-warning/10 hover:text-warning"
            onClick={() => onAddToExisting(existingId, suggestion)}
            title="Proveedor que parece ser uno del catálogo: añadirle esta regla para reconocerlo en adelante"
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
                : "ml-auto border-warning/40 text-warning hover:bg-warning/10 hover:text-warning",
            )}
            onClick={() => onAddProvider(suggestion)}
            title="Proveedor descubierto que no está en el catálogo: darlo de alta para reconocerlo en adelante"
          >
            <BookPlus /> {existingId ? "Crear nuevo" : "Añadir al catálogo"}
          </Button>
        )}
      </div>
      <p className="text-sm text-muted-foreground">{route.reason}</p>
      {(sent.length > 0 || (onCreateRequest && !route.suggest_domain)) && (
        <div className="flex flex-wrap items-center gap-2">
          {sent.map((r) => (
            <Badge
              key={r.id}
              variant="outline"
              className={cn("border-transparent", REQUEST_STATUS_META[r.status].className)}
              title={`Solicitud por ${r.channel_value}${r.sent_at ? ` · enviada el ${r.sent_at.slice(0, 10)}` : ""}`}
            >
              Solicitud: {REQUEST_STATUS_META[r.status].label.toLowerCase()}
            </Badge>
          ))}
          {onCreateRequest && !route.suggest_domain && (
            <Button
              size="sm"
              variant="outline"
              className="h-7 text-xs"
              onClick={() => onCreateRequest(route)}
            >
              <Send /> {sent.length > 0 ? "Otra solicitud" : "Crear solicitud"}
            </Button>
          )}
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
      {route.suggest_domain && onRegisterDomain ? (
        <div>
          <Button
            size="sm"
            variant="outline"
            onClick={() => onRegisterDomain(route.suggest_domain ?? "")}
          >
            <Plus /> Registrar <span className="font-mono">{defang(route.suggest_domain)}</span>{" "}
            como activo
          </Button>
        </div>
      ) : route.channels.length > 0 ? (
        <div className="flex flex-wrap gap-2">
          {route.channels.map((c) => (
            <ChannelChip key={`${c.kind}-${c.value}`} channel={c} />
          ))}
        </div>
      ) : (
        <p className="flex items-center gap-1.5 text-xs text-warning">
          <AlertTriangle className="size-3.5 shrink-0" />
          {route.provider_id
            ? "Sin canal de reporte: añádeselo en su ficha del catálogo."
            : "Sin canal de reporte identificado: añádelo al catálogo con su canal."}
        </p>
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

/**
 * Proveedores identificados (registrador, DNS, registro del TLD…) para los que aún no hay canal de
 * reporte: no se proponen como vía, pero se pueden dar de alta en el catálogo con su canal.
 * Plegado por defecto.
 */
function WithoutChannel({
  routes,
  toolNames,
  onAddProvider,
  onAddToExisting,
  canAdd,
}: {
  routes: TakedownRoute[];
  toolNames: Record<string, string>;
  onAddProvider: (data: ProviderCreate) => void;
  onAddToExisting: (providerId: string, data: ProviderCreate) => void;
  /** Permiso para dar de alta o editar proveedores del catálogo. */
  canAdd: boolean;
}) {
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
        Identificados sin canal de reporte ({routes.length})
      </button>
      {open && (
        <ul className="grid gap-1.5">
          {routes.map((r) => {
            const suggestion = r.provider_id ? null : r.suggest_provider;
            const existingId = r.suggest_existing_provider_id;
            return (
              <li
                key={`${r.kind}-${r.provider}`}
                className="flex flex-wrap items-center gap-2 rounded-md bg-muted/40 px-2.5 py-1.5 text-xs"
              >
                <Badge variant="secondary">{KIND_LABELS[r.kind]}</Badge>
                {r.provider_id ? (
                  <Link
                    to={`/providers?id=${r.provider_id}`}
                    className="font-medium hover:underline"
                    title="Está en el catálogo pero sin canal: añádeselo en su ficha"
                  >
                    {r.provider}
                  </Link>
                ) : (
                  <span className="font-medium">{r.provider}</span>
                )}
                {r.found_by.map((source) => (
                  <FoundBy key={source} source={source} toolNames={toolNames} />
                ))}
                <span className="text-muted-foreground">
                  {r.provider_id ? "en el catálogo, sin canal" : "no está en el catálogo"}
                </span>
                {canAdd && suggestion && existingId && (
                  <Button
                    size="sm"
                    variant="outline"
                    className="ml-auto h-6 text-xs"
                    onClick={() => onAddToExisting(existingId, suggestion)}
                  >
                    <BookPlus /> Añadir a {r.suggest_existing_provider}
                  </Button>
                )}
                {canAdd && suggestion && (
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
          })}
        </ul>
      )}
    </div>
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
