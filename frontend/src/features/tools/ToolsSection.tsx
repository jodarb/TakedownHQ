import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import {
  Check,
  ExternalLink,
  FileUp,
  KeyRound,
  Loader2,
  Search,
  Server,
  ShieldCheck,
  Users,
} from "lucide-react";
import { Link } from "react-router";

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
import { formatUtc } from "@/lib/utils";
import { toolsApi } from "@/services/tools";
import type { AssetStatus } from "@/types/assets";
import type { ToolApiKey, ToolConfigUpdate, ToolRead, ToolWordlist } from "@/types/tools";
import type { VpsRead } from "@/types/vps";

import { ASSET_STATUSES, ASSET_STATUS_META } from "../assets/assetStatuses";
import { ASSET_TYPE_META } from "../assets/assetTypes";
import { settingsPath } from "../settings/settingsLinks";
import { useAppSettings } from "../settings/useAppSettings";
import { inactivityText } from "./periodic";
import { ToolIcon } from "./ToolIcon";
import { fieldLabel, SCHEDULE_OPTIONS, UA_ROTATION_HELP } from "./toolMeta";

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
 * Subsección «Herramientas» de Configuración: el catálogo de herramientas con un buscador por
 * nombre, descripción, clave o tipo de activo (`?q=`). Los datos los carga `SettingsPage`.
 */
export function ToolsSection({
  tools,
  error,
  vps,
  query,
  onQuery,
  onShowVps,
  onShowLegit,
  onSaved,
  readOnly = false,
}: {
  /** Sin permiso para cambiar la configuración: las tarjetas se ven pero no se editan. */
  readOnly?: boolean;
  tools: ToolRead[] | null;
  error: string | null;
  vps: VpsRead | null;
  query: string;
  onQuery: (query: string) => void;
  onShowVps: () => void;
  onShowLegit: () => void;
  onSaved: (tool: ToolRead) => void;
}) {
  const shown = tools?.filter((t) => matches(t, query)) ?? [];
  const appSettings = useAppSettings();
  const inactivityDays = appSettings?.schedule_inactivity_days;
  const directEgress = appSettings?.allow_direct_egress ?? true;
  return (
    <div className="grid gap-4">
      <p className="text-sm text-muted-foreground">
        Se asocian a tipos de activo y se lanzan al registrar, al cambiar de estado,
        periódicamente o a mano desde el detalle del activo. Cada propiedad que modifican queda en
        el registro de cambios del activo.
      </p>
      <div className="relative sm:max-w-sm">
        <Search className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
        <Input
          type="search"
          value={query}
          onChange={(e) => onQuery(e.target.value)}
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
      {/* Un fieldset desactivado desactiva todos los controles de dentro (el buscador queda fuera). */}
      <fieldset disabled={readOnly} className="contents">
        {shown.map((tool) => (
          <ToolCard
            key={tool.key}
            tool={tool}
            vpsConfigured={vps?.configured ?? true}
            onShowVps={onShowVps}
            onShowLegit={onShowLegit}
            onSaved={onSaved}
            inactivityDays={inactivityDays}
            directEgress={directEgress}
          />
        ))}
      </fieldset>
    </div>
  );
}

/** Textos del diccionario según lo que guarda (`ToolRead.wordlist_noun`). */
type WordlistTexts = { title: string; help: string; upload: string };

const ROUTES_TEXTS: WordlistTexts = {
  title: "Diccionario",
  help: "Una ruta por línea (estilo dirbuster). Subir un fichero .txt reemplaza por completo el diccionario actual.",
  upload: "Subir diccionario (.txt)",
};

const WORDLIST_TEXTS: Record<string, WordlistTexts> = {
  rutas: ROUTES_TEXTS,
  acortadores: {
    title: "Lista de acortadores",
    help: "Un dominio por línea; cubre también sus subdominios. Subir un fichero .txt reemplaza por completo la lista actual.",
    upload: "Subir lista (.txt)",
  },
};

/** Diccionario editable de una herramienta («dirbuster», acortadores): subir un .txt reemplaza el
 * anterior. */
