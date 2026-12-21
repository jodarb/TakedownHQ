import { useEffect, useId, useState, type FormEvent } from "react";
import {
  AlertTriangle,
  ArrowDown,
  ArrowRight,
  ArrowUp,
  Loader2,
  Pencil,
  Plus,
  Trash2,
  Workflow,
  X,
} from "lucide-react";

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
import { cn } from "@/lib/utils";
import { lifecycleApi } from "@/services/lifecycle";
import type { AssetStatus } from "@/types/assets";
import type { LifecycleRule, LifecycleRuleWrite, RuleCondition, Signal } from "@/types/lifecycle";
import type { ToolRead } from "@/types/tools";

import { ASSET_STATUS_META, ASSET_STATUSES } from "../assets/assetStatuses";
import {
  CONSECUTIVE_MAX,
  DAYS_MAX,
  EMPTY_RULE,
  MAX_CONDITIONS,
  describeRule,
  ruleError,
  ruleWarnings,
} from "./lifecycleMeta";

const message = (err: unknown) => (err instanceof Error ? err.message : String(err));

function toWrite(rule: LifecycleRule): LifecycleRuleWrite {
  return {
    name: rule.name,
    enabled: rule.enabled,
    from_statuses: rule.from_statuses,
    to_status: rule.to_status,
    action: rule.action,
    match: rule.match,
    conditions: rule.conditions,
    previous: rule.previous,
    consecutive: rule.consecutive,
    min_days_in_status: rule.min_days_in_status,
  };
}

/**
 * Reglas del ciclo de vida: qué cambios de estado se sugieren o se aplican solos. Las crea el
 * administrador; ninguna está fija en el código. Se evalúan en orden y manda la primera que se
 * cumple (ver backend/app/services/lifecycle_service.py).
 */
