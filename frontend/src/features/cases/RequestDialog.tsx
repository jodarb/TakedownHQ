import { useEffect, useId, useState, type FormEvent } from "react";
import { Loader2 } from "lucide-react";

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
import { Textarea } from "@/components/ui/textarea";
import { defang, formatBytes } from "@/lib/utils";
import { assetsApi } from "@/services/assets";
import { casesApi } from "@/services/cases";
import type { TakedownCase } from "@/types/cases";
import type { Evidence } from "@/types/evidence";
import type { ChannelKind, TakedownRoute } from "@/types/takedown";

import { ROUTE_KIND_LABELS } from "./caseMeta";

const CHANNEL_LABELS: Record<ChannelKind, string> = {
  email: "Email",
  form: "Formulario web",
  web: "Web",
  phone: "Teléfono",
};
const OTHER = "other";

interface RequestDialogProps {
  /** Vía desde la que se crea la solicitud; `null` = cerrado. */
  route: TakedownRoute | null;
  assetId: string;
  assetValue: string;
  onOpenChange: (open: boolean) => void;
  onCreated: (updated: TakedownCase) => void;
}

/**
 * Nueva solicitud a una vía de takedown: canal (de los de la vía, o uno a mano), asunto, cuerpo,
 * referencia y evidencias adjuntas. Se guarda como borrador o ya enviada: el envío es manual, fuera
 * de la app. Si el activo no tiene caso, se abre.
 */
export function RequestDialog({
  route,
  assetId,
  assetValue,
  onOpenChange,
  onCreated,
}: RequestDialogProps) {
  return (
    <Dialog open={route !== null} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-2xl">
        {route && (
          <RequestForm
            key={`${route.kind}-${route.provider}`}
            route={route}
            assetId={assetId}
            assetValue={assetValue}
            onCreated={onCreated}
          />
        )}
      </DialogContent>
    </Dialog>
  );
}

