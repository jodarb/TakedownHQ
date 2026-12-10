import { useContext, useEffect, useState } from "react";
import { CornerDownRight, Globe, Loader2, Plus } from "lucide-react";
import { Link } from "react-router";

import { Button } from "@/components/ui/button";
import { defang } from "@/lib/utils";
import { ApiError } from "@/services/api";
import { assetsApi } from "@/services/assets";
import type { AssetDomainLink, DomainCandidate } from "@/types/assets";

import { useCan } from "../auth/authContext";
import { DirectEgressContext } from "../tools/directEgress";

/**
 * Dominios de una URL en «Detalles», como un árbol: arriba el dominio registrado y, debajo, nivel a
 * nivel, los subdominios hasta el host de la URL (los intermedios solo si ya son activos). Sin
 * etiquetas: si ya son activos, el nombre enlaza a su detalle; si no, un botón «+» los da de alta
 * con el mismo cliente. Una URL
 * tiene muchos menos datos que un dominio: registrar su dominio le da WHOIS, DNS, hosting y sus
 * vías de takedown.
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
  // La API los da del host al dominio registrado: el árbol va al revés, del padre hacia abajo.
  const tree = [...link.items].reverse();
  return (
    <ul className="grid gap-1.5" aria-label="Dominios de la URL, del dominio registrado al host">
      {tree.map((item, depth) => (
        <li
          key={item.value}
          className="flex min-w-0 items-start gap-1.5"
          // Cada nivel, un poco más a la derecha que su padre.
          style={{ paddingLeft: depth === 0 ? 0 : (depth - 1) * 20 + 4 }}
        >
          {depth === 0 ? (
            <Globe className="mt-0.5 size-3.5 shrink-0 text-muted-foreground" />
          ) : (
            <CornerDownRight className="mt-0.5 size-3.5 shrink-0 text-muted-foreground" />
          )}
          <DomainRow
            item={item}
            url={url}
            clientId={clientId}
            onRegistered={() => {
              setVersion((v) => v + 1);
              onRegistered();
            }}
          />
        </li>
      ))}
    </ul>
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
    <span className="flex flex-wrap items-center gap-x-1.5 gap-y-1">
      {/* Ya es activo: el nombre enlaza a su detalle. Si no, botón «+» para darlo de alta. */}
      {item.asset_id ? (
        <Link
          to={`/assets/${item.asset_id}`}
          className="font-mono text-xs break-all text-primary hover:underline"
          title="Ya es un activo: ver su detalle"
        >
          {defang(item.value)}
        </Link>
      ) : (
        <span className="font-mono text-xs break-all">{defang(item.value)}</span>
      )}
      {!item.asset_id && canWrite && (
        <Button
          size="icon"
          variant="outline"
          className="size-5 rounded-sm [&_svg]:size-3"
          onClick={() => void register()}
          disabled={busy}
          title="Añadir como activo de tipo dominio (con el mismo cliente que la URL)"
          aria-label={`Añadir ${defang(item.value)} como activo`}
        >
          {busy ? <Loader2 className="animate-spin" /> : <Plus />}
        </Button>
      )}
      {error && <span className="text-xs text-destructive">{error}</span>}
    </span>
  );
}