export function LifecycleSection({
  tools,
  readOnly,
}: {
  tools: ToolRead[] | null;
  readOnly: boolean;
}) {
  const [rules, setRules] = useState<LifecycleRule[] | null>(null);
  const [signals, setSignals] = useState<Signal[]>([]);
  const [error, setError] = useState<string | null>(null);
  /** Regla en edición: su id, «new» para una nueva o null. */
  const [editing, setEditing] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    Promise.all([lifecycleApi.rules(), lifecycleApi.signals()])
      .then(([r, s]) => {
        setRules(r);
        setSignals(s);
      })
      .catch((err: unknown) => setError(message(err)));
  }, []);

  async function run<T>(action: () => Promise<T>): Promise<T | undefined> {
    setBusy(true);
    setError(null);
    try {
      return await action();
    } catch (err) {
      setError(message(err));
      return undefined;
    } finally {
      setBusy(false);
    }
  }

  async function save(data: LifecycleRuleWrite, id: string | null) {
    const saved = await run(() =>
      id ? lifecycleApi.update(id, data) : lifecycleApi.create(data),
    );
    if (!saved) return false;
    setRules((list) =>
      id ? (list ?? []).map((r) => (r.id === id ? saved : r)) : [...(list ?? []), saved],
    );
    setEditing(null);
    return true;
  }

  async function toggle(rule: LifecycleRule, enabled: boolean) {
    await save({ ...toWrite(rule), enabled }, rule.id);
  }

  async function remove(rule: LifecycleRule) {
    const done = await run(() => lifecycleApi.remove(rule.id));
    if (done !== undefined) setRules((list) => list?.filter((r) => r.id !== rule.id) ?? null);
  }

  async function move(index: number, delta: -1 | 1) {
    if (!rules) return;
    const ids = rules.map((r) => r.id);
    const [moved] = ids.splice(index, 1);
    if (moved === undefined) return;
    ids.splice(index + delta, 0, moved);
    const updated = await run(() => lifecycleApi.reorder(ids));
    if (updated) setRules(updated);
  }

  return (
    <Card>
      <CardHeader className="flex flex-row items-start gap-3">
        <div className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-primary/15 text-primary">
          <Workflow className="size-5" />
        </div>
        <div className="grid min-w-0 flex-1 gap-1.5">
          <CardTitle>Reglas del ciclo de vida</CardTitle>
          <CardDescription>
            Qué cambios de estado se sugieren o se aplican solos a partir de las comprobaciones de
            «¿Sigue en línea?» y del tiempo que lleva un activo en su estado. Se revisan tras cada
            comprobación y cada 15 minutos (las de tiempo), en el orden de la lista: manda la
            primera que se cumple. «Sugerir» deja el aviso en el activo para que lo confirme el
            analista; «Aplicar» cambia el estado con una nota en el historial y lanza las
            herramientas del nuevo estado. Para una racha de comprobaciones solo cuentan las hechas
            desde que el activo entró en el estado.
          </CardDescription>
        </div>
        {!readOnly && (
          <Button
            type="button"
            size="sm"
            onClick={() => setEditing("new")}
            disabled={editing === "new"}
          >
            <Plus />
            Nueva regla
          </Button>
        )}
      </CardHeader>
      <CardContent className="grid gap-3">
        {error && <p className="text-sm text-destructive">{error}</p>}
        {editing === "new" && (
          <RuleEditor
            initial={EMPTY_RULE}
            signals={signals}
            tools={tools}
            busy={busy}
            onSave={(data) => save(data, null)}
            onCancel={() => setEditing(null)}
          />
        )}
        {rules === null ? (
          !error && <Loader2 className="size-4 animate-spin text-muted-foreground" />
        ) : rules.length === 0 && editing !== "new" ? (
          <p className="rounded-md border border-dashed px-3 py-6 text-center text-sm text-muted-foreground">
            No hay reglas: ningún cambio de estado se sugiere ni se aplica solo.
          </p>
        ) : (
          <ol className="grid gap-3">
            {rules.map((rule, index) =>
              editing === rule.id ? (
                <li key={rule.id}>
                  <RuleEditor
                    initial={toWrite(rule)}
                    signals={signals}
                    tools={tools}
                    busy={busy}
                    onSave={(data) => save(data, rule.id)}
                    onCancel={() => setEditing(null)}
                  />
                </li>
              ) : (
                <RuleItem
                  key={rule.id}
                  rule={rule}
                  index={index}
                  last={index === rules.length - 1}
                  signals={signals}
                  tools={tools}
                  readOnly={readOnly}
                  busy={busy}
                  onEdit={() => setEditing(rule.id)}
                  onToggle={(v) => void toggle(rule, v)}
                  onRemove={() => void remove(rule)}
                  onMove={(delta) => void move(index, delta)}
                />
              ),
            )}
          </ol>
        )}
      </CardContent>
    </Card>
  );
}

function StatusChip({ status }: { status: AssetStatus }) {
  const meta = ASSET_STATUS_META[status];
  return (
    <span className={cn("rounded-sm px-1.5 py-0.5 text-xs font-medium", meta.className)}>
      {meta.label}
    </span>
  );
}

