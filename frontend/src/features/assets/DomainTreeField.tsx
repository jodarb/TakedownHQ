import { useContext, useEffect, useState } from "react";
import { CornerDownRight, Globe, Loader2, Plus } from "lucide-react";
import { Link } from "react-router";

import { Button } from "@/components/ui/button";
import { defang } from "@/lib/utils";
import { ApiError } from "@/services/api";
import { assetsApi } from "@/services/assets";
import type { AssetDomainLink, AssetType, DomainCandidate } from "@/types/assets";

import { useCan } from "../auth/authContext";
import { DirectEgressContext } from "../tools/directEgress";

/**
 * Campo «Dominio» de «Detalles» (URLs y dominios), como un árbol: arriba el dominio registrado y,
 * debajo, nivel a nivel, los subdominios hasta el host de la URL o el propio dominio (los
 * intermedios solo si ya son activos). Sin etiquetas: si ya son activos, el nombre enlaza a su
 * detalle (el propio activo va sin enlace); si no, un botón «+» los da de alta con el mismo
 * cliente. Registrar el dominio de una URL le da WHOIS, DNS, hosting y sus vías de takedown.
 *
 * Renderiza su propio par `<dt>`/`<dd>`: en un dominio que ya es el dominio registrado no hay
 * árbol y el campo no se muestra.
 */
export function DomainTreeField({
  label,
  assetId,
  assetType,
  value,
  clientId,
  onRegistered,
}: {
  label: string;
  assetId: string;
  assetType: AssetType;
  value: string;
  clientId: string | null;
  /** Tras dar de alta un dominio (p. ej. para recalcular las vías de takedown). */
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

  // Un dominio que ya es el registrado no tiene árbol (sería él solo); tampoco mientras carga.
  if (assetType === "domain" && !error && (!link || link.items.length < 2)) return null;

  let content;
  if (error) content = <span className="text-destructive">{error}</span>;
  else if (!link) content = <Loader2 className="size-4 animate-spin text-muted-foreground" />;
  else if (link.items.length === 0) {
    content = <span className="text-muted-foreground">El host es una IP: no hay dominio</span>;
  } else {
    content = (
      <DomainTree
        link={link}
        assetId={assetId}
        source={assetType === "url" ? `la URL ${defang(value)}` : defang(value)}
        clientId={clientId}
        onRegistered={() => {
          setVersion((v) => v + 1);
          onRegistered();
        }}
      />
    );
  }
  return (
    <>
      <dt className="text-xs text-muted-foreground sm:pt-0.5">{label}</dt>
      <dd className="min-w-0 text-sm">{content}</dd>
    </>
  );
}

function DomainTree({
  link,
  assetId,
  source,
  clientId,
  onRegistered,
}: {
  link: AssetDomainLink;
  assetId: string;
  /** De dónde sale el dominio, para la nota del alta («la URL …» o el subdominio). */
  source: string;
  clientId: string | null;
  onRegistered: () => void;
}) {
  // La API los da del host al dominio registrado: el árbol va al revés, del padre hacia abajo.
  const tree = [...link.items].reverse();
  return (
    <ul className="grid gap-1.5" aria-label="Dominios, del dominio registrado al host">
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
            isSelf={item.asset_id === assetId}
            source={source}
            clientId={clientId}
            onRegistered={onRegistered}
          />
        </li>
      ))}
    </ul>
  );
}

function DomainRow({
  item,
  isSelf,
  source,
  clientId,
  onRegistered,
}: {
  item: DomainCandidate;
  /** El propio activo (en un dominio): sin enlace ni botón. */
  isSelf: boolean;
  source: string;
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
        notes: `Dominio de ${source}`,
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

  if (isSelf) {
    return <span className="font-mono text-xs font-medium break-all">{defang(item.value)}</span>;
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
          title="Añadir como activo de tipo dominio (con el mismo cliente)"
          aria-label={`Añadir ${defang(item.value)} como activo`}
        >
          {busy ? <Loader2 className="animate-spin" /> : <Plus />}
        </Button>
      )}
      {error && <span className="text-xs text-destructive">{error}</span>}
    </span>
  );
}
