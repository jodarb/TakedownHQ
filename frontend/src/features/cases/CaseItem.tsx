import { useState, type FormEvent } from "react";
import { ChevronRight, Download, Loader2, MailOpen, MessageSquare, Trash2 } from "lucide-react";
import { Link } from "react-router";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { cn, formatUtc, formatUtcDate, fromUtcInput } from "@/lib/utils";
import { assetsApi } from "@/services/assets";
import { casesApi } from "@/services/cases";
import type { CaseEventCreate, CaseStatus, ParsedEmail, TakedownCase } from "@/types/cases";
import { EVIDENCE_TITLE_MAX, type Evidence } from "@/types/evidence";

import { InlineNotes } from "../assets/InlineNotes";

import { CaseEvidence } from "./CaseEvidence";
import { EmailDropZone } from "./DropZones";
import {
  CASE_STATUS_META,
  CASE_STATUSES,
  EVENT_KIND_LABELS,
  isOpen,
  ROUTE_KIND_LABELS,
} from "./caseMeta";

interface CaseItemProps {
  assetId: string;
  takedownCase: TakedownCase;
  expanded: boolean;
  onToggle: () => void;
  /** Evidencias del caso. */
  evidence: Evidence[];
  /** Ficheros del activo que aún no son de ningún caso (se pueden anexar). */
  assetFiles: Evidence[];
  canWrite: boolean;
  toolNames: Record<string, string>;
  onChange: (updated: TakedownCase) => void;
  onDeleted: () => void;
  /** Las evidencias han cambiado (subida o anexo): hay que recargarlas. */
  onEvidenceChange: () => void;
}

/**
 * Un caso: la petición de retirada a una vía. Plegado, una fila con lo esencial a la vista (vía,
 * referencia, fecha y el estado, que se cambia desde la propia fila); desplegado, su detalle:
 * referencia, correo enviado, asunto y texto, evidencias, notas y cronología.
 */
