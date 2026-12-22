import { useContext, useState, type FormEvent, type ReactNode } from "react";
import {
  Building2,
  CheckCircle2,
  Coins,
  Fingerprint,
  ListChecks,
  Loader2,
  NotebookPen,
  Paperclip,
  Repeat,
  TimerOff,
  Trash2,
  X,
} from "lucide-react";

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
import { Textarea } from "@/components/ui/textarea";
import { defang } from "@/lib/utils";
import { assetsApi } from "@/services/assets";
import { toolsApi } from "@/services/tools";
import type { AssetNature, AssetRead, AssetStatus } from "@/types/assets";
import type { Perm } from "@/types/auth";
import { BULK_NOTE_MAX, type BulkResult } from "@/types/bulk";
import type { ClientRead } from "@/types/clients";

import { useAuth } from "../auth/authContext";
import { useAppSettings } from "../settings/useAppSettings";
import { CLOSURE_STATUSES, DirectEgressContext } from "../tools/directEgress";
import { inactivityText } from "../tools/periodic";
import { ASSET_NATURES, ASSET_NATURE_META } from "./assetNatures";
import { ASSET_STATUSES, ASSET_STATUS_META } from "./assetStatuses";

type Action =
  | "status"
  | "client"
  | "nature"
  | "credit"
  | "note"
  | "evidence"
  | "periodic_off"
  | "periodic_on"
  | "delete";

const NONE = "none";
/** Máximos de la nota del cambio de estado y de la evidencia (schemas del backend). */
const STATUS_NOTE_MAX = 500;
const EVIDENCE_TITLE_MAX = 200;
const EVIDENCE_NOTE_MAX = 2000;
/** Palabra que hay que escribir para confirmar la eliminación. */
const DELETE_WORD = "ELIMINAR";

/** Permiso que pide cada acción (core/permissions.py); sin él, el botón no aparece. */
const ACTION_PERM: Record<Action, Perm> = {
  status: "asset.write",
  client: "asset.write",
  nature: "asset.write",
  credit: "asset.write",
  note: "asset.write",
  evidence: "asset.write",
  periodic_off: "tool.run",
  periodic_on: "tool.run",
  delete: "asset.delete",
};

const TITLES: Record<Action, string> = {
  status: "Cambiar estado",
  client: "Asignar cliente",
  nature: "Cambiar naturaleza",
  credit: "Consumo de crédito",
  note: "Añadir nota",
  evidence: "Adjuntar evidencia",
  periodic_off: "Apagar periódicas",
  periodic_on: "Reanudar periódicas",
  delete: "Eliminar activos",
};

/**
 * Barra de acciones en masa sobre los activos seleccionados en la lista: estado, cliente,
 * naturaleza, consumo de crédito (solo con los créditos activados), nota, evidencia y eliminación. Cada acción se confirma en un diálogo que, al
 * terminar, resume a cuántos se aplicó y cuáles se omitieron o fallaron.
 */
