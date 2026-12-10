import { useEffect, useId, useRef, useState, type DragEvent, type FormEvent } from "react";
import { Loader2, MailOpen, Paperclip } from "lucide-react";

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
  SelectGroup,
  SelectItem,
  SelectLabel,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { cn, defang, formatBytes, formatUtc } from "@/lib/utils";
import { assetsApi } from "@/services/assets";
import { casesApi } from "@/services/cases";
import type { ParsedEmail, TakedownCase } from "@/types/cases";
import type { Evidence } from "@/types/evidence";
import type { ChannelKind, TakedownRoute } from "@/types/takedown";

import { ROUTE_KIND_LABELS } from "./caseMeta";

const CHANNEL_LABELS: Record<ChannelKind, string> = {
  email: "Email",
  form: "Formulario web",
  web: "Web",
  phone: "Teléfono",
};
const CHANNEL_KINDS = Object.keys(CHANNEL_LABELS) as ChannelKind[];
const MANUAL_PLACEHOLDERS: Record<ChannelKind, string> = {
  email: "abuse@proveedor.example (varios, separados por comas)",
  form: "https://proveedor.example/abuse",
  web: "https://proveedor.example",
  phone: "+34 900 000 000",
};

/**
 * Valor del desplegable de canal: `auto:<n>` es el canal n de la vía (detectado por las
 * herramientas o del catálogo); `manual:<tipo>` es uno que escribe el analista.
 */
