import { useState, type KeyboardEvent } from "react";
import { Loader2, Pencil } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { formatUtc, fromUtcInput, toUtcInput } from "@/lib/utils";

interface InlineDateTimeProps {
  /** ISO 8601 (UTC) o null si no hay fecha. */
  iso: string | null;
  onSave: (iso: string | null) => Promise<void>;
  ariaLabel: string;
  /** Sin permiso para editarla: solo se muestra. */
  readOnly?: boolean;
}

/** Fecha en UTC editable al pulsarla (como las notas). Vaciar el campo la borra. */
export function InlineDateTime({ iso, onSave, ariaLabel, readOnly = false }: InlineDateTimeProps) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (readOnly) {
    return iso ? (
      <span className="font-mono text-xs whitespace-nowrap">{formatUtc(iso)}</span>
    ) : (
      <span className="text-muted-foreground">—</span>
    );
  }

  function start() {
    setDraft(toUtcInput(iso));
    setError(null);
    setEditing(true);
  }

  async function save() {
    setSaving(true);
    setError(null);
    try {
      await onSave(fromUtcInput(draft));
      setEditing(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSaving(false);
    }
  }

  function onKeyDown(e: KeyboardEvent<HTMLInputElement>) {
    if (e.key === "Escape") setEditing(false);
    if (e.key === "Enter") void save();
  }

  if (editing) {
    return (
      <div className="grid gap-2">
        <Input
          type="datetime-local"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={onKeyDown}
          autoFocus
          aria-label={ariaLabel}
          className="h-8 w-fit font-mono text-xs"
        />
        {error && <p className="text-xs text-destructive">{error}</p>}
        <div className="flex flex-wrap items-center gap-2">
          <Button size="sm" onClick={() => void save()} disabled={saving}>
            {saving && <Loader2 className="animate-spin" />}
            Guardar
          </Button>
          <Button size="sm" variant="ghost" onClick={() => setEditing(false)} disabled={saving}>
            Cancelar
          </Button>
          <span className="text-xs text-muted-foreground">Intro para guardar · Esc para cancelar</span>
        </div>
      </div>
    );
  }

  return (
    <button
      type="button"
      onClick={start}
      className="group -mx-1.5 flex items-center gap-2 rounded-md px-1.5 py-0.5 text-left hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
      aria-label={ariaLabel}
    >
      {iso ? (
        <span className="font-mono text-xs whitespace-nowrap">{formatUtc(iso)}</span>
      ) : (
        <span className="text-sm text-muted-foreground italic">Añadir fecha…</span>
      )}
      <Pencil className="size-3.5 shrink-0 text-muted-foreground opacity-0 group-hover:opacity-100 group-focus-visible:opacity-100" />
    </button>
  );
}
