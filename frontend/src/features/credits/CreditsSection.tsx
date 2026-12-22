import { useEffect, useState } from "react";
import { Check, Loader2, Pencil, Plus, X } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { cn, formatUtcDate, fromUtcInput, toUtcInput } from "@/lib/utils";
import { creditsApi } from "@/services/credits";
import type { ClientCreditRow, CreditOverview } from "@/types/credits";

import { CreditCounter } from "./CreditCounter";
import { CreditPlanFields } from "./CreditPlanFields";
import {
  amountValid,
  draftFromPlan,
  EMPTY_PLAN,
  planFromDraft,
  type PlanDraft,
} from "./creditPlan";
import { planLabel } from "./creditMeta";

const errorText = (err: unknown) => (err instanceof Error ? err.message : String(err));

/**
 * Configuración → Créditos (solo admins). Activa los créditos por cliente, guarda la
 * configuración general (que se aplica a todos o a los que no tienen, y opcionalmente a los
 * nuevos) y permite ajustar cada cliente. Un crédito = un activo del cliente dado de alta, salvo
 * los marcados «No consume crédito». Sin créditos solo se avisa. `onChange`: algo cambió (para
 * recargar los clientes de la barra lateral).
 */
export function CreditsSection({ onChange }: { onChange?: () => void }) {
  const [data, setDataState] = useState<CreditOverview | null>(null);
  function setData(next: CreditOverview) {
    setDataState(next);
    onChange?.();
  }
  const [loadError, setLoadError] = useState<string | null>(null);

  useEffect(() => {
    creditsApi
      .get()
      .then(setDataState)
      .catch((err: unknown) => setLoadError(errorText(err)));
  }, []);

  if (loadError) return <p className="text-sm text-destructive">{loadError}</p>;
  if (!data) return <Loader2 className="size-5 animate-spin text-muted-foreground" />;

  return (
    <div className="grid gap-4">
      <EnabledCard data={data} onChange={setData} />
      <DefaultsCard data={data} onChange={setData} />
      <ClientsCard data={data} onChange={setData} />
    </div>
  );
}

