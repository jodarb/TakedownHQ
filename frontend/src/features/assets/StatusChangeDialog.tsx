import { useContext, useId, useState, type FormEvent } from "react";
import { ArrowRight, Loader2 } from "lucide-react";

import { Button } from "@/components/ui/button";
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
import type { AssetRead, AssetStatus } from "@/types/assets";

import { DirectEgressContext } from "../tools/directEgress";
import { AssetStatusBadge } from "./AssetStatusBadge";
import { ASSET_STATUS_META } from "./assetStatuses";

/** Máximo de la nota de un cambio de estado (STATUS_NOTE_MAX en backend/app/schemas/asset.py). */
export const STATUS_NOTE_MAX = 500;

interface StatusChangeDialogProps {
  asset: AssetRead;
  /** Estado al que se quiere pasar; `null` = cerrada. */
  to: AssetStatus | null;
  onOpenChange: (open: boolean) => void;
  onChanged: (updated: AssetRead) => void;
}

/**
 * Confirmación de un cambio de estado elegido en el diagrama del ciclo de vida, con una nota
 * opcional. Usa el mismo cambio de estado que «Cambiar estado» (`DirectEgressContext.changeStatus`),
 * con sus preguntas: herramientas por la IP del servidor, apagar las periódicas y cerrar el caso.
 */
export function StatusChangeDialog({ asset, to, onOpenChange, onChanged }: StatusChangeDialogProps) {
  const [submitting, setSubmitting] = useState(false);
  return (
    <Dialog
      open={to !== null}
      // Mientras se confirma (y quizá pregunta otra ventana encima), no se cierra por fuera.
      onOpenChange={(open) => !submitting && onOpenChange(open)}
    >
      <DialogContent className="sm:max-w-md">
        {to && (
          <StatusChangeForm
            key={to}
            asset={asset}
            to={to}
            submitting={submitting}
            setSubmitting={setSubmitting}
            onCancel={() => onOpenChange(false)}
            onChanged={onChanged}
          />
        )}
      </DialogContent>
    </Dialog>
  );
}

function StatusChangeForm({
  asset,
  to,
  submitting,
  setSubmitting,
  onCancel,
  onChanged,
}: {
  asset: AssetRead;
  to: AssetStatus;
  submitting: boolean;
  setSubmitting: (value: boolean) => void;
  onCancel: () => void;
  onChanged: (updated: AssetRead) => void;
}) {
  const id = useId();
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  const egress = useContext(DirectEgressContext);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const updated = await egress.changeStatus(asset, { status: to, note: note.trim() || null });
      setSubmitting(false);
      // Cancelado en la pregunta de las herramientas: la ventana sigue abierta.
      if (updated) onChanged(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setSubmitting(false);
    }
  }

  return (
    <form onSubmit={onSubmit} className="grid gap-4">
      <DialogHeader>
        <DialogTitle>Pasar a «{ASSET_STATUS_META[to].label}»</DialogTitle>
        <DialogDescription>{ASSET_STATUS_META[to].description}.</DialogDescription>
      </DialogHeader>
      <div className="flex items-center gap-2 text-sm">
        <AssetStatusBadge status={asset.status} />
        <ArrowRight className="size-4 text-muted-foreground" />
        <AssetStatusBadge status={to} />
      </div>
      <div className="grid gap-1.5">
        <Label htmlFor={`${id}-note`}>
          Nota <span className="font-normal text-muted-foreground">(opcional)</span>
        </Label>
        <Input
          id={`${id}-note`}
          value={note}
          onChange={(e) => setNote(e.target.value)}
          maxLength={STATUS_NOTE_MAX}
          placeholder="P. ej. ticket #1234"
          className="border-note-border bg-note text-note-foreground shadow-sm placeholder:text-note-foreground/55 dark:bg-note"
          autoFocus
        />
        <p
          className={`text-right font-mono text-xs ${
            note.length >= STATUS_NOTE_MAX ? "text-warning" : "text-muted-foreground"
          }`}
        >
          {note.length} / {STATUS_NOTE_MAX}
        </p>
      </div>
      {error && <p className="text-sm text-destructive">{error}</p>}
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onCancel} disabled={submitting}>
          Cancelar
        </Button>
        <Button type="submit" disabled={submitting}>
          {submitting && <Loader2 className="animate-spin" />}
          Cambiar estado
        </Button>
      </DialogFooter>
    </form>
  );
}
