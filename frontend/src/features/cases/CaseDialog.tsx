import { useId, useState, type FormEvent } from "react";
import { FilePlus2, Loader2, MailOpen, X } from "lucide-react";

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
import type { ChannelKind, RouteKind, TakedownRoute } from "@/types/takedown";

import { useAppSettings } from "../settings/useAppSettings";
import { EmailDropZone, FileDropZone } from "./DropZones";
import { ROUTE_KIND_LABELS, routeKey } from "./caseMeta";

const CHANNEL_LABELS: Record<ChannelKind, string> = {
  email: "Email",
  form: "Formulario web",
  web: "Web",
  phone: "Teléfono",
};
const CHANNEL_KINDS = Object.keys(CHANNEL_LABELS) as ChannelKind[];
const ROUTE_KINDS = Object.keys(ROUTE_KIND_LABELS) as RouteKind[];
const MANUAL_PLACEHOLDERS: Record<ChannelKind, string> = {
  email: "abuse@proveedor.example (varios, separados por comas)",
  form: "https://proveedor.example/abuse",
  web: "https://proveedor.example",
  phone: "+34 900 000 000",
};
/** Valor del selector de vía para una vía que no está en la lista. */
const OTHER = "other";

/**
 * Fichero que se guardará al abrir el caso. `uploadedId` evita subirlo dos veces si la creación
 * falla y se reintenta.
 */
interface PendingFile {
  key: string;
  file: File;
  title: string;
  uploadedId?: string;
}

let pendingSeq = 0;

function keyOf(route: TakedownRoute): string {
  return routeKey(route.provider_id, route.kind, route.provider);
}

/** Canales de reporte de la vía (sin los informativos), el preferido primero. */
function reportChannels(route: TakedownRoute | undefined) {
  return (route?.channels ?? [])
    .filter((c) => !c.informational)
    .sort((a, b) => Number(b.preferred) - Number(a.preferred));
}

interface CaseDialogProps {
  open: boolean;
  /** Vía con la que se abre (desde «Abrir caso» de una vía); `null` = la elige el usuario. */
  initialRoute: TakedownRoute | null;
  /** Vías a las que se puede pedir, para el selector. */
  routes: TakedownRoute[];
  assetId: string;
  assetValue: string;
  /** Ficheros del activo que aún no son de ningún caso: se pueden anexar al abrirlo. */
  assetFiles: Evidence[];
  onOpenChange: (open: boolean) => void;
  onCreated: (created: TakedownCase) => void;
}

/**
 * Nuevo caso: la petición de retirada a una vía. Se elige la vía (o una a mano) y se rellena el
 * canal, el asunto y el texto; arrastrando el correo ya enviado (.eml) se rellena solo, se elige
 * la vía por su destinatario y el correo queda guardado en el caso. Las evidencias se anexan
 * aparte (no se interpretan). Se guarda como pendiente de enviar o registrado como enviado: la app no envía
 * nada.
 */
export function CaseDialog({ open, onOpenChange, ...props }: CaseDialogProps) {
  // El formulario se monta en cada apertura: siempre empieza de cero.
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-2xl">
        {open && <CaseForm {...props} />}
      </DialogContent>
    </Dialog>
  );
}