function EnabledCard({
  data,
  onChange,
}: {
  data: CreditOverview;
  onChange: (d: CreditOverview) => void;
}) {
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function toggle(enabled: boolean) {
    setSaving(true);
    setError(null);
    try {
      onChange(await creditsApi.saveSettings({ enabled }));
    } catch (err) {
      setError(errorText(err));
    } finally {
      setSaving(false);
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">Clientes con créditos</CardTitle>
        <CardDescription>
          Cada activo que se da de alta para un cliente con créditos consume uno. Un analista puede
          marcar un activo como «No consume crédito» en su detalle si, tras analizarlo, no debe
          contar. Sin créditos se avisa en rojo, pero los activos se registran igual.
        </CardDescription>
      </CardHeader>
      <CardContent className="grid gap-2">
        <label className="flex items-start gap-3 text-sm">
          <Switch
            checked={data.enabled}
            disabled={saving}
            onCheckedChange={(v) => void toggle(v)}
            aria-label="Activar los créditos por cliente"
          />
          <span className="grid gap-0.5">
            <span className="font-medium">Activar los créditos por cliente</span>
            <span className="text-xs text-muted-foreground">
              Activado, todos los usuarios ven junto a cada cliente con créditos cuántos ha
              consumido y cuántos le quedan. Desactivado, no se muestran, pero la configuración de
              cada cliente se conserva y se puede preparar aquí.
            </span>
          </span>
        </label>
        {error && <p className="text-sm text-destructive">{error}</p>}
      </CardContent>
    </Card>
  );
}

function DefaultsCard({
  data,
  onChange,
}: {
  data: CreditOverview;
  onChange: (d: CreditOverview) => void;
}) {
  const initial = () => (data.defaults ? draftFromPlan(data.defaults) : EMPTY_PLAN);
  const [draft, setDraft] = useState<PlanDraft>(initial);
  const [applyToNew, setApplyToNew] = useState(data.defaults?.apply_to_new ?? false);
  const [busy, setBusy] = useState<"save" | "all" | "missing" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);

  const saved = data.defaults;
  const dirty =
    !saved ||
    JSON.stringify({ ...planFromDraft(draft), apply_to_new: applyToNew }) !==
      JSON.stringify({
        mode: saved.mode,
        amount: saved.amount,
        period: saved.period,
        carry_over: saved.carry_over,
        apply_to_new: saved.apply_to_new,
      });
  const valid = amountValid(draft);
  const missing = data.clients.filter((c) => !c.credits).length;

  async function run(kind: "save" | "all" | "missing") {
    if (
      kind === "all" &&
      !window.confirm(
        "Se aplicará la configuración general a todos los clientes y se sustituirá lo que tenga cada uno. ¿Continuar?",
      )
    ) {
      return;
    }
    setBusy(kind);
    setError(null);
    setDone(null);
    try {
      if (kind === "save") {
        onChange(
          await creditsApi.saveSettings({
            enabled: data.enabled,
            defaults: { ...planFromDraft(draft), apply_to_new: applyToNew },
          }),
        );
        setDone("Guardada");
      } else {
        onChange(await creditsApi.applyDefaults(kind === "missing"));
        setDone(kind === "all" ? "Aplicada a todos los clientes" : "Aplicada a los clientes sin créditos");
      }
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(null);
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">Configuración general</CardTitle>
        <CardDescription>
          La misma configuración para todos los clientes. Después se puede ajustar cada uno abajo.
        </CardDescription>
      </CardHeader>
      <CardContent className="grid gap-4">
        <CreditPlanFields
          value={draft}
          onChange={(v) => {
            setDraft(v);
            setDone(null);
          }}
        />
        <label className="flex items-start gap-2 text-sm">
          <Checkbox
            checked={applyToNew}
            onCheckedChange={(v) => {
              setApplyToNew(v === true);
              setDone(null);
            }}
            className="mt-0.5"
          />
          <span className="grid gap-0.5">
            <span>Aplicarla también a los clientes nuevos</span>
            <span className="text-xs text-muted-foreground">
              Con los créditos activados, cada cliente que se dé de alta empieza con esta
              configuración.
            </span>
          </span>
        </label>
        <div className="flex flex-wrap items-center gap-2">
          <Button type="button" disabled={!dirty || !valid || busy !== null} onClick={() => void run("save")}>
            {busy === "save" && <Loader2 className="animate-spin" />}
            Guardar
          </Button>
          <Button
            type="button"
            variant="outline"
            disabled={dirty || busy !== null || data.clients.length === 0}
            onClick={() => void run("all")}
            title={dirty ? "Guarda antes la configuración general" : undefined}
          >
            {busy === "all" && <Loader2 className="animate-spin" />}
            Aplicar a todos los clientes
          </Button>
          <Button
            type="button"
            variant="outline"
            disabled={dirty || busy !== null || missing === 0}
            onClick={() => void run("missing")}
            title={dirty ? "Guarda antes la configuración general" : undefined}
          >
            {busy === "missing" && <Loader2 className="animate-spin" />}
            Aplicar a los que no tienen ({missing})
          </Button>
          {done && (
            <span className="flex items-center gap-1 text-sm text-success">
              <Check className="size-4" /> {done}
            </span>
          )}
        </div>
        {error && <p className="text-sm text-destructive">{error}</p>}
      </CardContent>
    </Card>
  );
}

function ClientsCard({
  data,
  onChange,
}: {
  data: CreditOverview;
  onChange: (d: CreditOverview) => void;
}) {
  const [editing, setEditing] = useState<string | null>(null);

  function replace(row: ClientCreditRow) {
    onChange({
      ...data,
      clients: data.clients.map((c) => (c.client_id === row.client_id ? row : c)),
    });
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">Por cliente</CardTitle>
        <CardDescription>
          Créditos de cada cliente y su consumo. Lo que se cambie aquí solo afecta a ese cliente.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {data.clients.length === 0 ? (
          <p className="text-sm text-muted-foreground">Aún no hay clientes.</p>
        ) : (
          <ul className="divide-y rounded-md border">
            {data.clients.map((row) => (
              <ClientRow
                key={row.client_id}
                row={row}
                editing={editing === row.client_id}
                onEdit={(on) => setEditing(on ? row.client_id : null)}
                onChange={replace}
              />
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}

function ClientRow({
  row,
  editing,
  onEdit,
  onChange,
}: {
  row: ClientCreditRow;
  editing: boolean;
  onEdit: (on: boolean) => void;
  onChange: (row: ClientCreditRow) => void;
}) {
  const c = row.credits;
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function remove() {
    if (!window.confirm(`¿Quitar los créditos de «${row.name}»? Sus activos no cambian.`)) return;
    setBusy(true);
    setError(null);
    try {
      await creditsApi.removeClient(row.client_id);
      onChange({ ...row, credits: null });
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <li className="grid gap-3 px-3 py-2.5">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
        <span className="min-w-40 font-medium">{row.name}</span>
        {c ? (
          <>
            <span className="text-sm">{planLabel(c)}</span>
            <CreditCounter credits={c} className="text-sm" />
            <span className="text-xs text-muted-foreground">
              {c.mode === "periodic" && c.period_end
                ? `Se renuevan el ${formatUtcDate(c.period_end)}`
                : `Desde el ${formatUtcDate(c.starts_at)}`}
            </span>
          </>
        ) : (
          <span className="text-sm text-muted-foreground">Sin créditos</span>
        )}
        {!editing && (
          <span className="ml-auto flex gap-1">
            <Button type="button" variant="ghost" size="sm" onClick={() => onEdit(true)}>
              {c ? <Pencil /> : <Plus />}
              {c ? "Editar" : "Dar créditos"}
            </Button>
            {c && (
              <Button
                type="button"
                variant="ghost"
                size="sm"
                disabled={busy}
                onClick={() => void remove()}
                aria-label={`Quitar los créditos de ${row.name}`}
              >
                <X />
                Quitar
              </Button>
            )}
          </span>
        )}
      </div>
      {error && <p className="text-sm text-destructive">{error}</p>}
      {editing && (
        <ClientEditor
          row={row}
          onCancel={() => onEdit(false)}
          onSaved={(credits) => {
            onChange({ ...row, credits });
            onEdit(false);
          }}
        />
      )}
    </li>
  );
}

function ClientEditor({
  row,
  onCancel,
  onSaved,
}: {
  row: ClientCreditRow;
  onCancel: () => void;
  onSaved: (credits: NonNullable<ClientCreditRow["credits"]>) => void;
}) {
  const c = row.credits;
  const [draft, setDraft] = useState<PlanDraft>(() => (c ? draftFromPlan(c) : EMPTY_PLAN));
  // «Contar desde» en UTC; vacío al dar créditos = desde ahora.
  const [since, setSinceValue] = useState(() => toUtcInput(c?.starts_at ?? null));
  // Se comprueba al cambiarla (no al pintar): no puede estar en el futuro.
  const [future, setFuture] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const original = c ? toUtcInput(c.starts_at) : "";
  function setSince(value: string) {
    setSinceValue(value);
    setFuture(value !== "" && new Date(`${value}:00Z`).getTime() > Date.now());
  }

  async function save() {
    setSaving(true);
    setError(null);
    try {
      onSaved(
        await creditsApi.setClient(row.client_id, {
          ...planFromDraft(draft),
          // Sin cambiarla, el backend la conserva (o cuenta desde ahora si cambia el plan).
          starts_at: since !== original ? fromUtcInput(since) : undefined,
        }),
      );
    } catch (err) {
      setError(errorText(err));
      setSaving(false);
    }
  }

  return (
    <div className="grid gap-3 rounded-md border bg-muted/30 p-3">
      <CreditPlanFields value={draft} onChange={setDraft} />
      <div className="grid gap-1.5">
        <Label htmlFor={`since-${row.client_id}`}>Contar activos desde (UTC)</Label>
        <div className="flex flex-wrap items-center gap-2">
          <Input
            id={`since-${row.client_id}`}
            type="datetime-local"
            value={since}
            onChange={(e) => setSince(e.target.value)}
            aria-invalid={future}
            className="w-56 font-mono"
          />
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => setSince(toUtcInput(new Date().toISOString()))}
          >
            Desde ahora
          </Button>
        </div>
        <p className={cn("text-xs", future ? "text-destructive" : "text-muted-foreground")}>
          {future
            ? "No puede estar en el futuro."
            : "Solo cuentan los activos dados de alta desde esta fecha. Si no la cambias, se conserva; si cambia el tipo, el periodo o la acumulación, empieza a contar desde ahora."}
        </p>
      </div>
      {error && <p className="text-sm text-destructive">{error}</p>}
      <div className="flex gap-2">
        <Button
          type="button"
          size="sm"
          disabled={saving || !amountValid(draft) || future}
          onClick={() => void save()}
        >
          {saving && <Loader2 className="animate-spin" />}
          Guardar
        </Button>
        <Button type="button" size="sm" variant="ghost" onClick={onCancel}>
          Cancelar
        </Button>
      </div>
    </div>
  );
}
