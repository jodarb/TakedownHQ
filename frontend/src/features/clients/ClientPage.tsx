// Ficha del cliente (/clients/:clientId): dominios oficiales de su marca y los dominios parecidos
// (typosquatting) que se vigilan a partir de ellos. La comprobación se lanza a mano.
import { useCallback, useContext, useEffect, useState } from "react";
import { ArrowLeft, ArrowRight, Loader2, Pencil, Plus, Radar, Search } from "lucide-react";
import { Link, useNavigate, useParams } from "react-router";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { cn, defang, formatUtc, formatUtcDate } from "@/lib/utils";
import { ApiError } from "@/services/api";
import { clientsApi } from "@/services/clients";
import type { ClientRead, VariantPage, WatchedVariant } from "@/types/clients";

import { useCan } from "../auth/authContext";
import { DirectEgressContext } from "../tools/directEgress";

/** Técnica que genera cada variante (backend: tools/typosquat.FUZZERS). */
const FUZZER_LABELS: Record<string, string> = {
  omission: "Letra omitida",
  repetition: "Letra repetida",
  transposition: "Letras intercambiadas",
  replacement: "Tecla vecina",
  insertion: "Tecla vecina añadida",
  vowel_swap: "Vocal cambiada",
  homoglyph: "Homoglifo",
  idn: "Homoglifo IDN",
  hyphenation: "Guion añadido",
  subdomain: "Punto añadido",
  bitsquatting: "Bitsquatting",
  addition: "Letra añadida al final",
  dictionary: "Palabra añadida",
  tld_swap: "Otro TLD",
};

const POLL_MS = 4000;

export function ClientPage({ onChange }: { onChange: () => void }) {
  const { clientId = "" } = useParams();
  const [client, setClient] = useState<ClientRead | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setClient(null);
    setError(null);
    clientsApi
      .get(clientId)
      .then((c) => !cancelled && setClient(c))
      .catch((err) => !cancelled && setError(err instanceof Error ? err.message : String(err)));
    return () => {
      cancelled = true;
    };
  }, [clientId]);

  return (
    <section className="relative min-h-0 min-w-0 flex-1 overflow-y-auto">
      <div className="mx-auto grid max-w-6xl gap-4 p-4 sm:p-6">
        <Link
          to={`/?client=${clientId}`}
          className="inline-flex w-fit items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
        >
          <ArrowLeft className="size-4" /> Activos del cliente
        </Link>
        {error && <p className="text-sm text-destructive">{error}</p>}
        {!client && !error && <Loader2 className="size-5 animate-spin text-muted-foreground" />}
        {client && (
          <>
            <div>
              <h2 className="text-lg font-semibold tracking-tight">{client.name}</h2>
              <p className="text-sm text-muted-foreground">
                {client.asset_count.toLocaleString("es-ES")}{" "}
                {client.asset_count === 1 ? "activo" : "activos"}
              </p>
            </div>
            <OfficialDomainsCard
              client={client}
              onSaved={(c) => {
                setClient(c);
                onChange();
              }}
            />
            <VariantsCard client={client} onAssetCreated={onChange} />
          </>
        )}
      </div>
    </section>
  );
}