function CaseForm({
  initialRoute,
  routes,
  assetId,
  assetValue,
  assetFiles,
  onCreated,
}: Omit<CaseDialogProps, "open" | "onOpenChange">) {
  const id = useId();
  const [routeValue, setRouteValue] = useState<string>(
    initialRoute ? keyOf(initialRoute) : routes[0] ? keyOf(routes[0]) : OTHER,
  );
  const route = routes.find((r) => keyOf(r) === routeValue);
  // Vía a mano: tipo y proveedor.
  const [manualKind, setManualKind] = useState<RouteKind>("hosting");
  const [manualProvider, setManualProvider] = useState("");
  // Canal: tipo y valor, rellenados con el canal conocido de la vía (el preferido primero).
  const firstChannel = reportChannels(route)[0];
  const [channelKind, setChannelKind] = useState<ChannelKind>(firstChannel?.kind ?? "email");
  const [channelValue, setChannelValue] = useState(firstChannel?.value ?? "");
  const [subject, setSubject] = useState(`Solicitud de retirada: ${defang(assetValue)}`);
  const [body, setBody] = useState("");
  const [reference, setReference] = useState("");
  // Correo enviado: el fichero (se guarda en el caso) y su fecha (la de envío).
  const [email, setEmail] = useState<PendingFile | null>(null);
  const [sentAt, setSentAt] = useState<string | null>(null);
  const [detected, setDetected] = useState(false);
  const [pending, setPending] = useState<PendingFile[]>([]);
  const [attached, setAttached] = useState<Set<string>>(new Set());
  const maxMb = useAppSettings()?.evidence_max_mb ?? null;
  const [submitting, setSubmitting] = useState<"pending" | "sent" | null>(null);
  const [error, setError] = useState<string | null>(null);

  const knownOfKind = reportChannels(route).filter((c) => c.kind === channelKind);

  function pickRoute(value: string) {
    setRouteValue(value);
    setDetected(false);
    // Con un correo ya leído, el canal es el del correo.
    if (email) return;
    const first = reportChannels(routes.find((r) => keyOf(r) === value))[0];
    setChannelKind(first?.kind ?? "email");
    setChannelValue(first?.value ?? "");
  }

  function tooBig(files: File[]): File[] {
    const big = maxMb !== null ? files.filter((f) => f.size > maxMb * 1024 * 1024) : [];
    if (big.length > 0) {
      setError(`Supera el máximo de ${maxMb} MB por evidencia: ${big.map((f) => f.name).join(", ")}`);
    }
    return big;
  }

  function addFiles(files: File[]) {
    const big = tooBig(files);
    const ok = files.filter((f) => !big.includes(f) && f.size > 0);
    setPending((prev) => [
      ...prev,
      ...ok.map((file) => ({
        key: `pending-${++pendingSeq}`,
        file,
        title: file.name.slice(0, EVIDENCE_TITLE_MAX),
      })),
    ]);
  }

  function onEmailParsed(parsed: ParsedEmail, file: File) {
    if (tooBig([file]).length > 0) return;
    setEmail({
      key: `email-${++pendingSeq}`,
      file,
      title: `Correo enviado · ${parsed.subject ?? file.name}`.slice(0, EVIDENCE_TITLE_MAX),
    });
    if (parsed.to.length > 0) {
      setChannelKind("email");
      setChannelValue(parsed.to.join(", ").slice(0, 2000));
      // La vía cuyo canal es uno de los destinatarios.
      const to = new Set(parsed.to.map((a) => a.toLowerCase()));
      const match = routes.find((r) =>
        r.channels.some((c) => c.kind === "email" && to.has(c.value.toLowerCase())),
      );
      if (match) {
        setRouteValue(keyOf(match));
        setDetected(true);
      }
    }
    if (parsed.subject) setSubject(parsed.subject);
    if (parsed.body) setBody(parsed.body);
    setSentAt(parsed.date);
  }

  async function upload(item: PendingFile, note: string | null): Promise<string> {
    if (item.uploadedId) return item.uploadedId;
    const ev = await assetsApi.uploadEvidence(assetId, item.file, item.title.trim(), note);
    const mark = (p: PendingFile) => (p.key === item.key ? { ...p, uploadedId: ev.id } : p);
    setPending((prev) => prev.map(mark));
    setEmail((prev) => (prev ? mark(prev) : prev));
    return ev.id;
  }

  async function submit(status: "pending" | "sent") {
    const value = channelValue.trim();
    if (!value) {
      setError("Indica el canal por el que se envía");
      return;
    }
    if (!route && !manualProvider.trim()) {
      setError("Indica a qué proveedor se pide");
      return;
    }
    if (pending.some((p) => !p.title.trim())) {
      setError("Cada evidencia nueva necesita un título");
      return;
    }
    setSubmitting(status);
    setError(null);
    try {
      // Los ficheros se suben primero como del activo y pasan al caso al crearlo.
      const providerName = route?.provider ?? (manualProvider.trim() || null);
      const emailId = email
        ? await upload(email, `Correo de la solicitud${providerName ? ` a ${providerName}` : ""}`)
        : null;
      const uploaded: string[] = [];
      for (const item of pending) uploaded.push(await upload(item, null));
      const created = await casesApi.open(assetId, {
        provider_id: route?.provider_id ?? null,
        route_kind: route?.kind ?? manualKind,
        provider_name: providerName,
        route_reason: route?.reason ?? null,
        channel_kind: channelKind,
        channel_value: value,
        subject: subject.trim() || null,
        body: body.trim() || null,
        reference: reference.trim() || null,
        notes: null,
        status,
        sent_at: status === "sent" ? sentAt : null,
        evidence_ids: [...new Set([...attached, ...uploaded])],
        email_evidence_id: emailId,
      });
      onCreated(created);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSubmitting(null);
    }
  }

  function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    void submit(email ? "sent" : "pending");
  }

  return (
    <form onSubmit={onSubmit} className="grid gap-4">
      <DialogHeader>
        <DialogTitle>Nuevo caso</DialogTitle>
        <DialogDescription>
          La petición de retirada a una vía. La app no envía nada: prepárala aquí y envíala por el
          canal elegido, o arrastra el correo que ya enviaste y se rellena sola.
        </DialogDescription>
      </DialogHeader>

      <EmailDropZone assetId={assetId} onParsed={onEmailParsed} />
      {email && (
        <p className="flex items-center gap-2 text-xs text-muted-foreground">
          <MailOpen className="size-3.5 shrink-0 text-primary" />
          <span className="truncate">{email.title}</span>
          <span className="shrink-0">· {formatBytes(email.file.size)}</span>
          <Button
            type="button"
            size="icon"
            variant="ghost"
            className="ml-auto size-6"
            onClick={() => {
              setEmail(null);
              setSentAt(null);
            }}
            disabled={submitting !== null}
            aria-label="Quitar el correo"
            title="Quitar el correo"
          >
            <X />
          </Button>
        </p>
      )}

      <div className="grid gap-1.5">
        <Label htmlFor={`${id}-route`}>Vía</Label>
        <Select value={routeValue} onValueChange={pickRoute}>
          <SelectTrigger id={`${id}-route`}>
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {routes.map((r) => (
              <SelectItem key={keyOf(r)} value={keyOf(r)}>
                {ROUTE_KIND_LABELS[r.kind]}
                {r.provider && ` · ${r.provider}`}
              </SelectItem>
            ))}
            <SelectItem value={OTHER}>Otra vía, a mano</SelectItem>
          </SelectContent>
        </Select>
        {detected && (
          <p className="text-xs text-primary">Vía detectada por el destinatario del correo.</p>
        )}
        {!route && (
          <div className="grid gap-2 sm:grid-cols-[12rem_1fr]">
            <Select value={manualKind} onValueChange={(v) => setManualKind(v as RouteKind)}>
              <SelectTrigger aria-label="Tipo de vía">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {ROUTE_KINDS.map((k) => (
                  <SelectItem key={k} value={k}>
                    {ROUTE_KIND_LABELS[k]}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <Input
              value={manualProvider}
              onChange={(e) => setManualProvider(e.target.value)}
              placeholder="Proveedor (p. ej. Hosting Ejemplo S.L.)"
              aria-label="Proveedor"
              maxLength={255}
            />
          </div>
        )}
      </div>

      <div className="grid gap-1.5">
        <Label htmlFor={`${id}-channel`}>Para</Label>
        <div className="grid gap-2 sm:grid-cols-[12rem_1fr]">
          <Select
            value={channelKind}
            onValueChange={(v) => {
              const kind = v as ChannelKind;
              setChannelKind(kind);
              setChannelValue(reportChannels(route).find((c) => c.kind === kind)?.value ?? "");
            }}
          >
            <SelectTrigger aria-label="Tipo de canal">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {CHANNEL_KINDS.map((k) => (
                <SelectItem key={k} value={k}>
                  {CHANNEL_LABELS[k]}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          <Input
            id={`${id}-channel`}
            value={channelValue}
            onChange={(e) => setChannelValue(e.target.value)}
            placeholder={MANUAL_PLACEHOLDERS[channelKind]}
            maxLength={2000}
          />
        </div>
        {knownOfKind.length > 0 && (
          <p className="flex flex-wrap items-center gap-1 text-xs text-muted-foreground">
            Conocidos en esta vía:
            {knownOfKind.map((c) => (
              <button
                key={c.value}
                type="button"
                onClick={() => setChannelValue(c.value)}
                className={cn(
                  "rounded border px-1.5 py-0.5 font-mono hover:border-primary hover:text-foreground",
                  channelValue.trim() === c.value && "border-primary text-foreground",
                )}
                title="Usar este canal"
              >
                {c.value}
                {c.preferred && " · preferido"}
              </button>
            ))}
          </p>
        )}
        {sentAt && (
          <p className="text-xs text-muted-foreground">
            Enviado el {formatUtc(sentAt)} según el correo: es la fecha que se registra.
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
        <Label htmlFor={`${id}-body`}>Texto</Label>
        <Textarea
          id={`${id}-body`}
          value={body}
          onChange={(e) => setBody(e.target.value)}
          rows={7}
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
        <legend className="mb-1.5 text-sm font-medium">Evidencias</legend>
        {pending.map((item) => (
          <div key={item.key} className="flex items-center gap-2 text-sm">
            <FilePlus2 className="size-4 shrink-0 text-primary" />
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
        <FileDropZone
          icon={<FilePlus2 className="size-4 shrink-0" />}
          text="Anexar evidencias: arrastra aquí ficheros (capturas, documentos…)"
          multiple
          onFiles={addFiles}
        />
        {assetFiles.length > 0 && (
          <div className="grid gap-1 pt-1">
            <span className="text-xs text-muted-foreground">Ficheros del activo:</span>
            {assetFiles.map((ev) => (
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
            ))}
          </div>
        )}
      </fieldset>

      {error && <p className="text-sm text-destructive">{error}</p>}

      <DialogFooter>
        <Button
          type="button"
          variant="outline"
          onClick={() => void submit("pending")}
          disabled={submitting !== null}
        >
          {submitting === "pending" && <Loader2 className="animate-spin" />}
          Guardar como pendiente de enviar
        </Button>
        <Button type="button" onClick={() => void submit("sent")} disabled={submitting !== null}>
          {submitting === "sent" && <Loader2 className="animate-spin" />}
          Registrar como enviado
        </Button>
      </DialogFooter>
    </form>
  );
}