export function CaseItem({
  assetId,
  takedownCase: c,
  expanded,
  onToggle,
  evidence,
  assetFiles,
  canWrite,
  toolNames,
  onChange,
  onDeleted,
  onEvidenceChange,
}: CaseItemProps) {
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [adding, setAdding] = useState(false);
  const open = isOpen(c.status);
  const meta = CASE_STATUS_META[c.status];
  const email = evidence.find((e) => e.id === c.email_evidence_id) ?? null;

  async function run(action: () => Promise<TakedownCase | void>) {
    setBusy(true);
    setError(null);
    try {
      const updated = await action();
      if (updated) onChange(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  /** Correo enviado arrastrado a un caso ya abierto: se guarda en el caso y lo registra como
   * enviado, con los datos del correo en los campos que estén vacíos. */
  async function registerEmail(parsed: ParsedEmail, file: File) {
    const ev = await assetsApi.uploadEvidence(
      assetId,
      file,
      `Correo enviado · ${parsed.subject ?? file.name}`.slice(0, EVIDENCE_TITLE_MAX),
      `Correo de la solicitud${c.provider_name ? ` a ${c.provider_name}` : ""}`,
      c.id,
    );
    onEvidenceChange();
    const updated = await casesApi.update(assetId, c.id, {
      email_evidence_id: ev.id,
      ...(parsed.to.length > 0 && {
        channel_kind: "email" as const,
        channel_value: parsed.to.join(", ").slice(0, 2000),
      }),
      ...(parsed.subject && { subject: parsed.subject }),
      ...(parsed.body && !c.body && { body: parsed.body }),
      ...(c.status === "pending" && {
        status: "sent" as const,
        sent_at: parsed.date,
        note: "Registrado con el correo enviado",
      }),
    });
    onChange(updated);
  }

  return (
    <li
      className={cn(
        "grid list-none rounded-lg border border-l-4",
        open ? "border-l-primary" : "border-l-muted-foreground/30 bg-muted/20",
      )}
    >
      <div className="flex items-center gap-2 pr-2">
        <button
          type="button"
          onClick={onToggle}
          aria-expanded={expanded}
          className="flex min-w-0 flex-1 flex-wrap items-center gap-x-3 gap-y-1 px-3 py-2 text-left hover:bg-accent/50"
        >
          <ChevronRight
            className={cn("size-4 shrink-0 transition-transform", expanded && "rotate-90")}
          />
          <span className="text-sm font-medium">Caso {c.number}</span>
          {c.route_kind && <Badge variant="secondary">{ROUTE_KIND_LABELS[c.route_kind]}</Badge>}
          <span className="min-w-0 truncate text-sm">{c.provider_name ?? "Sin vía"}</span>
          {c.reference && (
            <span className="font-mono text-xs text-muted-foreground">ref. {c.reference}</span>
          )}
          <span
            className="ml-auto font-mono text-xs text-muted-foreground"
            title={`Última actividad: ${formatUtc(c.last_activity_at)}`}
          >
            {open
              ? c.sent_at
                ? `enviado ${formatUtcDate(c.sent_at)}`
                : `abierto ${formatUtcDate(c.opened_at)}`
              : `resuelto ${formatUtcDate(c.closed_at ?? c.opened_at)}`}
          </span>
        </button>
        {/* El estado, siempre a la vista y, con permiso, cambiable desde la propia fila. */}
        {canWrite ? (
          <Select
            value={c.status}
            onValueChange={(v) =>
              void run(() => casesApi.update(assetId, c.id, { status: v as CaseStatus }))
            }
            disabled={busy}
          >
            <SelectTrigger
              className={cn("h-8 w-48 shrink-0 border-transparent text-xs font-medium", meta.className)}
              aria-label={`Estado del caso ${c.number}`}
              title={meta.description}
            >
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {CASE_STATUSES.map((s) => (
                <SelectItem key={s} value={s} title={CASE_STATUS_META[s].description}>
                  <span className="flex items-center gap-2">
                    <span className={cn("size-2 rounded-full", CASE_STATUS_META[s].dot)} />
                    {CASE_STATUS_META[s].label}
                  </span>
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        ) : (
          <Badge
            variant="outline"
            className={cn("shrink-0 border-transparent", meta.className)}
            title={meta.description}
          >
            {meta.label}
          </Badge>
        )}
      </div>

      {expanded && (
        <div className="grid gap-4 border-t p-3">
          <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
            {c.channel_value && (
              <span className="font-mono [overflow-wrap:anywhere] text-foreground">
                {c.channel_value}
              </span>
            )}
            {c.provider_id && (
              <Link to={`/providers?id=${c.provider_id}`} className="hover:underline">
                Ver proveedor
              </Link>
            )}
            <span>
              Abierto el {formatUtc(c.opened_at)}
              {c.actor_name && <> por {c.actor_name}</>}
              {c.sent_at && <> · enviado el {formatUtc(c.sent_at)}</>}
              {c.closed_at && <> · resuelto el {formatUtc(c.closed_at)}</>}
            </span>
            {canWrite && c.status === "pending" && (
              <Button
                size="sm"
                variant="ghost"
                className="ml-auto h-7 text-xs text-destructive"
                disabled={busy}
                onClick={() => {
                  if (window.confirm(`¿Borrar el caso ${c.number}? Aún no se ha enviado.`)) {
                    void run(async () => {
                      await casesApi.remove(assetId, c.id);
                      onDeleted();
                    });
                  }
                }}
              >
                <Trash2 /> Borrar caso
              </Button>
            )}
          </div>
          {error && <p className="text-sm text-destructive">{error}</p>}

          {canWrite ? (
            <ReferenceField
              value={c.reference}
              onSave={(reference) => run(() => casesApi.update(assetId, c.id, { reference }))}
            />
          ) : (
            c.reference && <span className="text-xs">Ref. {c.reference}</span>
          )}

          {/* Correo enviado: el del caso o, si aún no lo tiene, la zona para arrastrarlo. */}
          {email ? (
            <p className="flex items-center gap-2 text-xs">
              <MailOpen className="size-4 shrink-0 text-primary" />
              <span className="truncate">{email.title}</span>
              <Button asChild variant="ghost" size="sm" className="h-7 shrink-0 text-xs">
                <a href={email.download_url} download={email.filename}>
                  <Download /> Descargar
                </a>
              </Button>
            </p>
          ) : (
            canWrite && (
              <EmailDropZone
                assetId={assetId}
                text={
                  c.status === "pending"
                    ? "¿Ya lo enviaste? Arrastra aquí el correo (.eml) y queda registrado como enviado"
                    : "Arrastra aquí el correo enviado (.eml) para guardarlo en el caso"
                }
                onParsed={registerEmail}
              />
            )
          )}

          {(c.subject || c.body) && (
            <div className="grid gap-1">
              {c.subject && (
                <p className="text-sm">
                  <span className="text-muted-foreground">Asunto: </span>
                  {c.subject}
                </p>
              )}
              {c.body && (
                <pre className="max-h-64 overflow-auto rounded-md bg-muted/40 p-3 font-sans text-sm whitespace-pre-wrap">
                  {c.body}
                </pre>
              )}
            </div>
          )}

          <CaseEvidence
            assetId={assetId}
            takedownCase={c}
            items={evidence}
            assetFiles={assetFiles}
            canWrite={canWrite}
            toolNames={toolNames}
            onUploaded={onEvidenceChange}
            onCaseChange={onChange}
          />

          <InlineNotes
            notes={c.notes}
            readOnly={!canWrite}
            onSave={async (notes) => {
              onChange(await casesApi.update(assetId, c.id, { notes }));
            }}
          />

          <div className="grid gap-1.5">
            <div className="flex items-center gap-2">
              <h4 className="text-xs font-medium text-muted-foreground">Cronología</h4>
              {canWrite && !adding && (
                <Button
                  size="sm"
                  variant="ghost"
                  className="ml-auto h-7 text-xs"
                  onClick={() => setAdding(true)}
                >
                  <MessageSquare /> Añadir respuesta o nota
                </Button>
              )}
            </div>
            {adding && (
              <EventForm
                onCancel={() => setAdding(false)}
                onSave={async (data) => {
                  await run(() => casesApi.addEvent(assetId, c.id, data));
                  setAdding(false);
                }}
              />
            )}
            <ol className="grid gap-1.5">
              {c.events.map((ev) => (
                <li key={ev.id} className="grid gap-0.5 border-l-2 pl-3 text-xs">
                  <span className="text-muted-foreground">
                    {formatUtc(ev.occurred_at)} · {EVENT_KIND_LABELS[ev.kind]}
                    {ev.actor_name && <> · {ev.actor_name}</>}
                  </span>
                  {ev.kind === "status" && ev.from_status && ev.to_status && (
                    <span>
                      {CASE_STATUS_META[ev.from_status].label} →{" "}
                      {CASE_STATUS_META[ev.to_status].label}
                    </span>
                  )}
                  {ev.kind === "created" && ev.to_status && (
                    <span>Abierto como «{CASE_STATUS_META[ev.to_status].label}»</span>
                  )}
                  {ev.note && <span className="whitespace-pre-wrap">{ev.note}</span>}
                </li>
              ))}
            </ol>
          </div>
        </div>
      )}

    </li>
  );
}

function ReferenceField({
  value,
  onSave,
}: {
  value: string | null;
  onSave: (reference: string | null) => Promise<void>;
}) {
  const [draft, setDraft] = useState(value ?? "");
  const changed = draft.trim() !== (value ?? "");
  return (
    <div className="flex items-center gap-2">
      <Input
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
        placeholder="Referencia o ticket del proveedor"
        aria-label="Referencia del proveedor"
        className="h-8 text-xs"
        maxLength={255}
      />
      {changed && (
        <Button size="sm" className="h-8 text-xs" onClick={() => void onSave(draft.trim() || null)}>
          Guardar
        </Button>
      )}
    </div>
  );
}

function EventForm({
  onSave,
  onCancel,
}: {
  onSave: (data: CaseEventCreate) => Promise<void>;
  onCancel: () => void;
}) {
  const [kind, setKind] = useState<"reply" | "note">("reply");
  const [note, setNote] = useState("");
  const [when, setWhen] = useState("");
  const [saving, setSaving] = useState(false);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!note.trim()) return;
    setSaving(true);
    try {
      await onSave({ kind, note: note.trim(), occurred_at: when ? fromUtcInput(when) : null });
    } finally {
      setSaving(false);
    }
  }

  return (
    <form onSubmit={onSubmit} className="grid gap-2 rounded-md border p-2">
      <div className="flex flex-wrap gap-2">
        <Select value={kind} onValueChange={(v) => setKind(v as "reply" | "note")}>
          <SelectTrigger className="h-8 w-52 text-xs" aria-label="Tipo">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="reply">Respuesta del proveedor</SelectItem>
            <SelectItem value="note">Nota</SelectItem>
          </SelectContent>
        </Select>
        <Input
          type="datetime-local"
          value={when}
          onChange={(e) => setWhen(e.target.value)}
          className="h-8 w-56 text-xs"
          aria-label="Cuándo (UTC); vacío = ahora"
          title="Cuándo (UTC); vacío = ahora"
        />
      </div>
      <Textarea
        value={note}
        onChange={(e) => setNote(e.target.value)}
        rows={3}
        maxLength={10000}
        placeholder={kind === "reply" ? "Qué ha respondido el proveedor" : "Nota"}
        autoFocus
      />
      <div className="flex justify-end gap-2">
        <Button type="button" size="sm" variant="outline" onClick={onCancel}>
          Cancelar
        </Button>
        <Button type="submit" size="sm" disabled={saving || !note.trim()}>
          {saving && <Loader2 className="animate-spin" />}
          Añadir
        </Button>
      </div>
    </form>
  );
}
