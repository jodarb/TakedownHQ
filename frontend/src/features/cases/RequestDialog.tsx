import {
  useEffect,
  useId,
  useRef,
  useState,
  type DragEvent,
  type FormEvent,
  type ReactNode,
} from "react";
import { FilePlus2, Loader2, MailOpen, Paperclip, X } from "lucide-react";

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
import { cn, defang, formatBytes, formatUtc } from "@/lib/utils";
import { assetsApi } from "@/services/assets";
import { casesApi } from "@/services/cases";
import type { ParsedEmail, TakedownCase } from "@/types/cases";
import { EVIDENCE_TITLE_MAX, type Evidence } from "@/types/evidence";
import type { ChannelKind, TakedownRoute } from "@/types/takedown";

import { useAppSettings } from "../settings/useAppSettings";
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
 * Fichero nuevo que se guardará como evidencia del caso al crear la solicitud (y quedará adjunto a
 * ella). `uploadedId` evita subirlo dos veces si la creación falla y se reintenta.
 */
interface PendingFile {
  key: string;
  file: File;
  title: string;
  note: string | null;
  /** El correo enviado que rellenó la solicitud (solo uno: otro correo lo sustituye). */
  fromEmail: boolean;
  uploadedId?: string;
}

let pendingSeq = 0;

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
  // Tipo de canal y su valor: se rellena con el canal conocido de la vía de ese tipo (el
  // preferido primero) y se puede sobrescribir.
  const [channelKind, setChannelKind] = useState<ChannelKind>(channels[0]?.kind ?? "email");
  const [manualValue, setManualValue] = useState(channels[0]?.value ?? "");
  const knownOfKind = channels.filter((c) => c.kind === channelKind);
  // Fecha de envío leída del correo adjuntado (ISO, UTC); si no, «ahora» al marcarla enviada.
  const [sentAt, setSentAt] = useState<string | null>(null);
  const [subject, setSubject] = useState(`Solicitud de retirada: ${defang(assetValue)}`);
  const [body, setBody] = useState("");
  const [reference, setReference] = useState("");
  const [evidence, setEvidence] = useState<Evidence[] | null>(null);
  const [attached, setAttached] = useState<Set<string>>(new Set());
  const [pending, setPending] = useState<PendingFile[]>([]);
  const maxMb = useAppSettings()?.evidence_max_mb ?? null;
  const [submitting, setSubmitting] = useState<"draft" | "sent" | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    assetsApi
      .evidence(assetId)
      .then(setEvidence)
      .catch(() => setEvidence([]));
  }, [assetId]);

  const channelValue = manualValue.trim();

  function addFiles(files: File[], fromEmail = false, title?: string) {
    const tooBig = maxMb !== null ? files.filter((f) => f.size > maxMb * 1024 * 1024) : [];
    if (tooBig.length > 0) {
      setError(`Supera el máximo de ${maxMb} MB por evidencia: ${tooBig.map((f) => f.name).join(", ")}`);
    }
    const ok = files.filter((f) => !tooBig.includes(f) && f.size > 0);
    if (ok.length === 0) return;
    setPending((prev) => [
      ...(fromEmail ? prev.filter((p) => !p.fromEmail) : prev),
      ...ok.map((file) => ({
        key: `pending-${++pendingSeq}`,
        file,
        title: (title ?? file.name).slice(0, EVIDENCE_TITLE_MAX),
        note: fromEmail
          ? `Correo de la solicitud${route.provider ? ` a ${route.provider}` : ""}`
          : null,
        fromEmail,
      })),
    ]);
  }

  function onEmailParsed(parsed: ParsedEmail, file: File) {
    addFiles([file], true, `Correo enviado · ${parsed.subject ?? file.name}`);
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
    if (pending.some((p) => !p.title.trim())) {
      setError("Cada evidencia nueva necesita un título");
      return;
    }
    setSubmitting(status);
    setError(null);
    try {
      // Primero se guardan como evidencias del caso los ficheros nuevos (el correo incluido).
      const uploaded: string[] = [];
      for (const item of pending) {
        let evidenceId = item.uploadedId;
        if (!evidenceId) {
          const ev = await assetsApi.uploadEvidence(assetId, item.file, item.title.trim(), item.note);
          evidenceId = ev.id;
          setPending((prev) =>
            prev.map((p) => (p.key === item.key ? { ...p, uploadedId: ev.id } : p)),
          );
        }
        uploaded.push(evidenceId);
      }
      const updated = await casesApi.createRequest(assetId, {
        provider_id: route.provider_id,
        route_kind: route.kind,
        provider_name: route.provider,
        route_reason: route.reason,
        channel_kind: channelKind,
        channel_value: channelValue,
        subject: subject.trim() || null,
        body: body.trim() || null,
        evidence_ids: [...new Set([...attached, ...uploaded])],
        reference: reference.trim() || null,
        status,
        sent_at: status === "sent" ? sentAt : null,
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
          value={channelKind}
          onValueChange={(v) => {
            const kind = v as ChannelKind;
            setChannelKind(kind);
            setManualValue(channels.find((c) => c.kind === kind)?.value ?? "");
            setSentAt(null);
          }}
        >
          <SelectTrigger id={`${id}-channel`}>
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {CHANNEL_KINDS.map((k) => (
              <SelectItem key={k} value={k}>
                {CHANNEL_LABELS[k]} manual
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Input
          value={manualValue}
          onChange={(e) => setManualValue(e.target.value)}
          placeholder={MANUAL_PLACEHOLDERS[channelKind]}
          aria-label={channelKind === "email" ? "Para" : CHANNEL_LABELS[channelKind]}
          maxLength={2000}
        />
        {knownOfKind.length > 0 && (
          <p className="flex flex-wrap items-center gap-1 text-xs text-muted-foreground">
            Conocidos en esta vía:
            {knownOfKind.map((c) => (
              <button
                key={c.value}
                type="button"
                onClick={() => setManualValue(c.value)}
                className={cn(
                  "rounded border px-1.5 py-0.5 font-mono hover:border-primary hover:text-foreground",
                  manualValue.trim() === c.value && "border-primary text-foreground",
                )}
                title="Usar este canal"
              >
                {c.value}
                {c.preferred && " · preferido"}
              </button>
            ))}
          </p>
        )}
        {channelKind === "email" && <EmailDropZone assetId={assetId} onParsed={onEmailParsed} />}
        {sentAt && (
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
          placeholder="Lo que se envía al proveedor"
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
        {pending.map((item) => (
          <div key={item.key} className="flex items-center gap-2 text-sm">
            {item.fromEmail ? (
              <MailOpen className="size-4 shrink-0 text-primary" />
            ) : (
              <FilePlus2 className="size-4 shrink-0 text-primary" />
            )}
            <Input
              value={item.title}
              onChange={(e) =>
                setPending((prev) =>
                  prev.map((p) => (p.key === item.key ? { ...p, title: e.target.value } : p)),
                )
              }
              maxLength={EVIDENCE_TITLE_MAX}
              aria-label={`Título de la evidencia ${item.file.name}`}
              className="h-7 flex-1"
              disabled={item.uploadedId !== undefined}
            />
            <span className="max-w-48 shrink-0 truncate text-xs text-muted-foreground">
              {item.file.name} · {formatBytes(item.file.size)}
            </span>
            <Button
              type="button"
              size="icon"
              variant="ghost"
              className="size-7"
              onClick={() => setPending((prev) => prev.filter((p) => p.key !== item.key))}
              disabled={item.uploadedId !== undefined || submitting !== null}
              aria-label={`Quitar ${item.file.name}`}
              title="Quitar"
            >
              <X />
            </Button>
          </div>
        ))}
        {evidence !== null && evidence.length === 0 && pending.length === 0 && (
          <p className="text-xs text-muted-foreground">El caso no tiene evidencias.</p>
        )}
        <FileDropZone
          icon={<FilePlus2 className="size-4 shrink-0" />}
          text="Arrastra aquí ficheros para anexarlos como evidencias del caso"
          multiple
          onFiles={(files) => addFiles(files)}
        />
        {pending.length > 0 && (
          <p className="text-xs text-muted-foreground">
            Los ficheros nuevos se guardan como evidencias del caso al crear la solicitud y quedan
            adjuntos a ella.
          </p>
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
  onParsed: (parsed: ParsedEmail, file: File) => void;
}) {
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
      onParsed(parsed, file);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid gap-1.5">
      <FileDropZone
        icon={<MailOpen className="size-4 shrink-0" />}
        text="Arrastra aquí el correo ya enviado (.eml) para rellenar los campos"
        accept=".eml,message/rfc822"
        busy={busy}
        onFiles={(files) => void load(files[0])}
      />
      {error && <p className="text-xs text-destructive">{error}</p>}
      {read && !error && <ParsedSummary name={read.name} parsed={read.parsed} />}
    </div>
  );
}

/** Zona para arrastrar ficheros, con botón «Adjuntar» para elegirlos. */
function FileDropZone({
  icon,
  text,
  accept,
  multiple = false,
  busy = false,
  onFiles,
}: {
  icon: ReactNode;
  text: string;
  accept?: string;
  multiple?: boolean;
  busy?: boolean;
  onFiles: (files: File[]) => void;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);

  function onDrop(e: DragEvent<HTMLDivElement>) {
    e.preventDefault();
    setDragging(false);
    const files = [...e.dataTransfer.files];
    if (files.length > 0) onFiles(multiple ? files : files.slice(0, 1));
  }

  return (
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
      {busy ? <Loader2 className="size-4 shrink-0 animate-spin" /> : icon}
      <span className="flex-1">{text}</span>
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
        accept={accept}
        multiple={multiple}
        className="sr-only"
        tabIndex={-1}
        onChange={(e) => {
          const files = [...(e.target.files ?? [])];
          if (files.length > 0) onFiles(files);
          e.target.value = "";
        }}
      />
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
        {" "}
        El correo se guardará como evidencia del caso.
        {parsed.attachments.length > 0 &&
          ` ${parsed.attachments.length} adjunto(s): los que ya son evidencias del caso quedan marcados abajo.`}
      </span>
    </div>
  );
}