function OfficialDomainsCard({
  client,
  onSaved,
}: {
  client: ClientRead;
  onSaved: (client: ClientRead) => void;
}) {
  const canManage = useCan("client.manage");
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function edit() {
    setDraft(client.official_domains.join("\n"));
    setError(null);
    setEditing(true);
  }

  async function save() {
    setSaving(true);
    setError(null);
    try {
      const domains = draft
        .split(/[\s,;]+/)
        .map((d) => d.trim())
        .filter(Boolean);
      onSaved(await clientsApi.setOfficialDomains(client.id, domains));
      setEditing(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSaving(false);
    }
  }

  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between gap-2">
        <CardTitle className="text-sm">Dominios oficiales</CardTitle>
        {canManage && !editing && (
          <Button size="sm" variant="outline" onClick={edit}>
            <Pencil /> Editar
          </Button>
        )}
      </CardHeader>
      <CardContent className="grid gap-3">
        <p className="text-xs text-muted-foreground">
          Los dominios de la marca del cliente. De cada uno se generan los dominios parecidos que se
          vigilan abajo.
        </p>
        {editing ? (
          <div className="grid gap-2">
            <Textarea
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              rows={4}
              placeholder={"marca.es\nmarca.com"}
              className="font-mono text-sm"
              aria-label="Dominios oficiales, uno por línea"
            />
            <p className="text-xs text-muted-foreground">
              Uno por línea. Se guarda el dominio registrado (sin <code>www.</code> ni otros
              subdominios).
            </p>
            {error && <p className="text-sm text-destructive">{error}</p>}
            <div className="flex gap-2">
              <Button size="sm" onClick={() => void save()} disabled={saving}>
                {saving && <Loader2 className="animate-spin" />} Guardar
              </Button>
              <Button size="sm" variant="ghost" onClick={() => setEditing(false)} disabled={saving}>
                Cancelar
              </Button>
            </div>
          </div>
        ) : client.official_domains.length ? (
          <ul className="flex flex-wrap gap-1.5">
            {client.official_domains.map((d) => (
              <li key={d}>
                <Badge variant="secondary" className="font-mono">
                  {d}
                </Badge>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-muted-foreground">Sin dominios oficiales.</p>
        )}
      </CardContent>
    </Card>
  );
}

type Filter = "registered" | "all";

function VariantsCard({
  client,
  onAssetCreated,
}: {
  client: ClientRead;
  onAssetCreated: () => void;
}) {
  const canRun = useCan("tool.run");
  const [filter, setFilter] = useState<Filter>("registered");
  const [query, setQuery] = useState("");
  const [page, setPage] = useState<VariantPage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);

  const load = useCallback(async () => {
    try {
      setPage(
        await clientsApi.variants(client.id, {
          registered: filter === "registered" ? true : undefined,
          q: query.trim() || undefined,
        }),
      );
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }, [client.id, filter, query]);

  useEffect(() => {
    const id = setTimeout(() => void load(), query ? 250 : 0);
    return () => clearTimeout(id);
  }, [load, query]);

  const scan = page?.scan ?? null;
  const active = scan?.status === "pending" || scan?.status === "running";
  useEffect(() => {
    if (!active) return;
    const id = setInterval(() => void load(), POLL_MS);
    return () => clearInterval(id);
  }, [active, load]);

  async function start() {
    setStarting(true);
    setError(null);
    try {
      await clientsApi.scanVariants(client.id);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setStarting(false);
    }
  }

  const noDomains = client.official_domains.length === 0;

  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between gap-2">
        <CardTitle className="text-sm">Dominios parecidos</CardTitle>
        {canRun && (
          <Button
            size="sm"
            onClick={() => void start()}
            disabled={starting || active || noDomains}
            title={noDomains ? "Añade antes los dominios oficiales" : undefined}
          >
            {starting || active ? <Loader2 className="animate-spin" /> : <Radar />}
            {active ? "Comprobando…" : "Comprobar ahora"}
          </Button>
        )}
      </CardHeader>
      <CardContent className="grid gap-3">
        <p className="text-xs text-muted-foreground">
          Variantes de los dominios oficiales (letras cambiadas, homoglifos, guiones, palabras
          añadidas, otros TLD…). Cada comprobación consulta su DNS en resolvers públicos y, de las
          registradas, el RDAP. No visita ninguna web.
        </p>
        <ScanStatus page={page} />
        {page && page.counts.total > 0 && (
          <div className="flex flex-wrap items-center gap-2">
            <div className="flex rounded-md border p-0.5 text-xs">
              {(
                [
                  ["registered", `Registradas (${page.counts.registered})`],
                  ["all", `Todas (${page.counts.total})`],
                ] as const
              ).map(([value, label]) => (
                <button
                  key={value}
                  type="button"
                  onClick={() => setFilter(value)}
                  aria-pressed={filter === value}
                  className={cn(
                    "rounded px-2 py-1",
                    filter === value ? "bg-accent font-medium" : "text-muted-foreground",
                  )}
                >
                  {label}
                </button>
              ))}
            </div>
            <div className="relative min-w-48 flex-1">
              <Search className="absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
              <Input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Buscar variante…"
                className="h-8 pl-8"
                aria-label="Buscar variante"
              />
            </div>
            <span className="font-mono text-xs text-muted-foreground">
              {page.counts.resolves} resuelven · {page.counts.has_mx} con MX
            </span>
          </div>
        )}
        {error && <p className="text-sm text-destructive">{error}</p>}
        {page && page.items.length > 0 && (
          <VariantsTable
            items={page.items}
            clientId={client.id}
            lastScanAt={scan?.started_at ?? null}
            onRegistered={() => {
              onAssetCreated();
              void load();
            }}
          />
        )}
        {page && page.items.length === 0 && page.counts.total > 0 && (
          <p className="text-sm text-muted-foreground">
            {filter === "registered" ? "Ninguna variante registrada." : "Ninguna coincide."}
          </p>
        )}
        {page && page.total > page.items.length && (
          <p className="text-xs text-muted-foreground">
            Se muestran {page.items.length.toLocaleString("es-ES")} de{" "}
            {page.total.toLocaleString("es-ES")}. Usa el buscador para encontrar una concreta.
          </p>
        )}
      </CardContent>
    </Card>
  );
}

function ScanStatus({ page }: { page: VariantPage | null }) {
  if (!page) return <Loader2 className="size-4 animate-spin text-muted-foreground" />;
  const scan = page.scan;
  if (!scan) return <p className="text-sm text-muted-foreground">Sin comprobar todavía.</p>;
  if (scan.status === "pending" || scan.status === "running") {
    return (
      <p className="text-sm text-muted-foreground">
        Comprobación en curso desde {formatUtc(scan.started_at ?? scan.created_at)}
        {scan.actor_name && <> · {scan.actor_name}</>}.
      </p>
    );
  }
  if (scan.status === "failed") {
    return (
      <p className="text-sm text-destructive">
        La última comprobación falló{scan.error && <>: {scan.error}</>}
      </p>
    );
  }
  const s = scan.summary;
  return (
    <p className="text-sm">
      <span className="text-muted-foreground">
        Última comprobación {scan.finished_at && formatUtc(scan.finished_at)}
        {scan.actor_name && <> · {scan.actor_name}</>}
      </span>
      {s && (
        <>
          {" "}
          · {s.checked.toLocaleString("es-ES")} variantes comprobadas, {s.registered} registradas
          {s.new_registered > 0 && (
            <span className="font-medium text-destructive"> · {s.new_registered} nuevas</span>
          )}
          {s.changed > 0 && <span className="text-warning"> · {s.changed} con cambios</span>}
          {s.failed > 0 && (
            <span className="text-muted-foreground"> · {s.failed} sin respuesta del DNS</span>
          )}
        </>
      )}
    </p>
  );
}

function VariantsTable({
  items,
  clientId,
  lastScanAt,
  onRegistered,
}: {
  items: WatchedVariant[];
  clientId: string;
  lastScanAt: string | null;
  onRegistered: () => void;
}) {
  return (
    <div className="overflow-x-auto rounded-md border">
      <table className="w-full text-sm">
        <thead className="bg-muted/40 text-left text-xs text-muted-foreground">
          <tr>
            <th className="px-3 py-2 font-medium">Variante</th>
            <th className="px-3 py-2 font-medium">Técnica</th>
            <th className="px-3 py-2 font-medium">Estado</th>
            <th className="px-3 py-2 font-medium">Registro</th>
            <th className="px-3 py-2 font-medium">Último cambio</th>
            <th className="px-3 py-2" />
          </tr>
        </thead>
        <tbody>
          {items.map((v) => {
            const recent = !!(v.changed_at && lastScanAt && v.changed_at >= lastScanAt);
            return (
              <tr key={v.id} className={cn("border-t align-top", recent && "bg-warning/5")}>
                <td className="px-3 py-2">
                  <span className="font-mono text-xs break-all">{defang(v.variant)}</span>
                  {v.unicode && (
                    <span className="block text-xs text-muted-foreground">
                      Se ve como {defang(v.unicode)}
                    </span>
                  )}
                  <span className="block text-xs text-muted-foreground">de {v.base_domain}</span>
                </td>
                <td className="px-3 py-2 text-xs">{FUZZER_LABELS[v.fuzzer] ?? v.fuzzer}</td>
                <td className="px-3 py-2">
                  <VariantState variant={v} />
                </td>
                <td className="px-3 py-2 text-xs">
                  {v.registrar && <span className="block">{v.registrar}</span>}
                  {v.whois_created_at && (
                    <span className="block text-muted-foreground">
                      Creado {formatUtcDate(v.whois_created_at)}
                    </span>
                  )}
                  {!v.registrar && !v.whois_created_at && (
                    <span className="text-muted-foreground">—</span>
                  )}
                </td>
                <td className="px-3 py-2 text-xs">
                  {v.change_summary ? (
                    <>
                      <span className={cn("block", recent && "font-medium text-warning")}>
                        {v.change_summary}
                      </span>
                      {v.changed_at && (
                        <span className="text-muted-foreground">{formatUtc(v.changed_at)}</span>
                      )}
                    </>
                  ) : (
                    <span className="text-muted-foreground">—</span>
                  )}
                </td>
                <td className="px-3 py-2 text-right">
                  {v.registered && (
                    <RegisterVariant variant={v} clientId={clientId} onRegistered={onRegistered} />
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function VariantState({ variant: v }: { variant: WatchedVariant }) {
  if (!v.last_checked_at) return <span className="text-xs text-muted-foreground">Sin respuesta</span>;
  if (!v.registered) return <span className="text-xs text-muted-foreground">No registrada</span>;
  return (
    <span className="flex flex-wrap gap-1">
      <Badge variant="outline" className="border-transparent bg-destructive/15 text-destructive">
        Registrada
      </Badge>
      {v.resolves && (
        <Badge variant="outline" title={v.ips.join("\n")}>
          Resuelve
        </Badge>
      )}
      {v.has_mx && (
        <Badge variant="outline" title={v.mx.join("\n")}>
          MX
        </Badge>
      )}
    </span>
  );
}

function RegisterVariant({
  variant,
  clientId,
  onRegistered,
}: {
  variant: WatchedVariant;
  clientId: string;
  onRegistered: () => void;
}) {
  const egress = useContext(DirectEgressContext);
  const navigate = useNavigate();
  const canWrite = useCan("asset.write");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (variant.asset_id) {
    return (
      <Link
        to={`/assets/${variant.asset_id}`}
        className="inline-flex items-center gap-1 text-xs text-primary hover:underline"
      >
        Ver activo <ArrowRight className="size-3" />
      </Link>
    );
  }
  if (!canWrite) return null;

  async function register() {
    setBusy(true);
    setError(null);
    try {
      const created = await egress.createAsset({
        type: "domain",
        value: variant.variant,
        status: "detected",
        platform: null,
        client_id: clientId,
        notes: `Dominio parecido a ${variant.base_domain} (${FUZZER_LABELS[variant.fuzzer] ?? variant.fuzzer})`,
        detected_at: null,
        whois_created_at: null,
        registrar: null,
        nature: null,
      });
      if (created) {
        onRegistered();
        navigate(`/assets/${created.id}`);
      }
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
    <span className="inline-flex items-center gap-2">
      {error && <span className="text-xs text-destructive">{error}</span>}
      <Button
        size="sm"
        variant="outline"
        className="h-7 px-2 text-xs"
        disabled={busy}
        onClick={() => void register()}
        title={`Dar de alta ${defang(variant.variant)} como activo de tipo dominio del cliente`}
      >
        {busy ? <Loader2 className="animate-spin" /> : <Plus />}
        Activo
      </Button>
    </span>
  );
}
