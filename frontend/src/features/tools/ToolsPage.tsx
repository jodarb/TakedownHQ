import { useEffect, useId, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Check, FileUp, Loader2, Search, Server, ShieldCheck, Wrench } from "lucide-react";
import { useSearchParams } from "react-router";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { cn, formatUtc } from "@/lib/utils";
import { legitDomainsApi } from "@/services/legitDomains";
import { toolsApi } from "@/services/tools";
import { vpsApi } from "@/services/vps";
import type { AssetStatus } from "@/types/assets";
import type { ToolConfigUpdate, ToolRead, ToolWordlist } from "@/types/tools";
import type { VpsRead } from "@/types/vps";

import { ASSET_STATUSES, ASSET_STATUS_META } from "../assets/assetStatuses";
import { ASSET_TYPE_META } from "../assets/assetTypes";
import { ToolIcon } from "./ToolIcon";
import { fieldLabel, SCHEDULE_OPTIONS } from "./toolMeta";
import { LegitDomainsSection } from "./LegitDomainsSection";
import { VpsSection } from "./VpsSection";

const NO_VPS: VpsRead = {
  configured: false,
  name: null,
  protocol: null,
  endpoint: null,
  addresses: [],
  public_key: null,
  preshared_key: false,
  updated_at: null,
};

type Section = "tools" | "vps" | "legitimos";
const SECTIONS: Section[] = ["tools", "vps", "legitimos"];

/** Texto comparable: minúsculas y sin tildes. */
function fold(text: string): string {
  return text.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
}

/** La herramienta coincide con la búsqueda (nombre, descripción, clave o tipos de activo). */
function matches(tool: ToolRead, query: string): boolean {
  const q = fold(query.trim());
  if (!q) return true;
  const haystack = fold(
    [
      tool.name,
      tool.description,
      tool.key,
      ...tool.asset_types.map((t) => ASSET_TYPE_META[t].label),
    ].join(" "),
  );
  return q.split(/\s+/).every((word) => haystack.includes(word));
}

/**
 * Configuración de herramientas, en tres subsecciones (en la URL: `?seccion=vps|legitimos`): el
 * catálogo de herramientas con un buscador (`?q=`), el VPS de salida y la lista de dominios
 * legítimos que usan varias herramientas.
 */
