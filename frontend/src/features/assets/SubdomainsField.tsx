import { useEffect, useState, type ReactNode } from "react";
import { Check, ChevronRight, Copy, Loader2, Search } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { defang } from "@/lib/utils";
import { assetsApi } from "@/services/assets";

/** A partir de este tamaño se muestra un buscador sobre el listado. */
const FILTER_FROM = 15;
/** Subdominios que se muestran de inicio y que añade cada «Ver más». */
const PAGE = 10;

interface SubdomainsFieldProps {
  assetId: string;
  count: number | null;
  /** Marca de la herramienta que fijó el valor (ToolMarker). */
  marker?: ReactNode;
}

/** Número de subdominios; al pulsarlo se despliega el listado (cargado bajo demanda), de 10 en 10. */
export function SubdomainsField({ assetId, count, marker }: SubdomainsFieldProps) {
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState<string[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState("");
  const [visible, setVisible] = useState(PAGE);
  const [copied, setCopied] = useState(false);

  // Recargar el listado si cambia el recuento (nueva ejecución de la herramienta).
  useEffect(() => {
    setItems(null);
    setVisible(PAGE);
  }, [count]);

  useEffect(() => {
    if (!open || items !== null) return;
    let cancelled = false;
    assetsApi
      .subdomains(assetId)
      .then((res) => {
        if (!cancelled) setItems(res.items);
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(err instanceof Error ? err.message : String(err));
      });
    return () => {
      cancelled = true;
    };
  }, [open, items, assetId]);

  if (count === null) {
    return (
      <span className="flex flex-wrap items-center gap-2">
        <span className="text-muted-foreground">Sin analizar</span>
        {marker}
      </span>
    );
  }

  const q = filter.trim().toLowerCase();
  const matching = items?.filter((s) => s.includes(q)) ?? [];
  const shown = matching.slice(0, visible);
  const remaining = matching.length - shown.length;

  async function copyAll() {
    if (!items) return;
    await navigator.clipboard.writeText(items.join("\n"));
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  }

  return (
    <div className="grid gap-2">
      <span className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={() => setOpen((o) => !o)}
          disabled={count === 0}
          aria-expanded={open}
          className="flex items-center gap-1 rounded-md font-medium text-primary underline-offset-4 hover:underline disabled:text-foreground disabled:no-underline"
          title={count > 0 ? (open ? "Ocultar listado" : "Ver listado") : undefined}
        >
          {count > 0 && (
            <ChevronRight className={`size-3.5 transition-transform ${open ? "rotate-90" : ""}`} />
          )}
          {count.toLocaleString("es-ES")}
        </button>
        {marker}
      </span>

      {open && (
        <div className="grid gap-2 rounded-md border bg-muted/30 p-2">
          {error && <p className="text-xs text-destructive">{error}</p>}
          {!items && !error && <Loader2 className="size-4 animate-spin text-muted-foreground" />}
          {items && (
            <>
              <div className="flex items-center gap-2">
                {items.length >= FILTER_FROM && (
                  <div className="relative flex-1">
                    <Search className="absolute top-1/2 left-2 size-3.5 -translate-y-1/2 text-muted-foreground" />
                    <Input
                      value={filter}
                      onChange={(e) => {
                        setFilter(e.target.value);
                        setVisible(PAGE);
                      }}
                      placeholder="Filtrar subdominios"
                      aria-label="Filtrar subdominios"
                      className="h-7 pl-7 font-mono text-xs"
                    />
                  </div>
                )}
                <Button
                  variant="ghost"
                  size="sm"
                  className="ml-auto h-7 text-xs"
                  onClick={() => void copyAll()}
                  title="Copiar el listado completo (sin defang)"
                >
                  {copied ? <Check className="text-success" /> : <Copy />}
                  Copiar listado
                </Button>
              </div>
              {items.length < count && (
                <p className="text-xs text-muted-foreground">
                  Se guardaron {items.length.toLocaleString("es-ES")} de{" "}
                  {count.toLocaleString("es-ES")} (límite configurable en Configuración → Herramientas).
                </p>
              )}
              <ul className="max-h-64 overflow-y-auto font-mono text-xs">
                {shown.map((s) => (
                  <li key={s} className="truncate px-1 py-0.5" title={defang(s)}>
                    {defang(s)}
                  </li>
                ))}
                {shown.length === 0 && (
                  <li className="px-1 py-0.5 text-muted-foreground">Sin coincidencias.</li>
                )}
              </ul>
              {matching.length > 0 && (
                <div className="flex items-center gap-2 text-xs text-muted-foreground">
                  Mostrando {shown.length.toLocaleString("es-ES")} de{" "}
                  {matching.length.toLocaleString("es-ES")}
                  {remaining > 0 && (
                    <Button
                      variant="outline"
                      size="sm"
                      className="ml-auto h-6 px-2 text-[11px]"
                      onClick={() => setVisible((v) => v + PAGE)}
                    >
                      Ver {Math.min(PAGE, remaining)} más
                    </Button>
                  )}
                </div>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
}
