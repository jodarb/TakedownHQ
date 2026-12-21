import { useId, useRef, useState, type DragEvent, type FormEvent } from "react";
import { Download, FilePlus2, FileText, Loader2, MailOpen, Paperclip, Upload, X } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { cn, defangText, formatBytes, formatUtc } from "@/lib/utils";
import { assetsApi } from "@/services/assets";
import { casesApi } from "@/services/cases";
import type { TakedownCase } from "@/types/cases";
import { EVIDENCE_NOTE_MAX, EVIDENCE_TITLE_MAX, type Evidence } from "@/types/evidence";

import { useAppSettings } from "../settings/useAppSettings";
import { ToolIcon } from "../tools/ToolIcon";

/**
 * Campos a rellenar: fondo blanco (también en oscuro) para distinguirlos de la caja, y el texto
 * de ejemplo en cursiva.
 */
const FIELD =
  "border-zinc-300 bg-white text-zinc-900 shadow-sm placeholder:text-zinc-400 placeholder:italic dark:border-zinc-300 dark:bg-white dark:text-zinc-900";

/**
 * Evidencias de un caso: su listado (el correo enviado, marcado) y «Anexar evidencia», que sube
 * un fichero nuevo con título y nota o pasa al caso ficheros del activo (los que guardan las
 * herramientas). Anexar una evidencia no interpreta el fichero; el correo enviado se arrastra en
 * su propia zona («Correo enviado»).
 */
export function CaseEvidence({
  assetId,
  takedownCase,
  items,
  assetFiles,
  canWrite,
  toolNames,
  onUploaded,
  onCaseChange,
}: {
  assetId: string;
  takedownCase: TakedownCase;
  /** Evidencias del caso. */
  items: Evidence[];
  /** Ficheros del activo que aún no son de ningún caso. */
  assetFiles: Evidence[];
  canWrite: boolean;
  toolNames: Record<string, string>;
  /** Tras subir un fichero al caso (hay que recargar las evidencias). */
  onUploaded: () => void;
  /** Tras anexar ficheros del activo (devuelve el caso). */
  onCaseChange: (updated: TakedownCase) => void;
}) {
  const [mode, setMode] = useState<"upload" | "asset" | null>(null);
  return (
    <section className="grid gap-2">
      <div className="flex flex-wrap items-center gap-2">
        <h4 className="text-xs font-medium text-muted-foreground">
          Evidencias{items.length > 0 ? ` (${items.length})` : ""}
        </h4>
        {canWrite && (
          <span className="ml-auto flex gap-1">
            <Button
              size="sm"
              variant={mode === "upload" ? "secondary" : "ghost"}
              className="h-7 text-xs"
              onClick={() => setMode((m) => (m === "upload" ? null : "upload"))}
            >
              <FilePlus2 /> Anexar evidencia
            </Button>
            {assetFiles.length > 0 && (
              <Button
                size="sm"
                variant={mode === "asset" ? "secondary" : "ghost"}
                className="h-7 text-xs"
                onClick={() => setMode((m) => (m === "asset" ? null : "asset"))}
                title="Ficheros del activo que aún no son de ningún caso (p. ej. los que guardan las herramientas)"
              >
                <Paperclip /> Del activo ({assetFiles.length})
              </Button>
            )}
          </span>
        )}
      </div>
      {mode === "upload" && (
        <UploadForm
          assetId={assetId}
          caseId={takedownCase.id}
          onUploaded={() => {
            setMode(null);
            onUploaded();
          }}
        />
      )}
      {mode === "asset" && (
        <AttachAssetFiles
          assetId={assetId}
          caseId={takedownCase.id}
          files={assetFiles}
          onAttached={(updated) => {
            setMode(null);
            onCaseChange(updated);
            onUploaded();
          }}
        />
      )}
      {items.length === 0 ? (
        <p className="text-xs text-muted-foreground">Sin evidencias.</p>
      ) : (
        <ul className="grid max-h-96 gap-2 overflow-y-auto pr-1">
          {items.map((ev) => (
            <EvidenceItem
              key={ev.id}
              evidence={ev}
              toolNames={toolNames}
              email={ev.id === takedownCase.email_evidence_id}
            />
          ))}
        </ul>
      )}
    </section>
  );
}

/** Ficheros del activo que no son de ningún caso: los que guardan las herramientas (y los que
 * vuelven al activo al borrar un caso pendiente de enviar). Se anexan a un caso desde el propio caso. */
