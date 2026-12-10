import { useState, type FormEvent } from "react";
import {
  ChevronRight,
  FolderOpen,
  Loader2,
  MessageSquare,
  Paperclip,
  Trash2,
} from "lucide-react";
import { Link } from "react-router";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { cn, formatUtc, fromUtcInput } from "@/lib/utils";
import { casesApi } from "@/services/cases";
import type { AssetStatus } from "@/types/assets";
import type { RequestStatus, TakedownCase, TakedownRequest } from "@/types/cases";
import type { Evidence } from "@/types/evidence";

import { ASSET_STATUS_META } from "../assets/assetStatuses";
import { InlineNotes } from "../assets/InlineNotes";

import { CaseEvidence } from "./CaseEvidence";
import {
  CASE_STATUS_META,
  EVENT_KIND_LABELS,
  REQUEST_STATUS_META,
  REQUEST_STATUSES,
  ROUTE_KIND_LABELS,
} from "./caseMeta";

interface CaseCardProps {
  assetId: string;
  /** El caso del activo (`null` = no tiene; `undefined` = cargando). */
  takedownCase: TakedownCase | null | undefined;
  onChange: (updated: TakedownCase | null) => void;
  /** Aplica la sugerencia de estado del caso («Solicitado») con el cambio de estado normal. */
  onApplySuggestion: (status: AssetStatus) => Promise<void>;
  canWrite: boolean;
  /** Cambia tras una ejecución de herramienta (puede haber guardado evidencias). */
  refreshKey: unknown;
  toolNames: Record<string, string>;
}

/**
 * Caso de takedown del activo (uno por activo): sus solicitudes a cada vía, con su estado y su
 * cronología, y sus evidencias. Las solicitudes se crean desde «Vías de takedown»; aquí se siguen.
 * Las evidencias se pueden anexar aunque el caso aún no esté abierto.
 */