export function ToolsPage() {
  const [params, setParams] = useSearchParams();
  const requested = params.get("seccion") as Section | null;
  const section: Section = requested && SECTIONS.includes(requested) ? requested : "tools";
  const query = params.get("q") ?? "";

  const [tools, setTools] = useState<ToolRead[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [vps, setVps] = useState<VpsRead | null>(null);
  const [legitCount, setLegitCount] = useState<number | null>(null);

  useEffect(() => {
    toolsApi
      .list()
      .then(setTools)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)));
    vpsApi
      .get()
      .then(setVps)
      .catch(() => setVps(NO_VPS));
    legitDomainsApi
      .list()
      .then((list) => setLegitCount(list.length))
      .catch(() => setLegitCount(null));
  }, []);

  function setParam(key: string, value: string | null) {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    setParams(next, { replace: true });
  }

  const shown = tools?.filter((t) => matches(t, query)) ?? [];
  const usingVps = tools?.filter((t) => t.supports_vps && t.config.use_vps).length ?? 0;

  return (
    <section className="relative min-h-0 min-w-0 flex-1 overflow-y-auto">
      <div className="mx-auto grid max-w-4xl gap-4 p-4 sm:p-6">
        <div>
          <h2 className="text-lg font-semibold tracking-tight">Herramientas</h2>
          <p className="text-sm text-muted-foreground">
            Se asocian a tipos de activo y se lanzan al registrar, al cambiar de estado,
            periódicamente o a mano desde el detalle del activo. Cada propiedad que modifican queda
            en el registro de cambios del activo.
          </p>
        </div>

        <div role="tablist" aria-label="Secciones" className="flex w-fit gap-1 rounded-lg bg-muted p-1">
          <SectionTab
            active={section === "tools"}
            onClick={() => setParam("seccion", null)}
            icon={<Wrench className="size-4" />}
          >
            Herramientas
            {tools && <span className="text-xs text-muted-foreground">{tools.length}</span>}
          </SectionTab>
          <SectionTab
            active={section === "vps"}
            onClick={() => setParam("seccion", "vps")}
            icon={<Server className="size-4" />}
          >
            VPS de salida
            {vps && (
              <span
                className={cn(
                  "size-2 rounded-full",
                  vps.configured ? "bg-success" : "bg-muted-foreground/40",
                )}
                title={vps.configured ? "Configurado" : "Sin configurar"}
              />
            )}
          </SectionTab>
          <SectionTab
            active={section === "legitimos"}
            onClick={() => setParam("seccion", "legitimos")}
            icon={<ShieldCheck className="size-4" />}
          >
            Dominios legítimos
            {legitCount !== null && (
              <span className="text-xs text-muted-foreground">{legitCount}</span>
            )}
          </SectionTab>
        </div>

        {section === "legitimos" ? (
          <LegitDomainsSection tools={tools} onCountChange={setLegitCount} />
        ) : section === "vps" ? (
          <>
            <VpsSection vps={vps} onChange={setVps} />
            {tools && (
              <p className="text-sm text-muted-foreground">
                {usingVps === 0
                  ? "Ninguna herramienta sale por el VPS. Se activa en la configuración de cada una (subsección Herramientas)."
                  : `${usingVps} ${usingVps === 1 ? "herramienta sale" : "herramientas salen"} por el VPS: ${tools
                      .filter((t) => t.supports_vps && t.config.use_vps)
                      .map((t) => t.name)
                      .join(", ")}.`}
              </p>
            )}
          </>
        ) : (
          <div className="grid gap-4">
            <div className="relative sm:max-w-sm">
              <Search className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
              <Input
                type="search"
                value={query}
                onChange={(e) => setParam("q", e.target.value)}
                placeholder="Buscar herramienta…"
                aria-label="Buscar herramienta"
                className="pl-8"
              />
            </div>
            {error && <p className="text-sm text-destructive">{error}</p>}
            {!tools && !error && <Loader2 className="size-5 animate-spin text-muted-foreground" />}
            {tools && query.trim() && (
              <p className="text-xs text-muted-foreground">
                {shown.length} de {tools.length} herramientas
              </p>
            )}
            {tools && shown.length === 0 && (
              <p className="text-sm text-muted-foreground">Ninguna herramienta coincide.</p>
            )}
            {shown.map((tool) => (
              <ToolCard
                key={tool.key}
                tool={tool}
                vpsConfigured={vps?.configured ?? true}
                onShowVps={() => setParam("seccion", "vps")}
                onShowLegit={() => setParam("seccion", "legitimos")}
                onSaved={(updated) =>
                  setTools((ts) => ts?.map((t) => (t.key === updated.key ? updated : t)) ?? null)
                }
              />
            ))}
          </div>
        )}
      </div>
    </section>
  );
}

function SectionTab({
  active,
  onClick,
  icon,
  children,
}: {
  active: boolean;
  onClick: () => void;
  icon: ReactNode;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      role="tab"
      aria-selected={active}
      onClick={onClick}
      className={cn(
        "flex items-center gap-2 rounded-md px-3 py-1.5 text-sm font-medium transition-colors",
        active
          ? "bg-background text-foreground shadow-sm"
          : "text-muted-foreground hover:text-foreground",
      )}
    >
      {icon}
      {children}
    </button>
  );
}