export function AssetFiles({
  items,
  toolNames,
}: {
  items: Evidence[];
  toolNames: Record<string, string>;
}) {
  return (
    <ul className="grid max-h-96 gap-2 overflow-y-auto pr-1">
      {items.map((ev) => (
        <EvidenceItem key={ev.id} evidence={ev} toolNames={toolNames} />
      ))}
    </ul>
  );
}

/** Pasa al caso ficheros del activo, marcando cuáles. */
function AttachAssetFiles({
  assetId,
  caseId,
  files,
  onAttached,
}: {
  assetId: string;
  caseId: string;
  files: Evidence[];
  onAttached: (updated: TakedownCase) => void;
}) {
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function attach() {
    setBusy(true);
    setError(null);
    try {
      onAttached(await casesApi.attachEvidence(assetId, caseId, [...picked]));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid gap-2 rounded-md border bg-muted/30 p-3">
      {files.map((ev) => (
        <label key={ev.id} className="flex items-center gap-2 text-sm">
          <Checkbox
            checked={picked.has(ev.id)}
            onCheckedChange={(checked) =>
              setPicked((prev) => {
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
      {error && <p className="text-xs text-destructive">{error}</p>}
      <div>
        <Button size="sm" disabled={busy || picked.size === 0} onClick={() => void attach()}>
          {busy ? <Loader2 className="animate-spin" /> : <Paperclip />}
          Anexar al caso
        </Button>
      </div>
    </div>
  );
}

/** Sube un fichero nuevo al caso, con título y nota. */
function UploadForm({
  assetId,
  caseId,
  onUploaded,
}: {
  assetId: string;
  caseId: string;
  onUploaded: () => void;
}) {
  const id = useId();
  const fileInput = useRef<HTMLInputElement>(null);
  // Tamaño máximo por fichero: Configuración → General.
  const maxMb = useAppSettings()?.evidence_max_mb ?? null;
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [note, setNote] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);

  function onDragOver(e: DragEvent<HTMLElement>) {
    if (!e.dataTransfer.types.includes("Files")) return;
    e.preventDefault();
    e.dataTransfer.dropEffect = "copy";
    setDragging(true);
  }

  function onDrop(e: DragEvent<HTMLElement>) {
    e.preventDefault();
    setDragging(false);
    const dropped = e.dataTransfer.files[0];
    if (!dropped) return;
    setFile(dropped);
    setError(
      e.dataTransfer.files.length > 1
        ? "Solo se sube un fichero cada vez: se ha tomado el primero."
        : null,
    );
  }

  function clearFile() {
    setFile(null);
    if (fileInput.current) fileInput.current.value = "";
  }

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!file || !title.trim()) return;
    setSubmitting(true);
    setError(null);
    try {
      await assetsApi.uploadEvidence(assetId, file, title.trim(), note.trim() || null, caseId);
      clearFile();
      setTitle("");
      setNote("");
      onUploaded();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSubmitting(false);
    }
  }

  // Se puede soltar el fichero en cualquier punto del formulario, no solo en su campo: así el
  // navegador no abre por error un fichero que caiga fuera (puede ser malicioso).
  return (
    <form
      onSubmit={onSubmit}
      onDragOver={onDragOver}
      onDragLeave={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setDragging(false);
      }}
      onDrop={onDrop}
      className="grid gap-3 rounded-md border bg-muted/30 p-3"
    >
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="grid gap-1.5">
          <Label htmlFor={`${id}-file`} className="text-xs">
            Fichero
          </Label>
          {/* Campo del fichero: muestra el elegido o el que se suelta; al pulsarlo abre el selector. */}
          <label
            htmlFor={`${id}-file`}
            className={cn(
              "flex min-h-9 cursor-pointer items-center gap-2 rounded-md border border-dashed px-3 py-1.5 text-xs",
              FIELD,
              dragging && "border-primary bg-primary/10 ring-2 ring-primary/40 dark:bg-white",
            )}
          >
            <Upload className="size-4 shrink-0 text-zinc-500" />
            {file ? (
              <span className="flex min-w-0 flex-1 items-center gap-2">
                <span className="truncate font-mono">{file.name}</span>
                <span className="shrink-0 text-zinc-500">{formatBytes(file.size)}</span>
              </span>
            ) : (
              <span className="flex-1 text-zinc-400 italic">
                {dragging
                  ? "Suelta el fichero aquí"
                  : "Arrastra un fichero o pulsa para elegirlo"}
              </span>
            )}
            {file && (
              <button
                type="button"
                onClick={(e) => {
                  e.preventDefault();
                  clearFile();
                }}
                className="shrink-0 rounded p-0.5 text-zinc-500 hover:bg-zinc-200 hover:text-zinc-900"
                aria-label="Quitar fichero"
              >
                <X className="size-3.5" />
              </button>
            )}
          </label>
          <input
            id={`${id}-file`}
            ref={fileInput}
            type="file"
            onChange={(e) => {
              setFile(e.target.files?.[0] ?? null);
              setError(null);
            }}
            className="sr-only"
          />
        </div>
        <div className="grid gap-1.5">
          <Label htmlFor={`${id}-title`} className="text-xs">
            Título
          </Label>
          <Input
            id={`${id}-title`}
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            maxLength={EVIDENCE_TITLE_MAX}
            placeholder="Ejemplo: Captura de la web falsa"
            className={FIELD}
          />
        </div>
      </div>
      <div className="grid gap-1.5">
        <Label htmlFor={`${id}-note`} className="text-xs">
          Nota <span className="font-normal text-muted-foreground">(opcional)</span>
        </Label>
        <Textarea
          id={`${id}-note`}
          value={note}
          onChange={(e) => setNote(e.target.value)}
          maxLength={EVIDENCE_NOTE_MAX}
          rows={2}
          placeholder="Ejemplo: Pide los datos de la tarjeta"
          className={FIELD}
        />
      </div>
      {error && <p className="text-xs text-destructive">{error}</p>}
      <div className="flex items-center gap-3">
        <Button type="submit" size="sm" disabled={submitting || !file || !title.trim()}>
          {submitting ? <Loader2 className="animate-spin" /> : <Upload />}
          Anexar al caso
        </Button>
        {maxMb !== null && (
          <span className="text-xs text-muted-foreground">Máximo {maxMb} MB por fichero.</span>
        )}
      </div>
    </form>
  );
}

function EvidenceItem({
  evidence: ev,
  toolNames,
  email = false,
}: {
  evidence: Evidence;
  toolNames: Record<string, string>;
  /** Es el correo enviado del caso. */
  email?: boolean;
}) {
  return (
    <li className="grid min-w-0 gap-1 rounded-md border p-3">
      <div className="flex min-w-0 items-start gap-2">
        <FileText className="mt-0.5 size-4 shrink-0 text-muted-foreground" />
        <div className="grid min-w-0 flex-1 gap-0.5">
          <span className="text-sm font-medium [overflow-wrap:anywhere]">{ev.title}</span>
          <span className="flex flex-wrap items-center gap-2">
            <span className="text-xs text-muted-foreground">
              <span className="font-mono">{formatUtc(ev.uploaded_at)}</span>
              {ev.actor_name && <> · {ev.actor_name}</>}
            </span>
            {email && (
              <Badge
                variant="outline"
                className="gap-1 border-transparent bg-primary/15 text-[11px] text-primary"
              >
                <MailOpen className="size-3" />
                Correo enviado
              </Badge>
            )}
            {ev.tool_key && (
              <Badge
                variant="outline"
                className="gap-1 border-transparent bg-info/15 text-[11px] text-info"
                title="Guardado por una herramienta, no subido a mano"
              >
                <ToolIcon toolKey={ev.tool_key} className="size-3" />
                {toolNames[ev.tool_key] ?? ev.tool_key}
              </Badge>
            )}
          </span>
        </div>
        {/* Siempre como descarga (el backend la sirve como adjunto): nunca se abre en la app. */}
        <Button asChild variant="ghost" size="sm" className="h-7 shrink-0 text-xs">
          <a href={ev.download_url} download={ev.filename} title="Descargar el fichero">
            <Download />
            Descargar
          </a>
        </Button>
      </div>
      {ev.note && (
        <p className="pl-6 text-xs whitespace-pre-wrap [overflow-wrap:anywhere]">
          {/* Las notas de las herramientas llevan URLs del sitio: siempre defanged. */}
          {ev.tool_key ? defangText(ev.note) : ev.note}
        </p>
      )}
      <p className="flex flex-wrap gap-x-3 pl-6 font-mono text-xs text-muted-foreground">
        <span className="[overflow-wrap:anywhere]">{ev.filename}</span>
        <span>{formatBytes(ev.size)}</span>
        <span title={`SHA-256: ${ev.sha256}`}>sha256:{ev.sha256.slice(0, 12)}…</span>
      </p>
    </li>
  );
}
