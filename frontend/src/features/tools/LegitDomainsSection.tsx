import { useEffect, useMemo, useState, type FormEvent } from "react";
import { Loader2, Plus, Search, ShieldCheck, Trash2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { legitDomainsApi } from "@/services/legitDomains";
import type { LegitDomain } from "@/types/legitDomains";
import type { ToolRead } from "@/types/tools";

import { ToolIcon } from "./ToolIcon";

/**
 * Lista compartida de dominios legítimos (plataformas y servicios conocidos). La explicación de
 * para qué sirve sale de las herramientas que la usan (`needs_legit_domains`), así no se queda
 * desfasada al añadir más.
 */
export function LegitDomainsSection({
  tools,
  onCountChange,
}: {
  tools: ToolRead[] | null;
  onCountChange: (count: number) => void;
}) {
  const [items, setItems] = useState<LegitDomain[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState("");
  const [domain, setDomain] = useState("");
  const [note, setNote] = useState("");
  const [adding, setAdding] = useState(false);
  const [addError, setAddError] = useState<string | null>(null);
  const [removing, setRemoving] = useState<string | null>(null);

  useEffect(() => {
    legitDomainsApi
      .list()
      .then(setItems)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)));
  }, []);

  useEffect(() => {
    if (items) onCountChange(items.length);
  }, [items, onCountChange]);

  const users = tools?.filter((t) => t.needs_legit_domains) ?? [];
  const q = filter.trim().toLowerCase();
  const shown = useMemo(
    () =>
      (items ?? []).filter(
        (d) => d.domain.includes(q) || (d.note ?? "").toLowerCase().includes(q),
      ),
    [items, q],
  );

  async function onAdd(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!domain.trim()) return;
    setAdding(true);
    setAddError(null);
    try {
      const created = await legitDomainsApi.add({ domain: domain.trim(), note: note.trim() || null });
      setItems((list) =>
        [...(list ?? []), created].sort((a, b) => a.domain.localeCompare(b.domain)),
      );
      setDomain("");
      setNote("");
    } catch (err) {
      setAddError(err instanceof Error ? err.message : String(err));
    } finally {
      setAdding(false);
    }
  }

  async function onRemove(value: string) {
    setRemoving(value);
    setError(null);
    try {
      await legitDomainsApi.remove(value);
      setItems((list) => list?.filter((d) => d.domain !== value) ?? null);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setRemoving(null);
    }
  }

  return (
    <Card>
      <CardHeader className="flex flex-row items-start gap-3">
        <div className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-primary/15 text-primary">
          <ShieldCheck className="size-5" />
        </div>
        <div className="grid min-w-0 flex-1 gap-1.5">
          <CardTitle>Dominios legítimos</CardTitle>
          <CardDescription>
            Plataformas y servicios conocidos (Google, Microsoft, GitHub, Netlify…) que no son
            sospechosos aunque aparezcan junto a un activo. Cada entrada cubre también sus
            subdominios: <span className="font-mono">google.com</span> incluye{" "}
            <span className="font-mono">drive.google.com</span>. No afecta a los activos que ya
            tengas registrados ni impide registrar uno de estos dominios.
          </CardDescription>
        </div>
      </CardHeader>
      <CardContent className="grid gap-5">
        {users.length > 0 && (
          <div className="grid gap-2">
            <h3 className="text-sm font-medium">Dónde se usa</h3>
            <ul className="grid gap-2">
              {users.map((t) => (
                <li key={t.key} className="flex items-start gap-2 text-sm">
                  <ToolIcon toolKey={t.key} className="mt-0.5 size-4 shrink-0 text-primary" />
                  <span>
                    <span className="font-medium">{t.name}:</span>{" "}
                    <span className="text-muted-foreground">{t.legit_domains_usage}</span>
                  </span>
                </li>
              ))}
            </ul>
          </div>
        )}

        <form onSubmit={onAdd} className="grid gap-2">
          <h3 className="text-sm font-medium">Añadir dominio</h3>
          <div className="flex flex-wrap gap-2">
            <Input
              value={domain}
              onChange={(e) => setDomain(e.target.value)}
              placeholder="ejemplo.com"
              aria-label="Dominio legítimo"
              className="w-56 font-mono text-xs"
              autoComplete="off"
              spellCheck={false}
            />
            <Input
              value={note}
              onChange={(e) => setNote(e.target.value)}
              maxLength={500}
              placeholder="Nota (opcional), p. ej. «CDN de Google»"
              aria-label="Nota (opcional)"
              className="min-w-48 flex-1"
            />
            <Button type="submit" disabled={adding || !domain.trim()}>
              {adding ? <Loader2 className="animate-spin" /> : <Plus />}
              Añadir
            </Button>
          </div>
          {addError && <p className="text-sm text-destructive">{addError}</p>}
        </form>

        <div className="grid gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-sm font-medium">
              En la lista{" "}
              {items && (
                <span className="text-muted-foreground">
                  ({items.length.toLocaleString("es-ES")})
                </span>
              )}
            </h3>
            {items && items.length > 0 && (
              <div className="relative ml-auto w-full sm:w-64">
                <Search className="pointer-events-none absolute top-1/2 left-2 size-3.5 -translate-y-1/2 text-muted-foreground" />
                <Input
                  type="search"
                  value={filter}
                  onChange={(e) => setFilter(e.target.value)}
                  placeholder="Buscar dominio o nota"
                  aria-label="Buscar dominio legítimo"
                  className="h-8 pl-7 text-xs"
                />
              </div>
            )}
          </div>
          {error && <p className="text-sm text-destructive">{error}</p>}
          {!items && !error && <Loader2 className="size-5 animate-spin text-muted-foreground" />}
          {items && items.length === 0 && (
            <p className="text-sm text-muted-foreground">La lista está vacía.</p>
          )}
          {items && items.length > 0 && (
            <ul className="max-h-[28rem] divide-y overflow-y-auto rounded-md border">
              {shown.map((d) => (
                <li key={d.domain} className="flex items-center gap-3 px-3 py-1.5">
                  <span className="font-mono text-xs">{d.domain}</span>
                  {d.note && (
                    <span className="min-w-0 truncate text-xs text-muted-foreground" title={d.note}>
                      {d.note}
                    </span>
                  )}
                  <Button
                    variant="ghost"
                    size="icon"
                    className="ml-auto size-7 shrink-0"
                    onClick={() => void onRemove(d.domain)}
                    disabled={removing === d.domain}
                    aria-label={`Quitar ${d.domain}`}
                    title="Quitar de la lista"
                  >
                    {removing === d.domain ? <Loader2 className="animate-spin" /> : <Trash2 />}
                  </Button>
                </li>
              ))}
              {shown.length === 0 && (
                <li className="px-3 py-2 text-sm text-muted-foreground">Ningún dominio coincide.</li>
              )}
            </ul>
          )}
        </div>
      </CardContent>
    </Card>
  );
}
