import { useId, useState, type FormEvent } from "react";
import { Loader2, Plus, Trash2, X } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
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
import { Textarea } from "@/components/ui/textarea";
import { providersApi } from "@/services/providers";
import type { AssetType } from "@/types/assets";
import type {
  ProviderChannel,
  ProviderCreate,
  ProviderKind,
  ProviderMatchRules,
  ProviderRead,
} from "@/types/providers";
import type { ChannelKind } from "@/types/takedown";

import { ASSET_TYPES, ASSET_TYPE_META } from "../assets/assetTypes";
import { useAuth } from "../auth/authContext";
import {
  CHANNEL_KIND_LABELS,
  EMPTY_RULES,
  MATCH_RULE_FIELDS,
  PROVIDER_KINDS,
  PROVIDER_KIND_LABELS,
} from "./providerMeta";

interface ProviderFormDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** Proveedor a editar; `null` para alta. */
  provider: ProviderRead | null;
  /**
   * Datos con los que se abre el formulario en vez de los de `provider`: un proveedor descubierto
   * en las vías de takedown (alta) o un proveedor existente con lo descubierto ya añadido (edición).
   */
  initial?: ProviderCreate;
  onSaved: () => void;
}

export function ProviderFormDialog({ open, onOpenChange, ...props }: ProviderFormDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-2xl">
        {open && <ProviderForm {...props} onClose={() => onOpenChange(false)} />}
      </DialogContent>
    </Dialog>
  );
}

/** Reglas como texto editable: un valor por línea (o separados por comas). */
type RulesText = Record<keyof ProviderMatchRules, string>;

function rulesToText(rules: ProviderMatchRules): RulesText {
  return Object.fromEntries(
    MATCH_RULE_FIELDS.map((f) => [f.key, (rules[f.key] as (string | number)[]).join("\n")]),
  ) as RulesText;
}

/**
 * Un valor por línea o separados por comas. Salvo en los nombres de plataforma (que pueden llevar
 * espacios, p. ej. «Google Play»), también por espacios: «ns1.x.com ns2.x.com» son dos sufijos.
 */
function textToList(text: string, allowSpaces = false): string[] {
  return text
    .split(allowSpaces ? /[\n,]/ : /[\n,\s]/)
    .map((v) => v.trim())
    .filter(Boolean);
}

