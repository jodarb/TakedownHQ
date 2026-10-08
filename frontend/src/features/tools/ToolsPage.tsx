import { useEffect, useId, useState, type FormEvent } from "react";
import { Check, Loader2 } from "lucide-react";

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
import type { ToolConfigUpdate, ToolRead } from "@/types/tools";

import { ASSET_STATUSES, ASSET_STATUS_META } from "../assets/assetStatuses";
import { ASSET_TYPE_META } from "../assets/assetTypes";
import { fieldLabel, SCHEDULE_OPTIONS, toolIcon } from "./toolMeta";

/** Catálogo de herramientas y su configuración de disparadores. */
export function ToolsPage() {
  const [tools, setTools] = useState<ToolRead[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    toolsApi
      .list()
      .then(setTools)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)));
  }, []);

  return (
    <section className="min-h-0 min-w-0 flex-1 overflow-y-auto">
      <div className="mx-auto grid max-w-4xl gap-4 p-4 sm:p-6">
        <div>
          <h2 className="text-lg font-semibold tracking-tight">Herramientas</h2>
          <p className="text-sm text-muted-foreground">
            Se asocian a tipos de activo y se lanzan al registrar, al cambiar de estado,
            periódicamente o a mano desde el detalle del activo. Cada propiedad que modifican queda
            en el registro de cambios del activo.
          </p>
        </div>
        {error && <p className="text-sm text-destructive">{error}</p>}
        {!tools && !error && <Loader2 className="size-5 animate-spin text-muted-foreground" />}
        {tools?.map((tool) => (
          <ToolCard
            key={tool.key}
            tool={tool}
            onSaved={(updated) =>
              setTools((ts) => ts?.map((t) => (t.key === updated.key ? updated : t)) ?? null)
            }
          />
        ))}
      </div>
    </section>
  );
}

function ToolCard({ tool, onSaved }: { tool: ToolRead; onSaved: (tool: ToolRead) => void }) {
  const id = useId();
  const Icon = toolIcon(tool.key);
  const [form, setForm] = useState<ToolConfigUpdate>(() => ({
    enabled: tool.config.enabled,
    trigger_on_create: tool.config.trigger_on_create,
    trigger_statuses: tool.config.trigger_statuses,
    schedule_interval_hours: tool.config.schedule_interval_hours,
    settings: tool.config.settings,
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
          <Icon className="size-5" />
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
          <fieldset disabled={!form.enabled} className="grid gap-5 disabled:opacity-50">
            <div className="grid gap-2">
              <h3 className="text-sm font-medium">Disparadores</h3>
              <label className="flex items-center gap-2 text-sm">
                <Checkbox
                  checked={form.trigger_on_create}
                  onCheckedChange={(v) => set("trigger_on_create", v === true)}
                />
                Al registrar un activo
              </label>
            </div>

            <div className="grid gap-2">
              <h3 className="text-sm font-medium">Al cambiar a estos estados</h3>
              <div className="grid gap-2 sm:grid-cols-3">
                {ASSET_STATUSES.map((s) => (
                  <label key={s} className="flex items-center gap-2 text-sm">
                    <Checkbox
                      checked={form.trigger_statuses.includes(s)}
                      onCheckedChange={(v) => toggleStatus(s, v === true)}
                    />
                    {ASSET_STATUS_META[s].label}
                  </label>
                ))}
              </div>
            </div>

            <div className="grid gap-2 sm:max-w-64">
              <Label htmlFor={`${id}-schedule`}>Ejecución periódica</Label>
              <Select
                value={String(form.schedule_interval_hours ?? "never")}
                onValueChange={(v) =>
                  set("schedule_interval_hours", v === "never" ? null : Number(v))
                }
              >
                <SelectTrigger id={`${id}-schedule`} className="w-full">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {SCHEDULE_OPTIONS.map((o) => (
                    <SelectItem key={o.label} value={String(o.hours ?? "never")}>
                      {o.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <p className="text-xs text-muted-foreground">
                Sobre los activos aplicables que no estén descartados. La ejecución manual está
                siempre disponible en el detalle del activo.
              </p>
            </div>
          </fieldset>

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