type ChannelChoice = `auto:${number}` | `manual:${ChannelKind}`;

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
  const [channel, setChannel] = useState<ChannelChoice>(
    channels.length > 0 ? "auto:0" : "manual:email",
  );
  const [manualValue, setManualValue] = useState("");
  // Fecha de envío leída del correo adjuntado (ISO, UTC); si no, «ahora» al marcarla enviada.
  const [sentAt, setSentAt] = useState<string | null>(null);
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

  const [mode, rawKey] = channel.split(":") as ["auto" | "manual", string];
  const picked = mode === "auto" ? channels[Number(rawKey)] : null;
  const channelKind = picked?.kind ?? (rawKey as ChannelKind);
  const channelValue = (picked?.value ?? manualValue).trim();

  function onEmailParsed(parsed: ParsedEmail) {
    if (parsed.to.length > 0) setManualValue(parsed.to.join(", ").slice(0, 2000));
    if (parsed.subject) setSubject(parsed.subject);
    if (parsed.body) setBody(parsed.body);
    setSentAt(parsed.date);
    // Los adjuntos del correo que ya son evidencias del activo (mismo SHA-256) se marcan.
    const hashes = new Set(parsed.attachments.map((a) => a.sha256));
    const known = (evidence ?? []).filter((ev) => hashes.has(ev.sha256)).map((ev) => ev.id);
    if (known.length > 0) setAttached((prev) => new Set([...prev, ...known]));
  }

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
        sent_at: status === "sent" && mode === "manual" ? sentAt : null,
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
          envíala por el canal elegido y márcala como enviada. Si ya la enviaste por correo, elige
          «Email manual» y arrastra el correo para rellenarla.
        </DialogDescription>
      </DialogHeader>

      <div className="grid gap-1.5">
        <Label htmlFor={`${id}-channel`}>Canal</Label>
        <Select
          value={channel}
          onValueChange={(v) => {
            setChannel(v as ChannelChoice);
            setSentAt(null);
          }}
        >
          <SelectTrigger id={`${id}-channel`}>
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {channels.length > 0 && (
              <SelectGroup>
                <SelectLabel>Automáticos (detectados en la vía)</SelectLabel>
                {channels.map((c, i) => (
                  <SelectItem key={`${c.kind}-${c.value}`} value={`auto:${i}`}>
                    {CHANNEL_LABELS[c.kind]} automático · {c.value}
                    {c.preferred && " (preferido)"}
                  </SelectItem>
                ))}
              </SelectGroup>
            )}
            <SelectGroup>
              <SelectLabel>Manuales (lo escribes tú)</SelectLabel>
              {CHANNEL_KINDS.map((k) => (
                <SelectItem key={k} value={`manual:${k}`}>
                  {CHANNEL_LABELS[k]} manual
                </SelectItem>
              ))}
            </SelectGroup>
          </SelectContent>
        </Select>
        {mode === "manual" && (
          <Input
            value={manualValue}
            onChange={(e) => setManualValue(e.target.value)}
            placeholder={MANUAL_PLACEHOLDERS[channelKind]}
            aria-label={`${CHANNEL_LABELS[channelKind]} (manual)`}
            maxLength={2000}
          />
        )}
        {channel === "manual:email" && <EmailDropZone assetId={assetId} onParsed={onEmailParsed} />}
        {mode === "manual" && sentAt && (
          <p className="text-xs text-muted-foreground">
            Enviado el {formatUtc(sentAt)} según el correo: es la fecha que se guarda al pulsar «Ya
            la he enviado».
          </p>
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

/**
 * «Email manual»: arrastrar o elegir el correo ya enviado (.eml) para rellenar destinatarios, asunto,
 * texto, fecha de envío y evidencias adjuntas. El servidor lo lee y no lo guarda.
 */
function EmailDropZone({
  assetId,
  onParsed,
}: {
  assetId: string;
  onParsed: (parsed: ParsedEmail) => void;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [read, setRead] = useState<{ name: string; parsed: ParsedEmail } | null>(null);

  async function load(file: File | undefined) {
    if (!file) return;
    if (/\.msg$/i.test(file.name)) {
      setError(
        "Los .msg de Outlook no se leen: guarda el correo como .eml o arrástralo desde otro cliente de correo.",
      );
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const parsed = await casesApi.parseEmail(assetId, file);
      setRead({ name: file.name, parsed });
      onParsed(parsed);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  function onDrop(e: DragEvent<HTMLDivElement>) {
    e.preventDefault();
    setDragging(false);
    void load(e.dataTransfer.files[0]);
  }

  return (
    <div className="grid gap-1.5">
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
        className={cn(
          "relative flex flex-wrap items-center gap-2 rounded-md border border-dashed px-3 py-3 text-sm text-muted-foreground transition-colors",
          dragging && "border-primary bg-primary/5 text-foreground",
        )}
      >
        {busy ? (
          <Loader2 className="size-4 shrink-0 animate-spin" />
        ) : (
          <MailOpen className="size-4 shrink-0" />
        )}
        <span className="flex-1">
          Arrastra aquí el correo ya enviado (.eml) para rellenar los campos
        </span>
        <Button
          type="button"
          size="sm"
          variant="outline"
          onClick={() => inputRef.current?.click()}
          disabled={busy}
        >
          <Paperclip />
          Adjuntar
        </Button>
        <input
          ref={inputRef}
          type="file"
          accept=".eml,message/rfc822"
          className="sr-only"
          tabIndex={-1}
          onChange={(e) => {
            void load(e.target.files?.[0]);
            e.target.value = "";
          }}
        />
      </div>
      {error && <p className="text-xs text-destructive">{error}</p>}
      {read && !error && <ParsedSummary name={read.name} parsed={read.parsed} />}
    </div>
  );
}

function ParsedSummary({ name, parsed }: { name: string; parsed: ParsedEmail }) {
  const filled = [
    parsed.to.length > 0 && "destinatarios",
    parsed.subject && "asunto",
    parsed.body && "texto",
    parsed.date && "fecha de envío",
  ].filter(Boolean);
  return (
    <div className="grid gap-0.5 rounded-md bg-muted/50 px-3 py-2 text-xs text-muted-foreground">
      <span>
        <span className="font-medium text-foreground">{name}</span>
        {parsed.from_address && <> · de {parsed.from_address}</>}
        {parsed.cc.length > 0 && <> · CC {parsed.cc.join(", ")}</>}
      </span>
      <span>
        {filled.length > 0
          ? `Rellenado: ${filled.join(", ")}.`
          : "El correo no tenía datos que rellenar."}
        {parsed.attachments.length > 0 &&
          ` ${parsed.attachments.length} adjunto(s): los que ya son evidencias del activo quedan marcados abajo.`}
      </span>
    </div>
  );
}