function ProviderForm({
  provider,
  initial,
  onSaved,
  onClose,
}: Omit<ProviderFormDialogProps, "open" | "onOpenChange"> & { onClose: () => void }) {
  const id = useId();
  const start = initial ?? provider;
  const [name, setName] = useState(start?.name ?? "");
  const [active, setActive] = useState(start?.active ?? true);
  const [kinds, setKinds] = useState<ProviderKind[]>(start?.kinds ?? []);
  const [assetTypes, setAssetTypes] = useState<AssetType[]>(start?.asset_types ?? []);
  const [rules, setRules] = useState<RulesText>(() =>
    rulesToText(start?.match_rules ?? EMPTY_RULES),
  );
  const [channels, setChannels] = useState<ProviderChannel[]>(start?.channels ?? []);
  const [notes, setNotes] = useState(start?.notes ?? "");
  const [submitting, setSubmitting] = useState(false);
  const { can } = useAuth();
  const canWrite = can("provider.write");
  const [error, setError] = useState<string | null>(null);

  function toggle<T>(list: T[], value: T, checked: boolean): T[] {
    return checked ? [...list, value] : list.filter((v) => v !== value);
  }

  function updateChannel(i: number, patch: Partial<ProviderChannel>) {
    setChannels((cs) => cs.map((c, j) => (j === i ? { ...c, ...patch } : c)));
  }

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    const asns = textToList(rules.asns).map((v) => Number(v.replace(/^as/i, "")));
    if (asns.some((n) => !Number.isInteger(n) || n <= 0)) {
      setError("Los ASN deben ser números (p. ej. 13335 o AS13335).");
      setSubmitting(false);
      return;
    }
    const data: ProviderCreate = {
      name,
      active,
      kinds,
      asset_types: assetTypes,
      match_rules: {
        iana_ids: textToList(rules.iana_ids),
        asns,
        ns_suffixes: textToList(rules.ns_suffixes),
        mx_suffixes: textToList(rules.mx_suffixes),
        host_suffixes: textToList(rules.host_suffixes),
        platforms: textToList(rules.platforms, true),
        tlds: textToList(rules.tlds),
      },
      channels: channels.filter((c) => c.value.trim()),
      notes: notes.trim() || null,
    };
    try {
      if (provider) await providersApi.update(provider.id, data);
      else await providersApi.create(data);
      onSaved();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSubmitting(false);
    }
  }

  async function onDelete() {
    if (!provider || !window.confirm(`¿Eliminar el proveedor «${provider.name}» del catálogo?`)) {
      return;
    }
    try {
      await providersApi.delete(provider.id);
      onSaved();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  return (
    <form onSubmit={onSubmit} className="grid gap-5">
      <DialogHeader>
        <DialogTitle>
          {!canWrite ? "Proveedor" : provider ? "Editar proveedor" : "Nuevo proveedor"}
        </DialogTitle>
        <DialogDescription>
          {initial && provider
            ? "Se han añadido el tipo, las reglas y los canales descubiertos en el activo: revisa y guarda."
            : initial
              ? "Rellenado con lo descubierto en el activo: revisa el nombre, completa los canales y guárdalo para que se reconozca en adelante."
              : "Las reglas sirven para reconocerlo en los activos; sus canales se proponen en las vías de takedown."}
        </DialogDescription>
      </DialogHeader>

      {/* Sin permiso para editar el catálogo (lector), la ficha se ve pero no se cambia. */}
      <fieldset disabled={!canWrite} className="grid min-w-0 gap-5">
        <div className="flex items-end gap-4">
          <div className="grid flex-1 gap-2">
            <Label htmlFor={`${id}-name`}>Nombre</Label>
            <Input
              id={`${id}-name`}
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
              autoFocus
            />
          </div>
          <label className="flex h-9 items-center gap-2 text-sm">
            <Switch checked={active} onCheckedChange={setActive} />
            {active ? "Activo" : "Inactivo"}
          </label>
        </div>

        <fieldset className="grid gap-2">
          <legend className="mb-2 text-sm font-medium">Tipo de proveedor</legend>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            {PROVIDER_KINDS.map((k) => (
              <label key={k} className="flex items-center gap-2 text-sm">
                <Checkbox
                  checked={kinds.includes(k)}
                  onCheckedChange={(v) => setKinds((ks) => toggle(ks, k, v === true))}
                />
                {PROVIDER_KIND_LABELS[k]}
              </label>
            ))}
          </div>
        </fieldset>

        <fieldset className="grid gap-2">
          <legend className="mb-1 text-sm font-medium">Tipos de activo</legend>
          <p className="text-xs text-muted-foreground">Sin marcar ninguno, aplica a todos.</p>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
            {ASSET_TYPES.map((t) => (
              <label key={t} className="flex items-center gap-2 text-sm">
                <Checkbox
                  checked={assetTypes.includes(t)}
                  onCheckedChange={(v) => setAssetTypes((ts) => toggle(ts, t, v === true))}
                />
                {ASSET_TYPE_META[t].label}
              </label>
            ))}
          </div>
        </fieldset>

        <fieldset className="grid gap-3">
          <legend className="mb-1 text-sm font-medium">Cómo reconocerlo</legend>
          <p className="text-xs text-muted-foreground">Un valor por línea.</p>
          <div className="grid gap-3 sm:grid-cols-2">
            {MATCH_RULE_FIELDS.map((f) => (
              <div key={f.key} className="grid content-start gap-1.5">
                <Label htmlFor={`${id}-${f.key}`} className="text-xs">
                  {f.label}
                </Label>
                <Textarea
                  id={`${id}-${f.key}`}
                  value={rules[f.key]}
                  onChange={(e) => setRules((r) => ({ ...r, [f.key]: e.target.value }))}
                  placeholder={f.placeholder}
                  rows={2}
                  className="min-h-0 font-mono text-xs"
                />
                <p className="text-[11px] text-muted-foreground">{f.help}</p>
              </div>
            ))}
          </div>
        </fieldset>

        <fieldset className="grid gap-2">
          <legend className="mb-1 text-sm font-medium">Canales de takedown</legend>
          {channels.length === 0 && (
            <p className="text-xs text-muted-foreground">
              Sin canales: las vías usarán los contactos de abuso obtenidos por RDAP.
            </p>
          )}
          {channels.map((c, i) => (
            <div
              key={i}
              className="grid gap-2 rounded-md border p-2 sm:grid-cols-[130px_1fr_1fr_auto_auto]"
            >
              <Select
                value={c.kind}
                onValueChange={(v) => updateChannel(i, { kind: v as ChannelKind })}
              >
                <SelectTrigger className="w-full" aria-label="Tipo de canal">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {(Object.keys(CHANNEL_KIND_LABELS) as ChannelKind[]).map((k) => (
                    <SelectItem key={k} value={k}>
                      {CHANNEL_KIND_LABELS[k]}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <Input
                value={c.value}
                onChange={(e) => updateChannel(i, { value: e.target.value })}
                placeholder={
                  c.kind === "email"
                    ? "abuse@proveedor.com"
                    : c.kind === "phone"
                      ? "+34…"
                      : "https://…"
                }
                aria-label="Valor del canal"
                className="font-mono text-xs"
              />
              <Input
                value={c.label}
                onChange={(e) => updateChannel(i, { label: e.target.value })}
                placeholder="Etiqueta (opcional)"
                aria-label="Etiqueta del canal"
              />
              <label className="flex items-center gap-1.5 text-xs whitespace-nowrap">
                <Checkbox
                  checked={c.preferred}
                  onCheckedChange={(v) => updateChannel(i, { preferred: v === true })}
                />
                Preferido
              </label>
              <Button
                type="button"
                variant="ghost"
                size="icon"
                className="size-9"
                onClick={() => setChannels((cs) => cs.filter((_, j) => j !== i))}
                aria-label="Quitar canal"
              >
                <X />
              </Button>
            </div>
          ))}
          <Button
            type="button"
            variant="outline"
            size="sm"
            className="w-fit"
            onClick={() =>
              setChannels((cs) => [...cs, { kind: "form", value: "", label: "", preferred: false }])
            }
          >
            <Plus /> Añadir canal
          </Button>
        </fieldset>

        <div className="grid gap-2">
          <Label htmlFor={`${id}-notes`}>Notas</Label>
          <Textarea
            id={`${id}-notes`}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="Requisitos (evidencias, idioma…), tiempos de respuesta, cómo actúa…"
            rows={3}
          />
        </div>
      </fieldset>

      {error && <p className="text-sm text-destructive">{error}</p>}

      <DialogFooter className="sm:justify-between">
        {provider && can("provider.delete") ? (
          <Button
            type="button"
            variant="ghost"
            className="hover:text-destructive"
            onClick={() => void onDelete()}
          >
            <Trash2 /> Eliminar
          </Button>
        ) : (
          <span />
        )}
        <div className="flex gap-2">
          <Button type="button" variant="ghost" onClick={onClose}>
            {canWrite ? "Cancelar" : "Cerrar"}
          </Button>
          {canWrite && (
            <Button type="submit" disabled={submitting || !name.trim() || kinds.length === 0}>
              {submitting && <Loader2 className="animate-spin" />}
              {provider ? "Guardar cambios" : "Crear proveedor"}
            </Button>
          )}
        </div>
      </DialogFooter>
    </form>
  );
}
