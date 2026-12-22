import { useContext, useId, useState, type FormEvent } from "react";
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
import type { AssetCreate, AssetNature, AssetStatus, AssetType } from "@/types/assets";
import type { ClientRead } from "@/types/clients";

import { useAuth } from "../auth/authContext";
import { DirectEgressContext } from "../tools/directEgress";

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
  clients: ClientRead[];
  /** Cliente preseleccionado en el alta. */
  defaultClientId: string | null;
  onSaved: () => void;
}

/**
 * Alta de un activo. Tras el alta no se edita: el estado, el cliente, la naturaleza y las notas se
 * cambian desde su detalle, y el resto de propiedades las rellenan las herramientas.
 * Monta el formulario de nuevo en cada apertura para partir de un estado limpio.
 */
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

function AssetForm({ clients, defaultClientId, onSaved, onClose }: AssetFormProps) {
  const id = useId();
  const [form, setForm] = useState<AssetCreate>(() => ({
    type: "domain",
    value: "",
    platform: null,
    client_id: defaultClientId,
    notes: null,
    status: "detected",
    detected_at: null,
    whois_created_at: null,
    registrar: null,
    nature: null,
  }));
  const [submitting, setSubmitting] = useState(false);
  const { seesUnassigned } = useAuth();
  const [error, setError] = useState<string | null>(null);

  const egress = useContext(DirectEgressContext);
  const meta = ASSET_TYPE_META[form.type];
  const isDomain = form.type === "domain";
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
      // Pregunta antes si el alta lanzaría herramientas por la IP del servidor; null = cancelado.
      if (!(await egress.createAsset(data))) return;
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
        <DialogTitle>Nuevo activo</DialogTitle>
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
        <Label htmlFor={`${id}-status`}>Estado inicial</Label>
        <Select value={form.status} onValueChange={(v) => set("status", v as AssetStatus)}>
          <SelectTrigger id={`${id}-status`} className="w-full">
            <SelectValue>{ASSET_STATUS_META[form.status].label}</SelectValue>
          </SelectTrigger>
          <SelectContent>
            {ASSET_STATUSES.map((s) => (
              <SelectItem key={s} value={s} description={ASSET_STATUS_META[s].description}>
                {ASSET_STATUS_META[s].label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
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
              {seesUnassigned && (
                <SelectItem value={NO_CLIENT}>
                  <span className="text-muted-foreground">Sin cliente</span>
                </SelectItem>
              )}
              {clients.map((c) => (
                <SelectItem key={c.id} value={c.id}>
                  {c.name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          {/* Sin créditos solo se avisa: el activo se registra igual. */}
          {(clients.find((c) => c.id === form.client_id)?.credits?.remaining ?? 1) <= 0 && (
            <p className="text-xs text-destructive">
              No le quedan créditos: el activo se registrará igual.
            </p>
          )}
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
            <SelectValue>
              {form.nature ? (
                ASSET_NATURE_META[form.nature].label
              ) : (
                <span className="text-muted-foreground">Sin determinar</span>
              )}
            </SelectValue>
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={NO_NATURE}>
              <span className="text-muted-foreground">Sin determinar</span>
            </SelectItem>
            {ASSET_NATURES.map((n) => (
              <SelectItem key={n} value={n} description={ASSET_NATURE_META[n].description}>
                {ASSET_NATURE_META[n].label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <p className="text-xs text-muted-foreground">
          Determina el orden de las vías de takedown. Nunca se deduce: sin determinar, se propone
          primero el registrador y justo detrás el hosting o CDN.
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
        <Button
          type="submit"
          disabled={submitting || !form.value.trim() || (!form.client_id && !seesUnassigned)}
        >
          {submitting && <Loader2 className="animate-spin" />}
          Registrar
        </Button>
      </DialogFooter>
    </form>
  );
}

/** Marca de campo opcional junto a la etiqueta, en color atenuado. */
function OptionalHint() {
  return <span className="text-xs font-normal text-muted-foreground">(opcional)</span>;
}
