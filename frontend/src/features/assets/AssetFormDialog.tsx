import { useId, useState, type FormEvent } from "react";
import { Loader2 } from "lucide-react";

import { Button } from "@/components/ui/button";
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
import { Textarea } from "@/components/ui/textarea";
import { fromUtcInput, toUtcInput } from "@/lib/utils";
import { assetsApi } from "@/services/assets";
import type { AssetCreate, AssetNature, AssetRead, AssetStatus, AssetType } from "@/types/assets";
import type { ClientRead } from "@/types/clients";

import { ASSET_NATURES, ASSET_NATURE_META } from "./assetNatures";
import { ASSET_STATUSES, ASSET_STATUS_META } from "./assetStatuses";
import { ASSET_TYPES, ASSET_TYPE_META } from "./assetTypes";

/** Valor del Select para "sin cliente" (Radix no admite value=""). */
const NO_CLIENT = "none";
/** Valor del Select para naturaleza sin determinar. */
const NO_NATURE = "unknown";

interface AssetFormDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** Activo a editar; `null` para alta. */
  asset: AssetRead | null;
  clients: ClientRead[];
  /** Cliente preseleccionado en el alta. */
  defaultClientId: string | null;
  onSaved: () => void;
}

/** Monta el formulario de nuevo en cada apertura para partir de un estado limpio. */
export function AssetFormDialog({ open, onOpenChange, ...props }: AssetFormDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-xl">
        {open && <AssetForm {...props} onClose={() => onOpenChange(false)} />}
      </DialogContent>
    </Dialog>
  );
}

type AssetFormProps = Omit<AssetFormDialogProps, "open" | "onOpenChange"> & {
  onClose: () => void;
};