function WordlistSection({ toolKey, noun }: { toolKey: string; noun: string }) {
  const texts = WORDLIST_TEXTS[noun] ?? ROUTES_TEXTS;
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
      <h3 className="text-sm font-medium">{texts.title}</h3>
      <p className="text-xs text-muted-foreground">
        {texts.help} Se ignoran líneas vacías y comentarios (<code>#</code>).
      </p>
      {loaded &&
        (wordlist ? (
          <p className="text-sm">
            <span className="font-mono">{wordlist.filename}</span> ·{" "}
            {wordlist.line_count.toLocaleString("es-ES")} {noun} ·{" "}
            <span className="text-muted-foreground">actualizado {formatUtc(wordlist.updated_at)}</span>
          </p>
        ) : (
          <p className="text-sm text-muted-foreground">No hay ninguna lista cargada.</p>
        ))}
      {wordlist && wordlist.preview.length > 0 && (
        <div className="grid gap-1.5">
          <button
            type="button"
            onClick={() => setShowPreview((o) => !o)}
            aria-expanded={showPreview}
            className="w-fit text-xs font-medium text-primary hover:underline"
          >
            {showPreview ? "Ocultar el principio de la lista" : "Ver el principio de la lista"}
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
        {texts.upload}
      </Button>
      {error && <p className="text-sm text-destructive">{error}</p>}
    </div>
  );
}

/** Claves de API de la herramienta: se guardan cifradas y nunca se vuelven a mostrar. La de la web
 * manda sobre la del .env. */
function ApiKeysSection({ tool, onSaved }: { tool: ToolRead; onSaved: (tool: ToolRead) => void }) {
  return (
    <div className="grid gap-3">
      <h3 className="flex items-center gap-1.5 text-sm font-medium">
        <KeyRound className="size-3.5" /> Claves de API
      </h3>
      <p className="text-xs text-muted-foreground">
        Se guardan cifradas y no se vuelven a mostrar. La que guardes aquí sustituye a la del{" "}
        <code>.env</code>; si la quitas, se usa la del <code>.env</code> si la hay.
      </p>
      {tool.api_keys.map((k) => (
        <ApiKeyRow key={k.name} toolKey={tool.key} apiKey={k} onSaved={onSaved} />
      ))}
    </div>
  );
}

function ApiKeyRow({
  toolKey,
  apiKey,
  onSaved,
}: {
  toolKey: string;
  apiKey: ToolApiKey;
  onSaved: (tool: ToolRead) => void;
}) {
  const id = useId();
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);

  async function save(next: string | null) {
    setBusy(true);
    setError(null);
    setDone(null);
    try {
      onSaved(await toolsApi.setApiKeys(toolKey, { [apiKey.name]: next }));
      setValue("");
      setDone(next === null ? "Quitada" : "Guardada");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid gap-1.5 rounded-md border p-3">
      <div className="flex flex-wrap items-center gap-2">
        <Label htmlFor={id}>{apiKey.label}</Label>
        <ApiKeySource apiKey={apiKey} />
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <Input
          id={id}
          type="password"
          autoComplete="off"
          spellCheck={false}
          value={value}
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={(e) => {
            // Dentro del formulario de la herramienta: Intro guarda la clave, no la configuración.
            if (e.key === "Enter") {
              e.preventDefault();
              if (value.trim()) void save(value);
            }
          }}
          placeholder={apiKey.source === "web" ? "Nueva clave (sustituye a la guardada)" : "Clave"}
          className="font-mono sm:max-w-md"
        />
        <Button
          type="button"
          variant="outline"
          size="sm"
          disabled={busy || !value.trim()}
          onClick={() => void save(value)}
        >
          {busy && <Loader2 className="animate-spin" />}
          Guardar clave
        </Button>
        {apiKey.source === "web" && (
          <Button
            type="button"
            variant="ghost"
            size="sm"
            disabled={busy}
            onClick={() => void save(null)}
          >
            Quitar
          </Button>
        )}
        {done && (
          <span className="flex items-center gap-1 text-sm text-success">
            <Check className="size-4" /> {done}
          </span>
        )}
      </div>
      <p className="text-xs text-muted-foreground">
        {apiKey.help} En el <code>.env</code>: <code>{apiKey.env}</code>.
        {apiKey.url && (
          <>
            {" "}
            <a
              href={apiKey.url}
              target="_blank"
              rel="noreferrer noopener"
              className="inline-flex items-center gap-0.5 font-medium text-primary hover:underline"
            >
              Conseguir la clave <ExternalLink className="size-3" />
            </a>
          </>
        )}
      </p>
      {apiKey.error && <p className="text-xs text-destructive">{apiKey.error}</p>}
      {error && <p className="text-sm text-destructive">{error}</p>}
    </div>
  );
}

function ApiKeySource({ apiKey }: { apiKey: ToolApiKey }) {
  if (apiKey.source === "web") {
    return (
      <Badge variant="outline" className="border-success/40 text-success">
        Guardada en la web{apiKey.in_env && " · sustituye a la del .env"}
      </Badge>
    );
  }
  if (apiKey.source === "env") {
    return (
      <Badge variant="outline" className="border-info/40 text-info">
        Desde el .env
      </Badge>
    );
  }
  return (
    <Badge variant="outline" className="text-muted-foreground">
      Sin clave
    </Badge>
  );
}

function ToolCard({
  tool,
  vpsConfigured,
  onShowVps,
  onShowLegit,
  onSaved,
  inactivityDays,
  directEgress,
}: {
  tool: ToolRead;
  vpsConfigured: boolean;
  onShowVps: () => void;
  onShowLegit: () => void;
  onSaved: (tool: ToolRead) => void;
  /** Medida de seguridad de las periódicas (Configuración → General). */
  inactivityDays: number | undefined;
  /** Si la configuración general permite salir por la IP del servidor. */
  directEgress: boolean;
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
    ua_rotation: tool.config.ua_rotation,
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
          {tool.criteria.length > 0 && (
            <details className="group rounded-md border px-3 py-2 text-sm">
              <summary className="cursor-pointer font-medium select-none">Criterios</summary>
              <ul className="mt-2 grid list-disc gap-1.5 pl-5 text-muted-foreground">
                {tool.criteria.map((c) => (
                  <li key={c}>{c}</li>
                ))}
              </ul>
            </details>
          )}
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
                  cerrar el activo o tras {inactivityText(inactivityDays)}). El disparador más reciente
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
              {!form.use_vps && !directEgress && (
                <p className="text-xs text-destructive">
                  La salida por la IP del servidor está desactivada en Configuración → General:
                  mientras no salga por el VPS, esta herramienta no se ejecutará (ni a mano ni
                  sola).
                </p>
              )}
              {!form.use_vps && directEgress && (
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

          {tool.needs_user_agents && (
            <div className="grid gap-2">
              <h3 className="text-sm font-medium">User agents</h3>
              <label className="flex items-start gap-3 text-sm">
                <Switch
                  checked={form.ua_rotation}
                  onCheckedChange={(v) => set("ua_rotation", v)}
                  aria-label="Rotar el user agent"
                />
                <span className="grid gap-0.5">
                  <span className="flex items-center gap-1.5 font-medium">
                    <Users className="size-3.5" /> Rotar el user agent
                  </span>
                  <span className="text-xs text-muted-foreground">
                    {UA_ROTATION_HELP[tool.key] ?? UA_ROTATION_HELP.default} Vale para los
                    disparadores y las periódicas; al ejecutarla a mano es la opción por defecto,
                    que el analista puede cambiar. Los user agents se eligen en{" "}
                    <Link
                      to={settingsPath("general")}
                      className="font-medium text-primary hover:underline"
                    >
                      Configuración → General
                    </Link>
                    .
                  </span>
                  {!form.ua_rotation && (
                    <span className="text-xs text-warning">
                      Solo con el principal: no detectará contenido que se enseñe solo a móviles
                      o que se esconda a otros navegadores.
                    </span>
                  )}
                </span>
              </label>
            </div>
          )}

          {tool.needs_wordlist && <WordlistSection toolKey={tool.key} noun={tool.wordlist_noun} />}

          {tool.api_keys.length > 0 && <ApiKeysSection tool={tool} onSaved={onSaved} />}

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
