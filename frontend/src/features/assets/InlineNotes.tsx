import { useState, type KeyboardEvent } from "react";
import { Loader2, Pencil } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";

interface InlineNotesProps {
  notes: string | null;
  onSave: (notes: string | null) => Promise<void>;
  /** Sin permiso para editarlas: solo se muestran. */
  readOnly?: boolean;
}

/** Notas del activo: siempre visibles (aunque estén vacías) y editables al pulsarlas. */
export function InlineNotes({ notes, onSave, readOnly = false }: InlineNotesProps) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (readOnly) {
    return notes ? (
      <p className="text-sm whitespace-pre-wrap [overflow-wrap:anywhere]">{notes}</p>
    ) : (
      <p className="text-sm text-muted-foreground italic">Sin notas</p>
    );
  }

  function start() {
    setDraft(notes ?? "");
    setError(null);
    setEditing(true);
  }

  async function save() {
    setSaving(true);
    setError(null);
    try {
      await onSave(draft.trim() || null);
      setEditing(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSaving(false);
    }
  }

  function onKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Escape") setEditing(false);
    if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) void save();
  }

  if (editing) {
    return (
      <div className="grid gap-2">
        <Textarea
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={onKeyDown}
          rows={4}
          autoFocus
          placeholder="Contexto, origen de la detección, observaciones…"
          aria-label="Notas del activo"
        />
        {error && <p className="text-xs text-destructive">{error}</p>}
        <div className="flex items-center gap-2">
          <Button size="sm" onClick={() => void save()} disabled={saving}>
            {saving && <Loader2 className="animate-spin" />}
            Guardar
          </Button>
          <Button size="sm" variant="ghost" onClick={() => setEditing(false)} disabled={saving}>
            Cancelar
          </Button>
          <span className="text-xs text-muted-foreground">
            Ctrl/⌘ + Intro para guardar · Esc para cancelar
          </span>
        </div>
      </div>
    );
  }

  return (
    <button
      type="button"
      onClick={start}
      className="group -mx-1.5 flex w-full items-start gap-2 rounded-md px-1.5 py-0.5 text-left hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
      aria-label="Editar notas"
    >
      {notes ? (
        <span className="min-w-0 flex-1 text-sm whitespace-pre-wrap [overflow-wrap:anywhere]">{notes}</span>
      ) : (
        <span className="flex-1 text-sm text-muted-foreground italic">Añadir notas…</span>
      )}
      <Pencil className="mt-0.5 size-3.5 shrink-0 text-muted-foreground opacity-0 group-hover:opacity-100 group-focus-visible:opacity-100" />
    </button>
  );
}