function AssetForm({ asset, clients, defaultClientId, onSaved, onClose }: AssetFormProps) {
  const id = useId();
  const [form, setForm] = useState<AssetCreate>(() => ({
    type: asset?.type ?? "domain",
    value: asset?.value ?? "",
    platform: asset?.platform ?? null,
    client_id: asset ? (asset.client?.id ?? null) : defaultClientId,
    notes: asset?.notes ?? null,
    status: asset?.status ?? "detected",
    detected_at: asset?.detected_at ?? null,
    whois_created_at: asset?.whois_created_at ?? null,
    registrar: asset?.registrar ?? null,
    nature: asset?.nature ?? null,
  }));
  const [statusNote, setStatusNote] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const meta = ASSET_TYPE_META[form.type];
  const isDomain = form.type === "domain";
  const statusChanged = asset !== null && form.status !== asset.status;
  const set = <K extends keyof AssetCreate>(key: K, value: AssetCreate[K]) =>
    setForm((f) => ({ ...f, [key]: value }));

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    const data: AssetCreate = {
      ...form,
      platform: meta.platforms ? form.platform : null,
      whois_created_at: isDomain ? form.whois_created_at : null,
      registrar: isDomain ? form.registrar : null,
    };
    try {
      if (asset) {
        const { status, ...update } = data;
        await assetsApi.update(asset.id, update);
        if (statusChanged) {
          await assetsApi.changeStatus(asset.id, { status, note: statusNote.trim() || null });
        }
      } else {
        await assetsApi.create(data);
      }
      onSaved();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <form onSubmit={onSubmit} className="grid gap-4">
      <DialogHeader>
        <DialogTitle>{asset ? "Editar activo" : "Nuevo activo"}</DialogTitle>
        <DialogDescription>
          Dominios, URLs, IPs y correos se pueden pegar defanged (hxxps://ejemplo[.]com).
        </DialogDescription>
      </DialogHeader>

      <div className="grid gap-2">
        <Label htmlFor={`${id}-type`}>Tipo</Label>
        <Select value={form.type} onValueChange={(v) => set("type", v as AssetType)}>
          <SelectTrigger id={`${id}-type`} className="w-full">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {ASSET_TYPES.map((type) => {
              const Icon = ASSET_TYPE_META[type].icon;
              return (
                <SelectItem key={type} value={type}>
                  <Icon /> {ASSET_TYPE_META[type].label}
                </SelectItem>
              );
            })}
          </SelectContent>
        </Select>
      </div>

      <div className="grid gap-2">
        <Label htmlFor={`${id}-value`}>Valor</Label>
        <Input
          id={`${id}-value`}
          value={form.value}
          onChange={(e) => set("value", e.target.value)}
          placeholder={meta.placeholder}
          className="font-mono text-sm"
          autoComplete="off"
          spellCheck={false}
          required
          autoFocus
        />
      </div>

      <div className="grid gap-2">
        <Label htmlFor={`${id}-status`}>{asset ? "Estado" : "Estado inicial"}</Label>
        <Select value={form.status} onValueChange={(v) => set("status", v as AssetStatus)}>
          <SelectTrigger id={`${id}-status`} className="w-full">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {ASSET_STATUSES.map((s) => (
              <SelectItem key={s} value={s}>
                {ASSET_STATUS_META[s].label}
                <span className="text-xs text-muted-foreground">
                  · {ASSET_STATUS_META[s].description}
                </span>
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        {statusChanged && (
          <Input
            value={statusNote}
            onChange={(e) => setStatusNote(e.target.value)}
            placeholder="Nota del cambio de estado (opcional), p. ej. enviado a abuse@registrador"
            aria-label="Nota del cambio de estado"
          />
        )}
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        {meta.platforms && (
          <div className="grid gap-2">
            <Label htmlFor={`${id}-platform`}>
              Plataforma <OptionalHint />
            </Label>
            <Input
              id={`${id}-platform`}
              list={`${id}-platforms`}
              value={form.platform ?? ""}
              onChange={(e) => set("platform", e.target.value || null)}
              placeholder={meta.platforms[0] ?? "Opcional"}
              autoComplete="off"
            />
            <datalist id={`${id}-platforms`}>
              {meta.platforms.map((p) => (
                <option key={p} value={p} />
              ))}
            </datalist>
          </div>
        )}

        <div className="grid gap-2">
          <Label htmlFor={`${id}-client`}>
            Cliente <OptionalHint />
          </Label>
          <Select
            value={form.client_id ?? NO_CLIENT}
            onValueChange={(v) => set("client_id", v === NO_CLIENT ? null : v)}
          >
            <SelectTrigger id={`${id}-client`} className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={NO_CLIENT}>
                <span className="text-muted-foreground">Sin cliente</span>
              </SelectItem>
              {clients.map((c) => (
                <SelectItem key={c.id} value={c.id}>
                  {c.name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
      </div>

      <div className="grid gap-2">
        <Label htmlFor={`${id}-nature`}>
          Naturaleza <OptionalHint />
        </Label>
        <Select
          value={form.nature ?? NO_NATURE}
          onValueChange={(v) => set("nature", v === NO_NATURE ? null : (v as AssetNature))}
        >
          <SelectTrigger id={`${id}-nature`} className="w-full">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={NO_NATURE}>
              <span className="text-muted-foreground">Sin determinar</span>
            </SelectItem>
            {ASSET_NATURES.map((n) => (
              <SelectItem key={n} value={n}>
                {ASSET_NATURE_META[n].label}
                <span className="text-xs text-muted-foreground">
                  · {ASSET_NATURE_META[n].description}
                </span>
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <p className="text-xs text-muted-foreground">
          Determina el orden de las vías de takedown. Sin determinar, en dominios se deduce de la
          antigüedad WHOIS.
        </p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div className="grid gap-2">
          <Label htmlFor={`${id}-detected`}>
            Detección (UTC) <OptionalHint />
          </Label>
          <Input
            id={`${id}-detected`}
            type="datetime-local"
            value={toUtcInput(form.detected_at)}
            onChange={(e) => set("detected_at", fromUtcInput(e.target.value))}
            className="font-mono text-xs"
          />
        </div>
        {isDomain && (
          <div className="grid gap-2">
            <Label htmlFor={`${id}-whois`}>
              Creación WHOIS (UTC) <OptionalHint />
            </Label>
            <Input
              id={`${id}-whois`}
              type="datetime-local"
              value={toUtcInput(form.whois_created_at)}
              onChange={(e) => set("whois_created_at", fromUtcInput(e.target.value))}
              className="font-mono text-xs"
            />
          </div>
        )}
      </div>

      {isDomain && (
        <div className="grid gap-2">
          <Label htmlFor={`${id}-registrar`}>
            Registrador <OptionalHint />
          </Label>
          <Input
            id={`${id}-registrar`}
            value={form.registrar ?? ""}
            onChange={(e) => set("registrar", e.target.value || null)}
            placeholder="Lo rellena la herramienta WHOIS; se puede indicar a mano"
            autoComplete="off"
          />
        </div>
      )}

      <div className="grid gap-2">
        <Label htmlFor={`${id}-notes`}>
          Notas <OptionalHint />
        </Label>
        <Textarea
          id={`${id}-notes`}
          value={form.notes ?? ""}
          onChange={(e) => set("notes", e.target.value || null)}
          placeholder="Contexto, origen de la detección…"
          rows={3}
        />
      </div>

      {error && <p className="text-sm text-destructive">{error}</p>}

      <DialogFooter>
        <Button type="button" variant="ghost" onClick={onClose}>
          Cancelar
        </Button>
        <Button type="submit" disabled={submitting || !form.value.trim()}>
          {submitting && <Loader2 className="animate-spin" />}
          {asset ? "Guardar cambios" : "Registrar"}
        </Button>
      </DialogFooter>
    </form>
  );
}

/** Marca de campo opcional junto a la etiqueta, en color atenuado. */
function OptionalHint() {
  return <span className="text-xs font-normal text-muted-foreground">(opcional)</span>;
}