export function CaseCard({
  assetId,
  takedownCase,
  onChange,
  onApplySuggestion,
  canWrite,
  refreshKey,
  toolNames,
}: CaseCardProps) {
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [closing, setClosing] = useState(false);
  const [evidence, setEvidence] = useState<Evidence[]>([]);

  async function run(action: () => Promise<TakedownCase | null>) {
    setBusy(true);
    setError(null);
    try {
      onChange(await action());
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  const open = takedownCase?.status === "open";
  const suggestion = takedownCase?.status_suggestion ?? null;

  return (
    <Card>
      <CardHeader className="flex flex-row flex-wrap items-center gap-2 space-y-0">
        <CardTitle className="flex items-center gap-2 text-sm">
          <FolderOpen className="size-4 text-muted-foreground" />
          Caso
        </CardTitle>
        {takedownCase && (
          <>
            <Badge
              variant="outline"
              className={cn("border-transparent", CASE_STATUS_META[takedownCase.status].className)}
            >
              {CASE_STATUS_META[takedownCase.status].label}
            </Badge>
            <span className="text-xs text-muted-foreground">
              Abierto el {formatUtc(takedownCase.opened_at)}
              {takedownCase.actor_name && <> por {takedownCase.actor_name}</>}
              {takedownCase.closed_at && <> · cerrado el {formatUtc(takedownCase.closed_at)}</>}
            </span>
          </>
        )}
        {canWrite && takedownCase && (
          <Button
            size="sm"
            variant="outline"
            className="ml-auto h-7 text-xs"
            disabled={busy}
            onClick={() =>
              open
                ? setClosing(true)
                : void run(() => casesApi.update(assetId, { status: "open" }))
            }
          >
            {open ? "Cerrar caso" : "Reabrir caso"}
          </Button>
        )}
      </CardHeader>
      <CardContent className="grid gap-3">
        {error && <p className="text-sm text-destructive">{error}</p>}
        {takedownCase === undefined && (
          <Loader2 className="size-4 animate-spin text-muted-foreground" />
        )}

        {takedownCase === null && (
          <div className="flex flex-wrap items-center gap-3">
            <p className="text-sm text-muted-foreground">
              Sin caso. Se abre al crear la primera solicitud desde «Vías de takedown».
            </p>
            {canWrite && (
              <Button
                size="sm"
                variant="outline"
                disabled={busy}
                onClick={() => void run(() => casesApi.open(assetId))}
              >
                Abrir caso
              </Button>
            )}
          </div>
        )}

        {takedownCase && (
          <>
            {suggestion && (
              <div className="flex flex-wrap items-center gap-3 rounded-md bg-primary/10 px-3 py-2 text-sm">
                <span>
                  Ya se ha enviado una solicitud: ¿pasar el activo a «
                  {ASSET_STATUS_META[suggestion].label}»?
                </span>
                {canWrite && (
                  <Button
                    size="sm"
                    className="h-7 text-xs"
                    disabled={busy}
                    onClick={() => {
                      setBusy(true);
                      onApplySuggestion(suggestion).finally(() => setBusy(false));
                    }}
                  >
                    Marcar como {ASSET_STATUS_META[suggestion].label}
                  </Button>
                )}
              </div>
            )}
            {takedownCase.close_reason && (
              <p className="text-xs text-muted-foreground">
                Motivo del cierre: {takedownCase.close_reason}
              </p>
            )}
            <InlineNotes
              notes={takedownCase.notes}
              readOnly={!canWrite}
              onSave={async (notes) => {
                onChange(await casesApi.update(assetId, { notes }));
              }}
            />
            <h4 className="text-xs font-medium text-muted-foreground">
              Solicitudes{takedownCase.requests.length > 0 && ` (${takedownCase.requests.length})`}
            </h4>
            {takedownCase.requests.length === 0 ? (
              <p className="text-sm text-muted-foreground">
                Sin solicitudes. Créalas desde cada vía en «Vías de takedown».
              </p>
            ) : (
              <ul className="grid gap-2">
                {takedownCase.requests.map((r) => (
                  <RequestItem
                    key={r.id}
                    assetId={assetId}
                    request={r}
                    evidence={evidence}
                    canWrite={canWrite}
                    onChange={onChange}
                  />
                ))}
              </ul>
            )}
          </>
        )}

        {/* Evidencias del caso: siempre visibles (las herramientas las guardan aunque aún no haya
            caso abierto). */}
        <div className="border-t pt-3">
          <CaseEvidence
            assetId={assetId}
            refreshKey={refreshKey}
            toolNames={toolNames}
            onItemsChange={setEvidence}
          />
        </div>
      </CardContent>

      <CloseCaseDialog
        open={closing}
        onOpenChange={setClosing}
        onConfirm={async (reason) => {
          await run(() =>
            casesApi.update(assetId, { status: "closed", close_reason: reason || null }),
          );
          setClosing(false);
        }}
      />
    </Card>
  );
}

function RequestItem({
  assetId,
  request,
  evidence,
  canWrite,
  onChange,
}: {
  assetId: string;
  request: TakedownRequest;
  evidence: Evidence[];
  canWrite: boolean;
  onChange: (updated: TakedownCase) => void;
}) {
  const [expanded, setExpanded] = useState(request.status === "draft");
  const [adding, setAdding] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const meta = REQUEST_STATUS_META[request.status];
  const attached = request.evidence_ids
    .map((id) => evidence.find((e) => e.id === id))
    .filter((e): e is Evidence => e !== undefined);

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

  return (
    <li className="grid list-none gap-2 rounded-lg border p-3">
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={() => setExpanded((e) => !e)}
          className="flex min-w-0 items-center gap-2 text-left"
          aria-expanded={expanded}
        >
          <ChevronRight
            className={cn("size-4 shrink-0 transition-transform", expanded && "rotate-90")}
          />
          <Badge variant="secondary">{ROUTE_KIND_LABELS[request.route_kind]}</Badge>
          {request.provider_id ? (
            <Link
              to={`/providers?id=${request.provider_id}`}
              className="truncate text-sm font-medium hover:underline"
              onClick={(e) => e.stopPropagation()}
            >
              {request.provider_name ?? "Proveedor"}
            </Link>
          ) : (
            <span className="truncate text-sm font-medium">
              {request.provider_name ?? "Sin proveedor"}
            </span>
          )}
        </button>
        {canWrite ? (
          <Select
            value={request.status}
            onValueChange={(v) =>
              void run(() =>
                casesApi.updateRequest(assetId, request.id, { status: v as RequestStatus }),
              )
            }
            disabled={busy}
          >
            <SelectTrigger
              className={cn("ml-auto h-7 w-36 border-transparent text-xs", meta.className)}
              aria-label="Estado de la solicitud"
              title={meta.description}
            >
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {REQUEST_STATUSES.map((s) => (
                <SelectItem key={s} value={s} title={REQUEST_STATUS_META[s].description}>
                  {REQUEST_STATUS_META[s].label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        ) : (
          <Badge
            variant="outline"
            className={cn("ml-auto border-transparent", meta.className)}
            title={meta.description}
          >
            {meta.label}
          </Badge>
        )}
      </div>

      <p className="flex flex-wrap gap-x-3 gap-y-1 text-xs text-muted-foreground">
        <span className="font-mono [overflow-wrap:anywhere]">{request.channel_value}</span>
        {request.sent_at && <span>Enviada el {formatUtc(request.sent_at)}</span>}
        {request.reference && <span>Ref. {request.reference}</span>}
        {attached.length > 0 && (
          <span className="inline-flex items-center gap-1">
            <Paperclip className="size-3" />
            {attached.length}
          </span>
        )}
      </p>
      {error && <p className="text-xs text-destructive">{error}</p>}

      {expanded && (
        <div className="grid gap-3 border-t pt-3">
          {canWrite && (
            <ReferenceField
              value={request.reference}
              onSave={(reference) =>
                run(() => casesApi.updateRequest(assetId, request.id, { reference }))
              }
            />
          )}
          {request.subject && (
            <p className="text-sm">
              <span className="text-muted-foreground">Asunto: </span>
              {request.subject}
            </p>
          )}
          {request.body ? (
            <pre className="max-h-64 overflow-auto rounded-md bg-muted/40 p-3 font-sans text-sm whitespace-pre-wrap">
              {request.body}
            </pre>
          ) : (
            <p className="text-xs text-muted-foreground italic">Sin texto.</p>
          )}
          {attached.length > 0 && (
            <ul className="grid gap-1 text-xs">
              {attached.map((ev) => (
                <li key={ev.id} className="flex items-center gap-1.5">
                  <Paperclip className="size-3 text-muted-foreground" />
                  {ev.title}{" "}
                  <span className="font-mono text-muted-foreground">
                    {ev.sha256.slice(0, 16)}…
                  </span>
                </li>
              ))}
            </ul>
          )}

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
              {canWrite && request.status === "draft" && (
                <Button
                  size="sm"
                  variant="ghost"
                  className={cn("h-7 text-xs text-destructive", adding && "ml-auto")}
                  disabled={busy}
                  onClick={() => {
                    if (window.confirm("¿Borrar este borrador?")) {
                      void run(async () => {
                        await casesApi.deleteRequest(assetId, request.id);
                        return casesApi.get(assetId).then((c) => c ?? undefined);
                      });
                    }
                  }}
                >
                  <Trash2 /> Borrar borrador
                </Button>
              )}
            </div>
            {adding && (
              <EventForm
                onCancel={() => setAdding(false)}
                onSave={async (data) => {
                  await run(() => casesApi.addEvent(assetId, request.id, data));
                  setAdding(false);
                }}
              />
            )}
            <ol className="grid gap-1.5">
              {request.events.map((ev) => (
                <li key={ev.id} className="grid gap-0.5 border-l-2 pl-3 text-xs">
                  <span className="text-muted-foreground">
                    {formatUtc(ev.occurred_at)} · {EVENT_KIND_LABELS[ev.kind]}
                    {ev.actor_name && <> · {ev.actor_name}</>}
                  </span>
                  {ev.kind === "status" && ev.from_status && ev.to_status && (
                    <span>
                      {REQUEST_STATUS_META[ev.from_status].label} →{" "}
                      {REQUEST_STATUS_META[ev.to_status].label}
                    </span>
                  )}
                  {ev.kind === "created" && ev.to_status && (
                    <span>Creada como {REQUEST_STATUS_META[ev.to_status].label.toLowerCase()}</span>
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
  onSave: (data: { kind: "reply" | "note"; note: string; occurred_at: string | null }) => Promise<void>;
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

function CloseCaseDialog({
  open,
  onOpenChange,
  onConfirm,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onConfirm: (reason: string) => Promise<void>;
}) {
  const [reason, setReason] = useState("");
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Cerrar el caso</DialogTitle>
          <DialogDescription>
            Las solicitudes quedan como están. Se puede reabrir más adelante.
          </DialogDescription>
        </DialogHeader>
        <Input
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          placeholder="Motivo (opcional): retirado, falso positivo…"
          aria-label="Motivo del cierre"
          maxLength={10000}
        />
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            Cancelar
          </Button>
          <Button onClick={() => void onConfirm(reason.trim())}>Cerrar caso</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
