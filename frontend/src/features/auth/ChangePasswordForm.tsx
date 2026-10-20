import { useState, type FormEvent } from "react";
import { Loader2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { authApi } from "@/services/auth";
import { PASSWORD_MIN, type Me } from "@/types/auth";

/** Cambio de la propia contraseña (también la temporal). Cierra las demás sesiones del usuario. */
export function ChangePasswordForm({
  onChanged,
  onCancel,
  cancelLabel = "Cancelar",
}: {
  onChanged: (user: Me) => void;
  onCancel?: () => void;
  cancelLabel?: string;
}) {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [repeat, setRepeat] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const tooShort = next.length > 0 && next.length < PASSWORD_MIN;
  const mismatch = repeat.length > 0 && next !== repeat;

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (tooShort || mismatch) return;
    setBusy(true);
    setError(null);
    try {
      onChanged(await authApi.changePassword(current, next));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={(e) => void submit(e)} className="grid gap-4">
      <div className="grid gap-1.5">
        <Label htmlFor="pw-current">Contraseña actual</Label>
        <Input
          id="pw-current"
          type="password"
          autoComplete="current-password"
          required
          value={current}
          onChange={(e) => setCurrent(e.target.value)}
        />
      </div>
      <div className="grid gap-1.5">
        <Label htmlFor="pw-new">Contraseña nueva</Label>
        <Input
          id="pw-new"
          type="password"
          autoComplete="new-password"
          required
          aria-invalid={tooShort}
          value={next}
          onChange={(e) => setNext(e.target.value)}
        />
        <p className={tooShort ? "text-xs text-destructive" : "text-xs text-muted-foreground"}>
          Al menos {PASSWORD_MIN} caracteres.
        </p>
      </div>
      <div className="grid gap-1.5">
        <Label htmlFor="pw-repeat">Repite la contraseña nueva</Label>
        <Input
          id="pw-repeat"
          type="password"
          autoComplete="new-password"
          required
          aria-invalid={mismatch}
          value={repeat}
          onChange={(e) => setRepeat(e.target.value)}
        />
        {mismatch && <p className="text-xs text-destructive">No coincide.</p>}
      </div>
      {error && <p className="text-sm text-destructive">{error}</p>}
      <div className="flex justify-end gap-2">
        {onCancel && (
          <Button type="button" variant="ghost" onClick={onCancel}>
            {cancelLabel}
          </Button>
        )}
        <Button type="submit" disabled={busy || !current || !next || tooShort || next !== repeat}>
          {busy && <Loader2 className="animate-spin" />}
          Cambiar contraseña
        </Button>
      </div>
    </form>
  );
}