function RuleItem({
  rule,
  index,
  last,
  signals,
  tools,
  readOnly,
  busy,
  onEdit,
  onToggle,
  onRemove,
  onMove,
}: {
  rule: LifecycleRule;
  index: number;
  last: boolean;
  signals: Signal[];
  tools: ToolRead[] | null;
  readOnly: boolean;
  busy: boolean;
  onEdit: () => void;
  onToggle: (enabled: boolean) => void;
  onRemove: () => void;
  onMove: (delta: -1 | 1) => void;
}) {
  const [confirming, setConfirming] = useState(false);
  const warnings = rule.enabled ? ruleWarnings(rule, tools) : [];
  return (
    <li
      className={cn(
        "grid gap-2 rounded-md border px-3 py-2.5",
        !rule.enabled && "opacity-60",
      )}
    >
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-mono text-xs text-muted-foreground">{index + 1}.</span>
        <span className="font-medium">{rule.name}</span>
        <Badge variant={rule.action === "apply" ? "default" : "secondary"}>
          {rule.action === "apply" ? "Aplicar automáticamente" : "Sugerir"}
        </Badge>
        {!rule.enabled && <Badge variant="outline">Desactivada</Badge>}
        <div className="ml-auto flex items-center gap-1">
          {!readOnly && (
            <>
              <Button
                type="button"
                variant="ghost"
                size="icon"
                className="size-7"
                aria-label="Subir"
                title="Subir (se evalúa antes)"
                disabled={busy || index === 0}
                onClick={() => onMove(-1)}
              >
                <ArrowUp />
              </Button>
              <Button
                type="button"
                variant="ghost"
                size="icon"
                className="size-7"
                aria-label="Bajar"
                title="Bajar (se evalúa después)"
                disabled={busy || last}
                onClick={() => onMove(1)}
              >
                <ArrowDown />
              </Button>
              <Button
                type="button"
                variant="ghost"
                size="icon"
                className="size-7"
                aria-label="Editar"
                disabled={busy}
                onClick={onEdit}
              >
                <Pencil />
              </Button>
              {confirming ? (
                <span className="flex items-center gap-1 text-xs">
                  ¿Eliminar?
                  <Button
                    type="button"
                    variant="destructive"
                    size="sm"
                    className="h-7"
                    disabled={busy}
                    onClick={onRemove}
                  >
                    Eliminar
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    className="size-7"
                    aria-label="Cancelar"
                    onClick={() => setConfirming(false)}
                  >
                    <X />
                  </Button>
                </span>
              ) : (
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  className="size-7 text-muted-foreground hover:text-destructive"
                  aria-label="Eliminar"
                  disabled={busy}
                  onClick={() => setConfirming(true)}
                >
                  <Trash2 />
                </Button>
              )}
            </>
          )}
          <Switch
            checked={rule.enabled}
            onCheckedChange={onToggle}
            disabled={readOnly || busy}
            aria-label={rule.enabled ? "Desactivar la regla" : "Activar la regla"}
            className="ml-1"
          />
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-1.5 text-sm">
        {rule.from_statuses.map((s) => (
          <StatusChip key={s} status={s} />
        ))}
        <ArrowRight className="size-4 text-muted-foreground" />
        <StatusChip status={rule.to_status} />
      </div>
      <ul className="grid gap-0.5 text-sm text-muted-foreground">
        {describeRule(rule, signals).map((line) => (
          <li key={line}>{line}</li>
        ))}
      </ul>
      {warnings.map((w) => (
        <p key={w} className="flex items-start gap-1.5 text-xs text-warning">
          <AlertTriangle className="mt-0.5 size-3.5 shrink-0" />
          {w}
        </p>
      ))}
    </li>
  );
}

