import { useId, useState, type FormEvent } from "react";
import { Loader2, Trash2 } from "lucide-react";
import { Link } from "react-router";

import { Badge } from "@/components/ui/badge";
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
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { defang, formatUtc } from "@/lib/utils";
import { iocsApi } from "@/services/iocs";
import type { Confidence, Ioc, Tlp } from "@/types/iocs";

import { useAuth } from "../auth/authContext";
import {
  CONFIDENCE_LABELS,
  CONFIDENCES,
  IOC_DEFANG_TYPES,
  IOC_TYPE_LABELS,
  TLP_META,
  TLPS,
} from "./iocMeta";

/** Edición de un IOC: TLP, confianza, etiquetas, notas, si es compartible, y sus avistamientos. */
export function IocDialog({
  ioc,
  onOpenChange,
  onSaved,
}: {
  ioc: Ioc | null;
  onOpenChange: (open: boolean) => void;
  onSaved: () => void;
}) {
  return (
    <Dialog open={ioc !== null} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-2xl">
        {ioc && <IocForm key={ioc.id} ioc={ioc} onSaved={onSaved} />}
      </DialogContent>
    </Dialog>
  );
}

function IocForm({ ioc, onSaved }: { ioc: Ioc; onSaved: () => void }) {
  const id = useId();
  const [tlp, setTlp] = useState<Tlp>(ioc.tlp);
  const [confidence, setConfidence] = useState<Confidence>(ioc.confidence);
  const [tags, setTags] = useState(ioc.tags.join(", "));
  const [notes, setNotes] = useState(ioc.notes ?? "");
  const [shareable, setShareable] = useState(ioc.shareable);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { can } = useAuth();
  const canWrite = can("ioc.write");
  // Borrar IOCs: admins, y analistas con el permiso «Puede borrar IOCs».
  const canDelete = can("ioc.delete");
  const shown = IOC_DEFANG_TYPES.has(ioc.type) ? defang(ioc.value) : ioc.value;

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      await iocsApi.update(ioc.id, {
        tlp,
        confidence,
        shareable,
        notes: notes.trim() || null,
        tags: tags
          .split(/[,\n]/)
          .map((t) => t.trim())
          .filter(Boolean),
      });
      onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setSubmitting(false);
    }
  }

  async function onDelete() {
    if (!window.confirm("¿Eliminar este IOC y todos sus avistamientos?")) return;
    try {
      await iocsApi.delete(ioc.id);
      onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  return (
    <form onSubmit={onSubmit} className="grid gap-4">
      <DialogHeader>
        <DialogTitle className="flex flex-wrap items-center gap-2">
          <Badge variant="secondary">{IOC_TYPE_LABELS[ioc.type]}</Badge>
          <span className="font-mono text-base break-all">{shown}</span>
        </DialogTitle>
        <DialogDescription>
          Visto por primera vez {formatUtc(ioc.first_seen)} · última {formatUtc(ioc.last_seen)}
        </DialogDescription>
      </DialogHeader>

      {/* Sin permiso para editar IOCs (lector), se ven pero no se cambian. */}
      <fieldset disabled={!canWrite} className="grid min-w-0 gap-4">
        <div className="grid gap-4 sm:grid-cols-3">
          <div className="grid gap-2">
            <Label htmlFor={`${id}-tlp`}>TLP</Label>
            <Select value={tlp} onValueChange={(v) => setTlp(v as Tlp)}>
              <SelectTrigger id={`${id}-tlp`} className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {TLPS.map((t) => (
                  <SelectItem key={t} value={t} description={TLP_META[t].description}>
                    {TLP_META[t].label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="grid gap-2">
            <Label htmlFor={`${id}-conf`}>Confianza</Label>
            <Select value={confidence} onValueChange={(v) => setConfidence(v as Confidence)}>
              <SelectTrigger id={`${id}-conf`} className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {CONFIDENCES.map((c) => (
                  <SelectItem key={c} value={c}>
                    {CONFIDENCE_LABELS[c]}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <label className="flex items-center gap-2 self-end pb-2 text-sm">
            <Switch checked={shareable} onCheckedChange={setShareable} />
            {shareable ? "Compartible" : "No compartible"}
          </label>
        </div>

        <div className="grid gap-2">
          <Label htmlFor={`${id}-tags`}>Etiquetas</Label>
          <Input
            id={`${id}-tags`}
            value={tags}
            onChange={(e) => setTags(e.target.value)}
            placeholder="Ejemplo: phishing, banco, kit-16shop"
          />
        </div>
        <div className="grid gap-2">
          <Label htmlFor={`${id}-notes`}>Notas</Label>
          <Textarea
            id={`${id}-notes`}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            rows={3}
          />
        </div>
      </fieldset>

      <div className="grid gap-2">
        <h3 className="text-sm font-medium">Visto en {ioc.sightings.length} activo(s)</h3>
        <ul className="grid max-h-48 gap-1 overflow-y-auto text-xs">
          {ioc.sightings.map((s) => (
            <li key={s.asset_id} className="flex flex-wrap items-center gap-2">
              <Link to={`/assets/${s.asset_id}`} className="font-mono text-primary hover:underline">
                {defang(s.asset_value)}
              </Link>
              {s.client_name && <span className="text-muted-foreground">{s.client_name}</span>}
              {s.context && <Badge variant="outline">{s.context}</Badge>}
              <span className="text-muted-foreground">
                {s.source === "manual" ? "Manual" : s.source} · {formatUtc(s.last_seen)}
              </span>
            </li>
          ))}
        </ul>
      </div>

      {error && <p className="text-sm text-destructive">{error}</p>}
      {(canDelete || canWrite) && (
        <DialogFooter className="sm:justify-between">
          {canDelete ? (
            <Button type="button" variant="ghost" className="text-destructive" onClick={onDelete}>
              <Trash2 /> Eliminar IOC
            </Button>
          ) : (
            <span />
          )}
          {canWrite && (
            <Button type="submit" disabled={submitting}>
              {submitting && <Loader2 className="animate-spin" />}
              Guardar
            </Button>
          )}
        </DialogFooter>
      )}
    </form>
  );
}
