import { useContext, useEffect, useState } from "react";
import { ArrowRight, Loader2, Plus } from "lucide-react";
import { Link } from "react-router";

import { Button } from "@/components/ui/button";
import { defang } from "@/lib/utils";
import { ApiError } from "@/services/api";
import { assetsApi } from "@/services/assets";
import type { AssetDomainLink, DomainCandidate } from "@/types/assets";

import { useCan } from "../auth/authContext";
import { DirectEgressContext } from "../tools/directEgress";

/**
 * Dominios de una URL (su host y el dominio registrado) en «Detalles»: si ya son activos, enlace a
 * su detalle; si no, botón para darlos de alta con el mismo cliente. Una URL tiene muchos menos
 * datos que un dominio: registrar su dominio le da WHOIS, DNS, hosting y sus vías de takedown.
 */
export function UrlDomainField({
  assetId,
  url,
  clientId,
  onRegistered,
}: {
  assetId: string;
  url: string;
  clientId: string | null;
  /** Tras dar de alta un dominio (p. ej. para recalcular las vías de takedown de la URL). */
  onRegistered: () => void;
}) {
  const [link, setLink] = useState<AssetDomainLink | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    let cancelled = false;
    assetsApi
      .domain(assetId)
      .then((res) => !cancelled && setLink(res))
      .catch((err: unknown) => !cancelled && setError(err instanceof Error ? err.message : String(err)));
    return () => {
      cancelled = true;
    };
  }, [assetId, version]);

  if (error) return <span className="text-destructive">{error}</span>;
  if (!link) return <Loader2 className="size-4 animate-spin text-muted-foreground" />;
  if (link.items.length === 0) {
    return <span className="text-muted-foreground">El host es una IP: no hay dominio</span>;
  }
  return (
    <span className="grid gap-1.5">
      {link.items.map((item) => (
        <DomainRow
          key={item.value}
          item={item}
          url={url}
          clientId={clientId}
          onRegistered={() => {
            setVersion((v) => v + 1);
            onRegistered();
          }}
        />
      ))}
    </span>
  );
}

function DomainRow({
  item,
  url,
  clientId,
  onRegistered,
}: {
  item: DomainCandidate;
  url: string;
  clientId: string | null;
  onRegistered: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const egress = useContext(DirectEgressContext);
  const canWrite = useCan("asset.write");

  async function register() {
    setBusy(true);
    setError(null);
    try {
      const created = await egress.createAsset({
        type: "domain",
        value: item.value,
        status: "detected",
        platform: null,
        client_id: clientId,
        notes: `Dominio de la URL ${defang(url)}`,
        detected_at: null,
        whois_created_at: null,
        registrar: null,
        nature: null,
      });
      if (created) onRegistered();
    } catch (err) {
      setError(
        err instanceof ApiError && err.status === 409
          ? "Ya está registrado"
          : err instanceof Error
            ? err.message
            : String(err),
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
      <span className="font-mono text-xs break-all">{defang(item.value)}</span>
      <span className="text-xs text-muted-foreground">
        {item.registrable ? "dominio registrado" : "subdominio"}
      </span>
      {item.asset_id ? (
        <Link
          to={`/assets/${item.asset_id}`}
          className="flex items-center gap-1 text-xs text-primary hover:underline"
        >
          Ver activo <ArrowRight className="size-3" />
        </Link>
      ) : (
        canWrite && (
          <Button
            size="sm"
            variant="outline"
            className="h-6 px-1.5 text-[11px]"
            onClick={() => void register()}
            disabled={busy}
            title="Registrar como activo de tipo dominio (con el mismo cliente que la URL)"
          >
            {busy ? <Loader2 className="animate-spin" /> : <Plus />}
            Activo
          </Button>
        )
      )}
      {error && <span className="text-xs text-destructive">{error}</span>}
    </span>
  );
}