function RuleEditor({
  initial,
  signals,
  tools,
  busy,
  onSave,
  onCancel,
}: {
  initial: LifecycleRuleWrite;
  signals: Signal[];
  tools: ToolRead[] | null;
  busy: boolean;
  onSave: (data: LifecycleRuleWrite) => Promise<boolean>;
  onCancel: () => void;
}) {
  const id = useId();
  const [form, setForm] = useState<LifecycleRuleWrite>(initial);
  const [error, setError] = useState<string | null>(null);
  const set = <K extends keyof LifecycleRuleWrite>(key: K, value: LifecycleRuleWrite[K]) =>
    setForm((f) => ({ ...f, [key]: value }));

  function toggleFrom(status: AssetStatus, checked: boolean) {
    set(
      "from_statuses",
      checked
        ? ASSET_STATUSES.filter((s) => s === status || form.from_statuses.includes(s))
        : form.from_statuses.filter((s) => s !== status),
    );
  }

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const data = {
      ...form,
      consecutive: form.conditions.length > 0 ? form.consecutive : 1,
    };
    const invalid = ruleError(data);
    setError(invalid);
    if (!invalid) await onSave(data);
  }

  const warnings = ruleWarnings(form, tools);

  return (
    <form onSubmit={onSubmit} className="grid gap-4 rounded-md border border-primary/40 bg-primary/5 p-3">
      <div className="grid gap-1.5">
        <Label htmlFor={`${id}-name`}>Nombre</Label>
        <Input
          id={`${id}-name`}
          value={form.name}
          maxLength={100}
          onChange={(e) => set("name", e.target.value)}
          placeholder="p. ej. «Caída tras la denuncia»"
          className="max-w-sm"
        />
      </div>

      <div className="grid gap-1.5">
        <span className="text-sm font-medium">Desde</span>
        <div className="flex flex-wrap gap-x-4 gap-y-1.5">
          {ASSET_STATUSES.map((s) => (
            <label key={s} className="flex items-center gap-2 text-sm">
              <Checkbox
                checked={form.from_statuses.includes(s)}
                onCheckedChange={(v) => toggleFrom(s, v === true)}
              />
              {ASSET_STATUS_META[s].label}
            </label>
          ))}
        </div>
      </div>

      <div className="flex flex-wrap items-end gap-4">
        <div className="grid gap-1.5">
          <span className="text-sm font-medium">Pasa a</span>
          <Select value={form.to_status} onValueChange={(v) => set("to_status", v as AssetStatus)}>
            <SelectTrigger className="h-8 w-44" aria-label="Estado de destino">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {ASSET_STATUSES.map((s) => (
                <SelectItem key={s} value={s}>
                  {ASSET_STATUS_META[s].label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <div className="grid gap-1.5">
          <span className="text-sm font-medium">Acción</span>
          <div role="radiogroup" className="flex w-fit gap-1 rounded-lg border bg-muted/30 p-1">
            {(
              [
                ["suggest", "Sugerir"],
                ["apply", "Aplicar automáticamente"],
              ] as const
            ).map(([value, label]) => (
              <button
                key={value}
                type="button"
                role="radio"
                aria-checked={form.action === value}
                onClick={() => set("action", value)}
                className={cn(
                  "rounded-md px-3 py-1 text-sm font-medium transition-colors",
                  form.action === value
                    ? "bg-background text-foreground shadow-sm"
                    : "text-muted-foreground hover:text-foreground",
                )}
              >
                {label}
              </button>
            ))}
          </div>
        </div>
      </div>

      <fieldset className="grid gap-2 rounded-md border px-3 py-2">
        <legend className="px-1 text-sm font-medium">Comprobaciones de «¿Sigue en línea?»</legend>
        {form.conditions.length > 1 && (
          <div className="flex items-center gap-2 text-sm">
            Se cumplen
            <Select value={form.match} onValueChange={(v) => set("match", v as "all" | "any")}>
              <SelectTrigger className="h-8 w-40" aria-label="Cómo se combinan">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">todas</SelectItem>
                <SelectItem value="any">cualquiera</SelectItem>
              </SelectContent>
            </Select>
          </div>
        )}
        <ConditionList
          conditions={form.conditions}
          signals={signals}
          onChange={(c) => set("conditions", c)}
          empty="Sin condiciones sobre las comprobaciones."
        />
        {form.conditions.length > 0 && (
          <>
            <label className="flex flex-wrap items-center gap-2 text-sm">
              Durante
              <Input
                type="number"
                min={1}
                max={CONSECUTIVE_MAX}
                value={form.consecutive}
                onChange={(e) => set("consecutive", Number(e.target.value) || 1)}
                className="h-8 w-20"
              />
              {form.consecutive === 1 ? "comprobación (la última)" : "comprobaciones seguidas"}
            </label>
            <div className="grid gap-1.5">
              <span className="text-sm">
                Y la comprobación anterior a {form.consecutive === 1 ? "esa" : "esas"} cumplía
                (opcional; p. ej. «Respuesta HTTP: 2xx» para «pasa de 2xx a 4xx»):
              </span>
              <ConditionList
                conditions={form.previous}
                signals={signals}
                onChange={(c) => set("previous", c)}
                empty="Sin condición sobre la comprobación anterior."
              />
            </div>
          </>
        )}
      </fieldset>

      <label className="flex flex-wrap items-center gap-2 text-sm">
        <Checkbox
          checked={form.min_days_in_status !== null}
          onCheckedChange={(v) => set("min_days_in_status", v === true ? 7 : null)}
        />
        Lleva al menos
        <Input
          type="number"
          min={1}
          max={DAYS_MAX}
          value={form.min_days_in_status ?? ""}
          disabled={form.min_days_in_status === null}
          onChange={(e) => set("min_days_in_status", Number(e.target.value) || 1)}
          className="h-8 w-20"
        />
        días en el estado
      </label>

      {warnings.map((w) => (
        <p key={w} className="flex items-start gap-1.5 text-xs text-warning">
          <AlertTriangle className="mt-0.5 size-3.5 shrink-0" />
          {w}
        </p>
      ))}
      {error && <p className="text-sm text-destructive">{error}</p>}
      <div className="flex gap-2">
        <Button type="submit" size="sm" disabled={busy}>
          {busy && <Loader2 className="animate-spin" />}
          Guardar regla
        </Button>
        <Button type="button" size="sm" variant="ghost" onClick={onCancel}>
          Cancelar
        </Button>
      </div>
    </form>
  );
}

function ConditionList({
  conditions,
  signals,
  onChange,
  empty,
}: {
  conditions: RuleCondition[];
  signals: Signal[];
  onChange: (conditions: RuleCondition[]) => void;
  empty: string;
}) {
  const update = (index: number, condition: RuleCondition) =>
    onChange(conditions.map((c, i) => (i === index ? condition : c)));
  const unused = signals.find((s) => !conditions.some((c) => c.signal === s.key)) ?? signals[0];

  return (
    <div className="grid gap-2">
      {conditions.length === 0 && <p className="text-xs text-muted-foreground">{empty}</p>}
      {conditions.map((condition, index) => (
        <ConditionRow
          key={`${condition.signal}-${index}`}
          condition={condition}
          signals={signals}
          onChange={(c) => update(index, c)}
          onRemove={() => onChange(conditions.filter((_, i) => i !== index))}
        />
      ))}
      {unused && conditions.length < MAX_CONDITIONS && (
        <Button
          type="button"
          variant="outline"
          size="sm"
          className="w-fit"
          onClick={() => onChange([...conditions, { signal: unused.key, values: [] }])}
        >
          <Plus />
          Añadir condición
        </Button>
      )}
    </div>
  );
}

function ConditionRow({
  condition,
  signals,
  onChange,
  onRemove,
}: {
  condition: RuleCondition;
  signals: Signal[];
  onChange: (condition: RuleCondition) => void;
  onRemove: () => void;
}) {
  const signal = signals.find((s) => s.key === condition.signal);
  const [codes, setCodes] = useState(condition.values.join(", "));

  function toggle(value: string) {
    onChange({
      ...condition,
      values: condition.values.includes(value)
        ? condition.values.filter((v) => v !== value)
        : [...condition.values, value],
    });
  }

  return (
    <div className="flex flex-wrap items-center gap-2 rounded-md bg-background/60 px-2 py-1.5">
      <Select
        value={condition.signal}
        onValueChange={(key) => {
          setCodes("");
          onChange({ signal: key, values: [] });
        }}
      >
        <SelectTrigger className="h-8 w-60" aria-label="Señal">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {signals.map((s) => (
            <SelectItem key={s.key} value={s.key}>
              {s.label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      <span className="text-sm text-muted-foreground">es</span>
      {signal && signal.values.length === 0 ? (
        <Input
          value={codes}
          onChange={(e) => {
            setCodes(e.target.value);
            onChange({
              ...condition,
              values: e.target.value
                .split(/[\s,;]+/)
                .map((v) => v.trim())
                .filter(Boolean),
            });
          }}
          placeholder="404, 410"
          aria-label="Códigos HTTP"
          className="h-8 w-40 font-mono text-xs"
        />
      ) : (
        <div className="flex flex-wrap gap-1">
          {signal?.values.map((v) => (
            <button
              key={v.value}
              type="button"
              aria-pressed={condition.values.includes(v.value)}
              onClick={() => toggle(v.value)}
              className={cn(
                "rounded-sm border px-2 py-0.5 text-xs transition-colors",
                condition.values.includes(v.value)
                  ? "border-primary bg-primary/15 text-primary"
                  : "text-muted-foreground hover:text-foreground",
              )}
            >
              {v.label}
            </button>
          ))}
        </div>
      )}
      <Button
        type="button"
        variant="ghost"
        size="icon"
        className="ml-auto size-7"
        aria-label="Quitar condición"
        onClick={onRemove}
      >
        <X />
      </Button>
      {signal?.help && <p className="basis-full text-xs text-muted-foreground">{signal.help}</p>}
    </div>
  );
}