/** Diccionario editable de una herramienta (hoy «dirbuster»): subir un .txt reemplaza el anterior. */
function WordlistSection({ toolKey }: { toolKey: string }) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [wordlist, setWordlist] = useState<ToolWordlist | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showPreview, setShowPreview] = useState(false);

  useEffect(() => {
    let cancelled = false;
    toolsApi
      .wordlist(toolKey)
      .then((wl) => !cancelled && setWordlist(wl))
      .catch(() => {})
      .finally(() => !cancelled && setLoaded(true));
    return () => {
      cancelled = true;
    };
  }, [toolKey]);

  async function onFile(file: File | undefined) {
    if (!file) return;
    setUploading(true);
    setError(null);
    try {
      setWordlist(await toolsApi.uploadWordlist(toolKey, file));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setUploading(false);
      if (inputRef.current) inputRef.current.value = "";
    }
  }

  return (
    <div className="grid gap-2">
      <h3 className="text-sm font-medium">Diccionario</h3>
      <p className="text-xs text-muted-foreground">
        Una ruta por línea (estilo dirbuster). Subir un fichero <code>.txt</code> reemplaza por
        completo el diccionario actual. Se ignoran líneas vacías y comentarios (<code>#</code>).
      </p>
      {loaded &&
        (wordlist ? (
          <p className="text-sm">
            <span className="font-mono">{wordlist.filename}</span> ·{" "}
            {wordlist.line_count.toLocaleString("es-ES")} rutas ·{" "}
            <span className="text-muted-foreground">actualizado {formatUtc(wordlist.updated_at)}</span>
          </p>
        ) : (
          <p className="text-sm text-muted-foreground">No hay diccionario cargado.</p>
        ))}
      {wordlist && wordlist.preview.length > 0 && (
        <div className="grid gap-1.5">
          <button
            type="button"
            onClick={() => setShowPreview((o) => !o)}
            aria-expanded={showPreview}
            className="w-fit text-xs font-medium text-primary hover:underline"
          >
            {showPreview ? "Ocultar primeras rutas" : "Ver primeras rutas"}
          </button>
          {showPreview && (
            <ul className="max-h-48 overflow-y-auto rounded-md bg-muted/40 p-2 font-mono text-xs">
              {wordlist.preview.map((line, i) => (
                <li key={`${i}-${line}`} className="break-all">
                  {line}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
      <input
        ref={inputRef}
        type="file"
        accept=".txt,text/plain"
        className="hidden"
        onChange={(e) => void onFile(e.target.files?.[0])}
      />
      <Button
        type="button"
        variant="outline"
        size="sm"
        className="w-fit"
        disabled={uploading}
        onClick={() => inputRef.current?.click()}
      >
        {uploading ? <Loader2 className="animate-spin" /> : <FileUp />}
        Subir diccionario (.txt)
      </Button>
      {error && <p className="text-sm text-destructive">{error}</p>}
    </div>
  );
}

function ToolCard({
  tool,
  vpsConfigured,
  onShowVps,
  onShowLegit,
  onSaved,
}: {
  tool: ToolRead;
  vpsConfigured: boolean;
  onShowVps: () => void;
  onShowLegit: () => void;
  onSaved: (tool: ToolRead) => void;
}) {
  const id = useId();
  const [form, setForm] = useState<ToolConfigUpdate>(() => ({
    enabled: tool.config.enabled,
    trigger_on_create: tool.config.trigger_on_create,
    trigger_statuses: tool.config.trigger_statuses,
    create_interval_hours: tool.config.create_interval_hours,
    status_intervals: tool.config.status_intervals,
    settings: tool.config.settings,
    use_vps: tool.config.use_vps,
    allow_direct: tool.config.allow_direct,
  }));
  const [submitting, setSubmitting] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const set = <K extends keyof ToolConfigUpdate>(key: K, value: ToolConfigUpdate[K]) => {
    setSaved(false);
    setForm((f) => ({ ...f, [key]: value }));
  };

  function toggleStatus(status: AssetStatus, checked: boolean) {
    set(
      "trigger_statuses",
      checked
        ? ASSET_STATUSES.filter((s) => s === status || form.trigger_statuses.includes(s))
        : form.trigger_statuses.filter((s) => s !== status),
    );
  }

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      onSaved(await toolsApi.updateConfig(tool.key, form));
      setSaved(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Card>
      <CardHeader className="flex flex-row items-start gap-3">
        <div className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-primary/15 text-primary">
          <ToolIcon toolKey={tool.key} className="size-5" />
        </div>
        <div className="grid min-w-0 flex-1 gap-1.5">
          <CardTitle>{tool.name}</CardTitle>
          <CardDescription>{tool.description}</CardDescription>
          <div className="flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground">
            Aplica a
            {tool.asset_types.map((t) => (
              <Badge key={t} variant="secondary">
                {ASSET_TYPE_META[t].label}
              </Badge>
            ))}
            {tool.writes.length > 0 && (
              <>
                · Modifica
                {tool.writes.map((f) => (
                  <Badge key={f} variant="outline">
                    {fieldLabel(f)}
                  </Badge>
                ))}
              </>
            )}
          </div>
        </div>
        <div className="flex items-center gap-2">
          <Label htmlFor={`${id}-enabled`} className="text-sm">
            {form.enabled ? "Activa" : "Inactiva"}
          </Label>
          <Switch
            id={`${id}-enabled`}
            checked={form.enabled}
            onCheckedChange={(v) => set("enabled", v)}
          />
        </div>
      </CardHeader>

      <CardContent>
        <form onSubmit={onSubmit} className="grid gap-5">
          {!tool.manual_only && tool.manual_only_types.length > 0 && (
            <p className="text-sm text-muted-foreground">
              En{" "}
              {tool.manual_only_types.map((t) => ASSET_TYPE_META[t].label).join(", ")} solo se
              ejecuta a mano: los disparadores y la ejecución periódica no se aplican a ese tipo de
              activo.
            </p>
          )}
          {tool.manual_only ? (
            <p className="text-sm text-muted-foreground">
              Esta herramienta solo se ejecuta a mano, desde el detalle del activo. No tiene
              disparadores ni ejecución periódica.
            </p>
          ) : (
            <fieldset disabled={!form.enabled} className="grid gap-5 disabled:opacity-50">
              <div className="grid gap-2">
                <h3 className="text-sm font-medium">Disparadores</h3>
                <p className="text-xs text-muted-foreground">
                  Cada disparador ejecuta la herramienta una vez o, en modo periódico, la ejecuta y
                  arranca una periódica en el activo, que sigue hasta que se apague (a mano, al
                  cerrar el activo o tras 30 días sin cambio de estado). El disparador más reciente
                  sustituye a la periódica anterior. En el detalle de cada activo se puede fijar
                  otra periodicidad, que tiene prioridad.
                </p>
                <TriggerRow
                  label="Al registrar un activo"
                  checked={form.trigger_on_create}
                  onCheckedChange={(v) => set("trigger_on_create", v)}
                  interval={form.create_interval_hours}
                  onIntervalChange={(h) => set("create_interval_hours", h)}
                />
              </div>

              <div className="grid gap-2">
                <h3 className="text-sm font-medium">Al cambiar a estos estados</h3>
                {ASSET_STATUSES.map((s) => (
                  <TriggerRow
                    key={s}
                    label={ASSET_STATUS_META[s].label}
                    checked={form.trigger_statuses.includes(s)}
                    onCheckedChange={(v) => toggleStatus(s, v)}
                    interval={form.status_intervals[s] ?? null}
                    onIntervalChange={(h) => {
                      const next = { ...form.status_intervals };
                      if (h) next[s] = h;
                      else delete next[s];
                      set("status_intervals", next);
                    }}
                  />
                ))}
              </div>
            </fieldset>
          )}

          {tool.supports_vps && (
            <div className="grid gap-2">
              <h3 className="text-sm font-medium">Salida</h3>
              <label className="flex items-start gap-3 text-sm">
                <Switch
                  checked={form.use_vps}
                  onCheckedChange={(v) => set("use_vps", v)}
                  aria-label="Salir por el VPS"
                />
                <span className="grid gap-0.5">
                  <span className="flex items-center gap-1.5 font-medium">
                    <Server className="size-3.5" /> Salir por el VPS
                  </span>
                  <span className="text-xs text-muted-foreground">
                    El tráfico hacia el objetivo sale por el VPS de salida, no por la IP del
                    servidor. Si el túnel no está disponible, la ejecución falla sin modificar el
                    activo.
                  </span>
                </span>
              </label>
              {!form.use_vps && (
                <label className="flex items-start gap-3 text-sm">
                  <Switch
                    checked={form.allow_direct}
                    onCheckedChange={(v) => set("allow_direct", v)}
                    aria-label="Permitir ejecuciones automáticas por la IP del servidor"
                  />
                  <span className="grid gap-0.5">
                    <span className="font-medium">
                      Permitir ejecuciones automáticas por la IP del servidor
                    </span>
                    <span className="text-xs text-muted-foreground">
                      Sin este permiso, los disparadores y la ejecución periódica no la lanzan
                      mientras no salga por el VPS. Al dar de alta un activo o cambiar su estado se
                      te preguntará cada vez, y la ejecución manual siempre pide confirmación.
                    </span>
                    {form.allow_direct && (
                      <span className="text-xs text-warning">
                        Sus ejecuciones automáticas se conectarán al objetivo desde la IP del
                        servidor sin preguntar.
                      </span>
                    )}
                  </span>
                </label>
              )}
              {form.use_vps && !vpsConfigured && (
                <p className="text-xs text-warning">
                  No hay ningún VPS configurado: las ejecuciones fallarán hasta que lo configures
                  en{" "}
                  <button type="button" onClick={onShowVps} className="font-medium underline">
                    VPS de salida
                  </button>
                  .
                </p>
              )}
            </div>
          )}

          {tool.needs_wordlist && <WordlistSection toolKey={tool.key} />}

          {tool.needs_legit_domains && (
            <div className="grid gap-1">
              <h3 className="flex items-center gap-1.5 text-sm font-medium">
                <ShieldCheck className="size-3.5" /> Dominios legítimos
              </h3>
              <p className="text-sm text-muted-foreground">
                {tool.legit_domains_usage} La lista es común a varias herramientas y se edita en{" "}
                <button
                  type="button"
                  onClick={onShowLegit}
                  className="font-medium text-primary hover:underline"
                >
                  Dominios legítimos
                </button>
                .
              </p>
            </div>
          )}

          {tool.settings_schema.length > 0 && (
            <div className="grid gap-3">
              <h3 className="text-sm font-medium">Parámetros</h3>
              {tool.settings_schema.map((s) => (
                <div key={s.key} className="grid gap-1.5 sm:max-w-64">
                  <Label htmlFor={`${id}-${s.key}`}>{s.label}</Label>
                  <Input
                    id={`${id}-${s.key}`}
                    type="number"
                    min={s.minimum}
                    max={s.maximum}
                    value={form.settings[s.key] ?? s.default}
                    onChange={(e) =>
                      set("settings", { ...form.settings, [s.key]: Number(e.target.value) })
                    }
                    className="font-mono"
                  />
                  <p className="text-xs text-muted-foreground">
                    Entre {s.minimum} y {s.maximum} (por defecto {s.default}). {s.help}
                  </p>
                </div>
              ))}
            </div>
          )}

          {error && <p className="text-sm text-destructive">{error}</p>}
          <div className="flex items-center gap-3">
            <Button type="submit" disabled={submitting}>
              {submitting && <Loader2 className="animate-spin" />}
              Guardar configuración
            </Button>
            {saved ? (
              <span className="flex items-center gap-1 text-sm text-success">
                <Check className="size-4" /> Guardado
              </span>
            ) : (
              <span className="font-mono text-xs text-muted-foreground">
                Última modificación {formatUtc(tool.config.updated_at)}
              </span>
            )}
          </div>
        </form>
      </CardContent>
    </Card>
  );
}


/** Disparador con su modo: una vez o periódica cada N horas (solo si el disparador está activo). */
function TriggerRow({
  label,
  checked,
  onCheckedChange,
  interval,
  onIntervalChange,
}: {
  label: string;
  checked: boolean;
  onCheckedChange: (checked: boolean) => void;
  interval: number | null;
  onIntervalChange: (hours: number | null) => void;
}) {
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
      <label className="flex w-48 items-center gap-2 text-sm">
        <Checkbox checked={checked} onCheckedChange={(v) => onCheckedChange(v === true)} />
        {label}
      </label>
      {checked && (
        <Select
          value={String(interval ?? "once")}
          onValueChange={(v) => onIntervalChange(v === "once" ? null : Number(v))}
        >
          <SelectTrigger className="h-8 w-52" aria-label={`Modo del disparador ${label}`}>
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="once">Una vez</SelectItem>
            {SCHEDULE_OPTIONS.filter((o) => o.hours).map((o) => (
              <SelectItem key={o.label} value={String(o.hours)}>
                Periódica · {o.label.toLowerCase()}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      )}
    </div>
  );
}
