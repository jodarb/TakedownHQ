import { useState, type KeyboardEvent } from "react";
import { Loader2, Pencil } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

interface InlineTextProps {
  value: string | null;
  onSave: (value: string | null) => Promise<void>;
  ariaLabel: string;
  maxLength: number;
  placeholder?: string;
  /** Texto cuando está vacío (editable). */
  emptyLabel: string;
  /** Sin permiso para editarlo: solo se muestra. */
  readOnly?: boolean;
}

/** Texto de una línea editable al pulsarlo (como las fechas). Vaciarlo lo borra. */
export function InlineText({
  value,
  onSave,
  ariaLabel,
  maxLength,
  placeholder,
  emptyLabel,
  readOnly = false,
}: InlineTextProps) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (readOnly) {
    return value ? (
      <span className="text-sm [overflow-wrap:anywhere]">{value}</span>
    ) : (
      <span className="text-muted-foreground">—</span>
    );
  }

  function start() {
    setDraft(value ?? "");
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

  function onKeyDown(e: KeyboardEvent<HTMLInputElement>) {
    if (e.key === "Escape") setEditing(false);
    if (e.key === "Enter") void save();
  }

  if (editing) {
    return (
      <div className="grid gap-2">
        <Input
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={onKeyDown}
          maxLength={maxLength}
          placeholder={placeholder}
          autoFocus
          aria-label={ariaLabel}
          className="h-8 text-sm"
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
      className="group -mx-1.5 flex min-w-0 items-center gap-2 rounded-md px-1.5 py-0.5 text-left hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
      aria-label={ariaLabel}
    >
      {value ? (
        <span className="min-w-0 text-sm [overflow-wrap:anywhere]">{value}</span>
      ) : (
        <span className="text-sm text-muted-foreground italic">{emptyLabel}</span>
      )}
      <Pencil className="size-3.5 shrink-0 text-muted-foreground opacity-0 group-hover:opacity-100 group-focus-visible:opacity-100" />
    </button>
  );
}
