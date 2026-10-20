import { useCallback, useEffect, useState } from "react";
import { Loader2, Plus, Search, Star } from "lucide-react";
import { useSearchParams } from "react-router";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { cn } from "@/lib/utils";
import { providersApi } from "@/services/providers";
import type { ProviderKind, ProviderRead } from "@/types/providers";

import { ASSET_TYPE_META } from "../assets/assetTypes";
import { useCan } from "../auth/authContext";
import { ProviderFormDialog } from "./ProviderFormDialog";
import { PROVIDER_KINDS, PROVIDER_KIND_LABELS, rulesSummary } from "./providerMeta";

const ALL = "all";

/** Catálogo de proveedores. `?id=` abre directamente la ficha de un proveedor. */
export function ProvidersPage() {
  const [params, setParams] = useSearchParams();
  const [providers, setProviders] = useState<ProviderRead[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [kind, setKind] = useState<ProviderKind | typeof ALL>(ALL);
  const [creating, setCreating] = useState(false);
  const canWrite = useCan("provider.write");

  const load = useCallback(async () => {
    try {
      setProviders(await providersApi.list());
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const editingId = params.get("id");
  const editing = providers?.find((p) => p.id === editingId) ?? null;

  function openProvider(id: string | null) {
    setParams(id ? { id } : {}, { replace: true });
  }

  const q = query.trim().toLowerCase();
  const shown =
    providers?.filter(
      (p) =>
        (kind === ALL || p.kinds.includes(kind)) &&
        (!q ||
          p.name.toLowerCase().includes(q) ||
          rulesSummary(p.match_rules).toLowerCase().includes(q)),
    ) ?? [];

  return (
    <section className="relative min-h-0 min-w-0 flex-1 overflow-y-auto">
      <div className="mx-auto grid max-w-6xl gap-4 p-4 sm:p-6">
        <div>
          <h2 className="text-lg font-semibold tracking-tight">Proveedores</h2>
          <p className="text-sm text-muted-foreground">
            Registradores, hostings, CDN, plataformas y listas de bloqueo a los que se dirigen los
            takedowns. Se reconocen en los activos por sus reglas y sus canales se proponen en las
            vías de takedown.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="relative min-w-48 flex-1">
            <Search className="absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
            <Input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Buscar por nombre, ASN, dominio, IANA ID…"
              className="pl-8"
              aria-label="Buscar proveedores"
            />
          </div>
          <Select value={kind} onValueChange={(v) => setKind(v as ProviderKind | typeof ALL)}>
            <SelectTrigger className="w-44" aria-label="Filtrar por tipo">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={ALL}>Todos los tipos</SelectItem>
              {PROVIDER_KINDS.map((k) => (
                <SelectItem key={k} value={k}>
                  {PROVIDER_KIND_LABELS[k]}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          <span className="font-mono text-xs text-muted-foreground">
            {shown.length} {shown.length === 1 ? "proveedor" : "proveedores"}
          </span>
          {canWrite && (
            <Button className="ml-auto" onClick={() => setCreating(true)}>
              <Plus /> Nuevo proveedor
            </Button>
          )}
        </div>

        {error && <p className="text-sm text-destructive">{error}</p>}
        {!providers && !error && <Loader2 className="size-5 animate-spin text-muted-foreground" />}

        <ul className="grid gap-2">
          {shown.map((p) => (
            <li key={p.id}>
              <button
                type="button"
                onClick={() => openProvider(p.id)}
                className={cn(
                  "grid w-full gap-1.5 rounded-lg border bg-card p-3 text-left hover:bg-accent/50",
                  !p.active && "opacity-60",
                )}
              >
                <span className="flex flex-wrap items-center gap-2">
                  <span className="font-medium">{p.name}</span>
                  {p.kinds.map((k) => (
                    <Badge key={k} variant="secondary">
                      {PROVIDER_KIND_LABELS[k]}
                    </Badge>
                  ))}
                  {!p.active && <Badge variant="outline">Inactivo</Badge>}
                  <span className="ml-auto text-xs text-muted-foreground">
                    {p.asset_types.length
                      ? p.asset_types.map((t) => ASSET_TYPE_META[t].label).join(", ")
                      : "Todos los tipos de activo"}
                  </span>
                </span>
                <span className="truncate font-mono text-xs text-muted-foreground">
                  {rulesSummary(p.match_rules) || "Sin reglas de reconocimiento"}
                </span>
                <span className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">
                  {p.channels.length === 0 ? (
                    <span className="text-muted-foreground italic">
                      Sin canales (se usan los contactos de RDAP)
                    </span>
                  ) : (
                    p.channels.map((c) => (
                      <span key={c.value} className="flex items-center gap-1 font-mono">
                        {c.preferred && <Star className="size-3 fill-warning text-warning" />}
                        {c.value}
                      </span>
                    ))
                  )}
                </span>
              </button>
            </li>
          ))}
        </ul>
      </div>

      <ProviderFormDialog
        open={creating || editing !== null}
        onOpenChange={(open) => {
          if (!open) {
            setCreating(false);
            openProvider(null);
          }
        }}
        provider={creating ? null : editing}
        onSaved={() => void load()}
      />
    </section>
  );
}