export function BulkActionsBar({
  selected,
  clients,
  onDone,
  onClear,
}: {
  selected: AssetRead[];
  clients: ClientRead[];
  /** Tras aplicar una acción (recargar la lista y vaciar la selección). */
  onDone: () => void;
  onClear: () => void;
}) {
  const [action, setAction] = useState<Action | null>(null);
  const [result, setResult] = useState<BulkResult | null>(null);
  const { can } = useAuth();
  const n = selected.length;

  function close() {
    if (result) onDone();
    setAction(null);
    setResult(null);
  }

  const STYLES: Partial<Record<Action, string>> = {
    delete: "border-destructive/50 text-destructive hover:bg-destructive/10",
    // Botón de seguridad: parar ya todo lo periódico sobre estos activos.
    periodic_off: "border-warning/60 text-warning hover:bg-warning/10",
  };
  const button = (a: Action, icon: ReactNode) =>
    can(ACTION_PERM[a]) && (
      <Button
        size="sm"
        variant={STYLES[a] ? "outline" : "secondary"}
        className={STYLES[a] ?? ""}
        onClick={() => setAction(a)}
      >
        {icon}
        {TITLES[a]}
      </Button>
    );

  return (
    <div className="flex flex-wrap items-center gap-2 border-b bg-primary/5 px-3 py-2">
      <span className="flex items-center gap-1.5 text-sm font-medium">
        <ListChecks className="size-4 text-primary" />
        {n.toLocaleString("es-ES")} {n === 1 ? "seleccionado" : "seleccionados"}
      </span>
      {button("status", <CheckCircle2 />)}
      {button("client", <Building2 />)}
      {button("nature", <Fingerprint />)}
      {/* Con los créditos activados, el backend envía los de cada cliente que los tiene. */}
      {clients.some((c) => c.credits) && button("credit", <Coins />)}
      {button("note", <NotebookPen />)}
      {button("evidence", <Paperclip />)}
      {button("periodic_off", <TimerOff />)}
      {button("periodic_on", <Repeat />)}
      {button("delete", <Trash2 />)}
      <Button size="sm" variant="ghost" className="ml-auto" onClick={onClear}>
        <X /> Quitar selección
      </Button>

      <Dialog open={action !== null} onOpenChange={(open) => !open && close()}>
        <DialogContent className="sm:max-w-lg">
          {action && (
            <>
              <DialogHeader>
                <DialogTitle>{TITLES[action]}</DialogTitle>
                <DialogDescription>
                  {n.toLocaleString("es-ES")} {n === 1 ? "activo seleccionado" : "activos seleccionados"}
                  .
                </DialogDescription>
              </DialogHeader>
              {result ? (
                <ResultView result={result} action={action} onClose={close} />
              ) : (
                <ActionForm
                  action={action}
                  selected={selected}
                  clients={clients}
                  onCancel={close}
                  onResult={setResult}
                />
              )}
            </>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}

function ActionForm({
  action,
  selected,
  clients,
  onCancel,
  onResult,
}: {
  action: Action;
  selected: AssetRead[];
  clients: ClientRead[];
  onCancel: () => void;
  onResult: (result: BulkResult) => void;
}) {
  const egress = useContext(DirectEgressContext);
  // Tamaño máximo de las evidencias: Configuración → General.
  const appSettings = useAppSettings();
  const maxMb = appSettings?.evidence_max_mb ?? null;
  const [status, setStatus] = useState<AssetStatus | null>(null);
  const [clientId, setClientId] = useState<string | null>(null);
  const { seesUnassigned } = useAuth();
  const [nature, setNature] = useState<string | null>(null);
  const [credit, setCredit] = useState<"counts" | "exempt" | null>(null);
  const [text, setText] = useState("");
  const [title, setTitle] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [confirmWord, setConfirmWord] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const ids = selected.map((a) => a.id);
  const ready = {
    status: status !== null,
    client: clientId !== null,
    nature: nature !== null,
    credit: credit !== null,
    note: text.trim().length > 0,
    evidence: file !== null && title.trim().length > 0,
    periodic_off: true,
    periodic_on: true,
    delete: confirmWord.trim().toUpperCase() === DELETE_WORD,
  }[action];

  async function run(): Promise<BulkResult | null> {
    switch (action) {
      case "status": {
        if (!status) return null;
        // Si el nuevo estado lanzaría herramientas por la IP del servidor, se pregunta una vez.
        const choice = await egress.confirmAuto(
          [...new Set(selected.map((a) => a.type))],
          { kind: "status", status },
          `${selected.length} activos`,
        );
        if (choice === "cancel") return null;
        const result = await assetsApi.bulk.status(
          { ids, status, note: text.trim() || null },
          choice === "allow",
        );
        // Estado de cierre: si alguno tiene periódicas (en marcha o apagadas por inactividad, que
        // el cambio de estado reanuda), se pregunta una vez si apagarlas.
        if (CLOSURE_STATUSES.includes(status)) {
          const withSchedules = selected.filter((a) =>
            a.schedules.some((s) => s.active || s.stopped_reason === "inactivity"),
          );
          if (withSchedules.length > 0) {
            const tools = await toolsApi.list();
            const names = [
              ...new Set(
                withSchedules.flatMap((a) =>
                  a.schedules.map((s) => tools.find((t) => t.key === s.tool_key)?.name ?? s.tool_key),
                ),
              ),
            ];
            const off = await egress.confirmClosure(
              `${withSchedules.length} activos`,
              status,
              names,
            );
            if (off) {
              for (const a of withSchedules) await assetsApi.stopSchedules(a.id, "closure");
            }
          }
        }
        return result;
      }
      case "client":
        return assetsApi.bulk.patch({ ids, client_id: clientId === NONE ? null : clientId });
      case "nature":
        return assetsApi.bulk.patch({ ids, nature: nature === NONE ? null : (nature as AssetNature) });
      case "credit":
        return assetsApi.bulk.patch({ ids, credit_exempt: credit === "exempt" });
      case "note":
        return assetsApi.bulk.patch({ ids, note: text.trim() });
      case "evidence":
        return file ? assetsApi.bulk.evidence(ids, file, title.trim(), text.trim() || null) : null;
      case "periodic_off":
        return assetsApi.bulk.periodic(ids, false);
      case "periodic_on":
        return assetsApi.bulk.periodic(ids, true);
      case "delete":
        return assetsApi.bulk.remove(ids);
    }
  }

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!ready) return;
    setSubmitting(true);
    setError(null);
    try {
      const result = await run();
      if (result) onResult(result);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <form onSubmit={onSubmit} className="grid gap-4">
      {action === "status" && (
        <>
          <Field label="Nuevo estado">
            <Select value={status ?? ""} onValueChange={(v) => setStatus(v as AssetStatus)}>
              <SelectTrigger className="w-full" aria-label="Nuevo estado">
                <SelectValue placeholder="Elige un estado…">
                  {status ? ASSET_STATUS_META[status].label : undefined}
                </SelectValue>
              </SelectTrigger>
              <SelectContent>
                {ASSET_STATUSES.map((s) => (
                  <SelectItem key={s} value={s} description={ASSET_STATUS_META[s].description}>
                    {ASSET_STATUS_META[s].label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </Field>
          <Field label="Nota del cambio (opcional)">
            <Input
              value={text}
              onChange={(e) => setText(e.target.value)}
              maxLength={STATUS_NOTE_MAX}
              placeholder="p. ej. ticket #1234"
            />
          </Field>
          <p className="text-xs text-muted-foreground">
            Se anota en el historial de cada activo. Los que ya estén en ese estado se omiten.
          </p>
        </>
      )}

      {action === "client" && (
        <Field label="Cliente">
          <Select value={clientId ?? ""} onValueChange={setClientId}>
            <SelectTrigger className="w-full" aria-label="Cliente">
              <SelectValue placeholder="Elige un cliente…" />
            </SelectTrigger>
            <SelectContent>
              {seesUnassigned && <SelectItem value={NONE}>Sin cliente</SelectItem>}
              {clients.map((c) => (
                <SelectItem key={c.id} value={c.id}>
                  {c.name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </Field>
      )}

      {action === "nature" && (
        <Field label="Naturaleza">
          <Select value={nature ?? ""} onValueChange={setNature}>
            <SelectTrigger className="w-full" aria-label="Naturaleza">
              <SelectValue placeholder="Elige una naturaleza…">
                {nature
                  ? nature === NONE
                    ? "Sin determinar"
                    : ASSET_NATURE_META[nature as AssetNature].label
                  : undefined}
              </SelectValue>
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={NONE}>Sin determinar</SelectItem>
              {ASSET_NATURES.map((n) => (
                <SelectItem key={n} value={n} description={ASSET_NATURE_META[n].description}>
                  {ASSET_NATURE_META[n].label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </Field>
      )}

      {action === "credit" && (
        <Field label="Consumo de crédito">
          <Select
            value={credit ?? ""}
            onValueChange={(v) => setCredit(v as "counts" | "exempt")}
          >
            <SelectTrigger className="w-full" aria-label="Consumo de crédito">
              <SelectValue placeholder="Elige…">
                {credit
                  ? credit === "exempt"
                    ? "No consume crédito"
                    : "Consume crédito"
                  : undefined}
              </SelectValue>
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="counts" description="Gasta un crédito de su cliente.">
                Consume crédito
              </SelectItem>
              <SelectItem
                value="exempt"
                description="Tras analizarlos, no deben gastar un crédito de su cliente."
              >
                No consume crédito
              </SelectItem>
            </SelectContent>
          </Select>
        </Field>
      )}

      {action === "note" && (
        <Field label="Nota">
          <Textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            maxLength={BULK_NOTE_MAX}
            rows={4}
            placeholder="p. ej. Denunciado al registrador en el lote del 15/10"
          />
          <p className="text-xs text-muted-foreground">
            Se añade al final de las notas de cada activo, con la fecha. No borra lo que ya hubiera.
          </p>
        </Field>
      )}

      {action === "evidence" && (
        <>
          <Field label="Fichero">
            <Input type="file" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
          </Field>
          <Field label="Título">
            <Input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              maxLength={EVIDENCE_TITLE_MAX}
              placeholder="p. ej. Correo de phishing que enlaza a todos"
            />
          </Field>
          <Field label="Nota (opcional)">
            <Textarea
              value={text}
              onChange={(e) => setText(e.target.value)}
              maxLength={EVIDENCE_NOTE_MAX}
              rows={3}
            />
          </Field>
          <p className="text-xs text-muted-foreground">
            Se guarda una copia como evidencia de cada activo{maxMb !== null && ` (máx. ${maxMb} MB)`}.
          </p>
        </>
      )}

      {action === "periodic_off" && (
        <div className="grid gap-2 rounded-md border border-warning/40 bg-warning/10 p-3 text-sm">
          <p>
            Se apagan las periódicas en marcha de estos activos y se cancelan sus ejecuciones
            periódicas en cola que aún no hayan empezado (las que ya estén en curso terminan).
          </p>
          <p className="text-muted-foreground">
            No cambia la configuración de las herramientas ni afecta a otros activos. La ejecución
            manual sigue disponible, y un disparador en modo periódico (p. ej. un cambio de estado)
            puede volver a arrancarlas. Se deshace con «Reanudar periódicas».
          </p>
        </div>
      )}

      {action === "periodic_on" && (
        <p className="text-sm text-muted-foreground">
          Se reanudan las periódicas apagadas de estos activos (a mano, al cerrarlos o por{" "}
          {inactivityText(appSettings?.schedule_inactivity_days)}). La siguiente ejecución de cada una, dentro de su intervalo.
        </p>
      )}

      {action === "delete" && (
        <div className="grid gap-3">
          <div className="rounded-md border border-destructive/40 bg-destructive/10 p-3 text-sm">
            Se eliminarán con todo lo suyo: historial, ejecuciones de herramientas, capturas,
            evidencias y sus avistamientos de IOCs (los IOCs que no estén en otros activos también
            se borran). <span className="font-medium">No se puede deshacer.</span>
          </div>
          <ul className="max-h-32 overflow-y-auto font-mono text-xs text-muted-foreground">
            {selected.slice(0, 50).map((a) => (
              <li key={a.id} className="truncate">
                {defang(a.value)}
              </li>
            ))}
            {selected.length > 50 && <li>y {selected.length - 50} más</li>}
          </ul>
          <Field label={`Escribe ${DELETE_WORD} para confirmar`}>
            <Input
              value={confirmWord}
              onChange={(e) => setConfirmWord(e.target.value)}
              autoComplete="off"
              aria-label={`Escribe ${DELETE_WORD} para confirmar`}
            />
          </Field>
        </div>
      )}

      {error && <p className="text-sm text-destructive">{error}</p>}
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onCancel}>
          Cancelar
        </Button>
        <Button
          type="submit"
          variant={action === "delete" ? "destructive" : "default"}
          disabled={!ready || submitting}
        >
          {submitting && <Loader2 className="animate-spin" />}
          {action === "delete"
            ? `Eliminar ${selected.length}`
            : `Aplicar a ${selected.length}`}
        </Button>
      </DialogFooter>
    </form>
  );
}

function ResultView({
  result,
  action,
  onClose,
}: {
  result: BulkResult;
  action: Action;
  onClose: () => void;
}) {
  return (
    <div className="grid gap-3 text-sm">
      <p className="flex items-center gap-2 font-medium">
        <CheckCircle2 className="size-4 text-success" />
        {action === "delete" ? "Eliminados" : "Aplicado a"} {result.applied.toLocaleString("es-ES")}{" "}
        {result.applied === 1 ? "activo" : "activos"}.
      </p>
      <ItemList title="Omitidos" items={result.skipped} />
      <ItemList title="No se pudo aplicar" items={result.failed} destructive />
      {result.cancelled_runs > 0 && (
        <p className="text-muted-foreground">
          Canceladas {result.cancelled_runs}{" "}
          {result.cancelled_runs === 1 ? "ejecución pendiente" : "ejecuciones pendientes"}.
        </p>
      )}
      {result.missing.length > 0 && (
        <p className="text-muted-foreground">
          {result.missing.length} ya no existían (eliminados mientras tanto).
        </p>
      )}
      <DialogFooter>
        <Button onClick={onClose}>Cerrar</Button>
      </DialogFooter>
    </div>
  );
}

function ItemList({
  title,
  items,
  destructive = false,
}: {
  title: string;
  items: BulkResult["skipped"];
  destructive?: boolean;
}) {
  if (items.length === 0) return null;
  return (
    <div className="grid gap-1">
      <p className={destructive ? "font-medium text-destructive" : "font-medium"}>
        {title} ({items.length})
      </p>
      <ul className="max-h-40 overflow-y-auto text-xs">
        {items.map((i) => (
          <li key={i.id} className="flex gap-2">
            <span className="truncate font-mono">{defang(i.value)}</span>
            <span className="shrink-0 text-muted-foreground">{i.detail}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="grid gap-1.5">
      <Label>{label}</Label>
      {children}
    </div>
  );
}
