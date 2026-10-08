import { useEffect, useState } from "react";
import {
  AlertTriangle,
  Check,
  Copy,
  ExternalLink,
  Globe,
  Loader2,
  Mail,
  Phone,
  Plus,
  Star,
  type LucideIcon,
} from "lucide-react";
import { Link, useNavigate } from "react-router";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { cn, defang } from "@/lib/utils";
import { assetsApi } from "@/services/assets";
import type {
  ChannelKind,
  RouteKind,
  TakedownChannel,
  TakedownRoute,
  TakedownRoutes,
} from "@/types/takedown";

import { ASSET_NATURE_META } from "./assetNatures";

const KIND_LABELS: Record<RouteKind, string> = {
  registrar: "Registrador",
  registry: "Registro del TLD",
  cdn: "CDN",
  hosting: "Hosting",
  dns: "Proveedor DNS",
  mail: "Proveedor de correo",
  platform: "Plataforma",
  domain: "Dominio",
  blocklist: "Bloqueo",
};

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
}

/** Vías de takedown sugeridas para el activo, ordenadas por prioridad y con su motivo. */
export function TakedownRoutesCard({
  assetId,
  clientId,
  refreshKey,
  toolNames,
}: TakedownRoutesCardProps) {
  const navigate = useNavigate();
  const [data, setData] = useState<TakedownRoutes | null>(null);
  const [error, setError] = useState<string | null>(null);

  /** Registra como activo el dominio sugerido (con el mismo cliente) y abre su detalle. */
  async function registerDomain(domain: string) {
    setError(null);
    try {
      const created = await assetsApi.create({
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
      navigate(`/assets/${created.id}`);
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
  }, [assetId, refreshKey]);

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
                {ctx.nature_inferred && " (deducida por antigüedad)"}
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

        {main.length > 0 && (
          <ol className="grid gap-3">
            {main.map((route, i) => (
              <RouteItem
                key={`${route.kind}-${route.provider}-${route.via_asset_id}`}
                route={route}
                position={i + 1}
                first={i === 0}
                onRegisterDomain={(d) => void registerDomain(d)}
              />
            ))}
          </ol>
        )}

        {parallel.length > 0 && (
          <div className="grid gap-2">
            <h4 className="text-xs font-medium text-muted-foreground">En paralelo</h4>
            {parallel.map((route) => (
              <RouteItem key={route.kind} route={route} />
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  );
}

function RouteItem({
  route,
  position,
  first = false,
  onRegisterDomain,
}: {
  route: TakedownRoute;
  position?: number;
  first?: boolean;
  onRegisterDomain?: (domain: string) => void;
}) {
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
        {first && <span className="text-xs text-primary">Recomendada</span>}
      </div>
      <p className="text-sm text-muted-foreground">{route.reason}</p>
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
      {route.suggest_domain ? (
        <div>
          <Button
            size="sm"
            variant="outline"
            onClick={() => onRegisterDomain?.(route.suggest_domain ?? "")}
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
        <p className="text-xs text-muted-foreground italic">Sin canal de contacto conocido.</p>
      )}
    </li>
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
        className="inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs hover:bg-accent"
      >
        <Icon className="size-3.5 text-primary" />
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
