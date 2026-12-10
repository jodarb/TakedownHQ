import { useEffect, useId, useRef, useState, type DragEvent, type FormEvent } from "react";
import { Download, FileText, Loader2, Upload, X } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { cn, defangText, formatBytes, formatUtc } from "@/lib/utils";
import { assetsApi } from "@/services/assets";
import { EVIDENCE_NOTE_MAX, EVIDENCE_TITLE_MAX, type Evidence } from "@/types/evidence";

import { useCan } from "../auth/authContext";
import { useAppSettings } from "../settings/useAppSettings";
import { ToolIcon } from "../tools/ToolIcon";

/**
 * Campos a rellenar: fondo blanco (también en oscuro) para distinguirlos de la caja, y el texto
 * de ejemplo en cursiva.
 */
const FIELD =
  "border-zinc-300 bg-white text-zinc-900 shadow-sm placeholder:text-zinc-400 placeholder:italic dark:border-zinc-300 dark:bg-white dark:text-zinc-900";

/**
 * Evidencias del caso, dentro de la caja «Caso» (CaseCard): subida de un fichero con título y nota,
 * y debajo el listado de lo subido (de lo más reciente a lo más antiguo) con scroll propio. Incluye
 * los ficheros que guardan las herramientas (p. ej. «Contenido descargable»), marcados con la
 * herramienta. Se guardan por activo (`/assets/{id}/evidence`): con un caso por activo, son las del
 * caso, y existen aunque el caso aún no se haya abierto.
 */
export function CaseEvidence({
  assetId,
  refreshKey,
  toolNames,
  onItemsChange,
}: {
  assetId: string;
  /** Cambia tras una ejecución de herramienta (puede haber guardado evidencias). */
  refreshKey?: unknown;
  toolNames: Record<string, string>;
  /** Evidencias cargadas (para adjuntarlas a las solicitudes del caso). */
  onItemsChange?: (items: Evidence[]) => void;
}) {
  const id = useId();
  const fileInput = useRef<HTMLInputElement>(null);
  // Tamaño máximo por fichero: Configuración → General.
  const maxMb = useAppSettings()?.evidence_max_mb ?? null;
  const [items, setItems] = useState<Evidence[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [note, setNote] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const canWrite = useCan("asset.write");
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

  useEffect(() => {
    let cancelled = false;
    assetsApi
      .evidence(assetId)
      .then((res) => {
        if (!cancelled) setItems(res);
      })
      .catch((err: unknown) => {
        if (!cancelled) setLoadError(err instanceof Error ? err.message : String(err));
      });
    return () => {
      cancelled = true;
    };
  }, [assetId, refreshKey]);

  useEffect(() => {
    if (items) onItemsChange?.(items);
  }, [items, onItemsChange]);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!file || !title.trim()) return;
    setSubmitting(true);
    setError(null);
    try {
      const created = await assetsApi.uploadEvidence(
        assetId,
        file,
        title.trim(),
        note.trim() || null,
      );
      setItems((prev) => [created, ...(prev ?? [])]);
      setFile(null);
      setTitle("");
      setNote("");
      clearFile();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <section className="grid gap-3">
      <h4 className="text-xs font-medium text-muted-foreground">
        Evidencias{items && items.length > 0 ? ` (${items.length})` : ""}
      </h4>
        {/* Se puede soltar el fichero en cualquier punto del formulario, no solo en su campo: así
            el navegador no abre por error un fichero que caiga fuera (puede ser malicioso). Sin
            permiso para editar el activo (lector), no hay formulario. */}
        {canWrite && (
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
                Subir evidencia
              </Button>
              {maxMb !== null && (
                <span className="text-xs text-muted-foreground">Máximo {maxMb} MB por fichero.</span>
              )}
            </div>
          </form>
        )}

        {loadError && <p className="text-sm text-destructive">{loadError}</p>}
        {!items && !loadError && <Loader2 className="size-4 animate-spin text-muted-foreground" />}
        {items?.length === 0 && (
          <p className="text-sm text-muted-foreground">Aún no hay evidencias.</p>
        )}
        {items && items.length > 0 && (
          // Altura limitada: el listado hace scroll por dentro en vez de alargar la página.
          <ul className="grid max-h-96 gap-2 overflow-y-auto pr-1">
            {items.map((ev) => (
              <EvidenceItem key={ev.id} evidence={ev} toolNames={toolNames} />
            ))}
          </ul>
        )}
    </section>
  );
}

function EvidenceItem({
  evidence: ev,
  toolNames,
}: {
  evidence: Evidence;
  toolNames: Record<string, string>;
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