function RequestForm({
  route,
  assetId,
  assetValue,
  onCreated,
}: {
  route: TakedownRoute;
  assetId: string;
  assetValue: string;
  onCreated: (updated: TakedownCase) => void;
}) {
  const id = useId();
  // Canales de reporte de la vía (sin los informativos), el preferido primero.
  const channels = route.channels
    .filter((c) => !c.informational)
    .sort((a, b) => Number(b.preferred) - Number(a.preferred));
  const [channel, setChannel] = useState(channels.length > 0 ? "0" : OTHER);
  const [otherKind, setOtherKind] = useState<ChannelKind>("email");
  const [otherValue, setOtherValue] = useState("");
  const [subject, setSubject] = useState(`Solicitud de retirada: ${defang(assetValue)}`);
  const [body, setBody] = useState("");
  const [reference, setReference] = useState("");
  const [evidence, setEvidence] = useState<Evidence[] | null>(null);
  const [attached, setAttached] = useState<Set<string>>(new Set());
  const [submitting, setSubmitting] = useState<"draft" | "sent" | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    assetsApi
      .evidence(assetId)
      .then(setEvidence)
      .catch(() => setEvidence([]));
  }, [assetId]);

  const picked = channel === OTHER ? null : channels[Number(channel)];
  const channelKind = picked?.kind ?? otherKind;
  const channelValue = (picked?.value ?? otherValue).trim();

  async function submit(status: "draft" | "sent") {
    if (!channelValue) {
      setError("Indica el canal por el que se envía");
      return;
    }
    setSubmitting(status);
    setError(null);
    try {
      const updated = await casesApi.createRequest(assetId, {
        provider_id: route.provider_id,
        route_kind: route.kind,
        provider_name: route.provider,
        route_reason: route.reason,
        channel_kind: channelKind,
        channel_value: channelValue,
        subject: subject.trim() || null,
        body: body.trim() || null,
        evidence_ids: [...attached],
        reference: reference.trim() || null,
        status,
        sent_at: null,
      });
      onCreated(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSubmitting(null);
    }
  }

  function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    void submit("draft");
  }

  return (
    <form onSubmit={onSubmit} className="grid gap-4">
      <DialogHeader>
        <DialogTitle>Nueva solicitud</DialogTitle>
        <DialogDescription>
          {ROUTE_KIND_LABELS[route.kind]}
          {route.provider && <> · {route.provider}</>}. La app no envía nada: prepara la solicitud,
          envíala por el canal elegido y márcala como enviada.
        </DialogDescription>
      </DialogHeader>

      <div className="grid gap-1.5">
        <Label htmlFor={`${id}-channel`}>Canal</Label>
        <Select value={channel} onValueChange={setChannel}>
          <SelectTrigger id={`${id}-channel`}>
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {channels.map((c, i) => (
              <SelectItem key={`${c.kind}-${c.value}`} value={String(i)}>
                {CHANNEL_LABELS[c.kind]} · {c.value}
                {c.preferred && " (preferido)"}
              </SelectItem>
            ))}
            <SelectItem value={OTHER}>Otro canal…</SelectItem>
          </SelectContent>
        </Select>
        {channel === OTHER && (
          <div className="flex gap-2">
            <Select value={otherKind} onValueChange={(v) => setOtherKind(v as ChannelKind)}>
              <SelectTrigger className="w-40" aria-label="Tipo de canal">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {(Object.keys(CHANNEL_LABELS) as ChannelKind[]).map((k) => (
                  <SelectItem key={k} value={k}>
                    {CHANNEL_LABELS[k]}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <Input
              value={otherValue}
              onChange={(e) => setOtherValue(e.target.value)}
              placeholder="abuse@proveedor.example o https://…"
              aria-label="Canal"
              maxLength={2000}
            />
          </div>
        )}
      </div>

      <div className="grid gap-1.5">
        <Label htmlFor={`${id}-subject`}>Asunto</Label>
        <Input
          id={`${id}-subject`}
          value={subject}
          onChange={(e) => setSubject(e.target.value)}
          maxLength={1000}
        />
      </div>
      <div className="grid gap-1.5">
        <Label htmlFor={`${id}-body`}>Texto de la solicitud</Label>
        <Textarea
          id={`${id}-body`}
          value={body}
          onChange={(e) => setBody(e.target.value)}
          rows={8}
          maxLength={100000}
          placeholder="Lo que se envía al proveedor. Las plantillas por proveedor llegarán más adelante."
        />
      </div>
      <div className="grid gap-1.5">
        <Label htmlFor={`${id}-reference`}>Referencia del proveedor (opcional)</Label>
        <Input
          id={`${id}-reference`}
          value={reference}
          onChange={(e) => setReference(e.target.value)}
          maxLength={255}
          placeholder="Número de ticket o caso, si ya lo tienes"
        />
      </div>

      <fieldset className="grid gap-1.5">
        <legend className="mb-1.5 text-sm font-medium">Evidencias adjuntas</legend>
        {evidence === null ? (
          <Loader2 className="size-4 animate-spin text-muted-foreground" />
        ) : evidence.length === 0 ? (
          <p className="text-xs text-muted-foreground">El activo no tiene evidencias.</p>
        ) : (
          evidence.map((ev) => (
            <label key={ev.id} className="flex items-center gap-2 text-sm">
              <Checkbox
                checked={attached.has(ev.id)}
                onCheckedChange={(checked) =>
                  setAttached((prev) => {
                    const next = new Set(prev);
                    if (checked === true) next.add(ev.id);
                    else next.delete(ev.id);
                    return next;
                  })
                }
              />
              <span className="truncate">{ev.title}</span>
              <span className="shrink-0 text-xs text-muted-foreground">
                {ev.filename} · {formatBytes(ev.size)}
              </span>
            </label>
          ))
        )}
      </fieldset>

      {error && <p className="text-sm text-destructive">{error}</p>}

      <DialogFooter>
        <Button type="submit" variant="outline" disabled={submitting !== null}>
          {submitting === "draft" && <Loader2 className="animate-spin" />}
          Guardar borrador
        </Button>
        <Button type="button" onClick={() => void submit("sent")} disabled={submitting !== null}>
          {submitting === "sent" && <Loader2 className="animate-spin" />}
          Ya la he enviado
        </Button>
      </DialogFooter>
    </form>
  );
}
