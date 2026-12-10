import { useId, useState, type FormEvent } from "react";
import { Download } from "lucide-react";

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
import { auditApi, type DownloadLog } from "@/services/auth";

import { AUDIT_TABS, TAB_META, type AuditTab } from "./auditMeta";

const TAB_LOG: Record<AuditTab, DownloadLog> = {
  actividad: "activity",
  admin: "admin",
  usuarios: "users",
  acceso: "access",
};
const ALL_LOGS = "todos";

interface DownloadLogsDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** Registro elegido al abrir: el de la pestaña en la que se está. */
  tab: AuditTab;
}

/**
 * Descarga de los registros completos o de un rango de tiempo, sin los filtros de la vista ni
 * límite de líneas (`GET /audit/download`): el de acceso en formato de Apache, los demás en JSON
 * Lines y «Todos» en un ZIP con los cuatro.
 */
export function DownloadLogsDialog({ open, onOpenChange, tab }: DownloadLogsDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-lg">
        {open && <DownloadLogsForm tab={tab} onDone={() => onOpenChange(false)} />}
      </DialogContent>
    </Dialog>
  );
}

function DownloadLogsForm({ tab, onDone }: { tab: AuditTab; onDone: () => void }) {
  const id = useId();
  const [log, setLog] = useState<string>(tab);
  const [period, setPeriod] = useState<"full" | "range">("full");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");

  // Los campos son fecha y hora sin zona (datetime-local): se interpretan como UTC.
  const iso = (v: string) => (v ? new Date(`${v}:00Z`).toISOString() : undefined);
  const since = period === "range" ? iso(from) : undefined;
  const until = period === "range" ? iso(to) : undefined;
  const rangeError =
    period === "range" && !since && !until
      ? "Indica al menos el inicio o el fin del rango."
      : since && until && since >= until
        ? "El inicio debe ser anterior al fin."
        : null;

  function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (rangeError) return;
    const target: DownloadLog | "all" = log === ALL_LOGS ? "all" : TAB_LOG[log as AuditTab];
    window.location.assign(auditApi.downloadUrl(target, since, until));
    onDone();
  }

  const format =
    log === ALL_LOGS
      ? "Un ZIP con los cuatro registros: el de acceso en formato de Apache y los demás en JSON Lines."
      : log === "acceso"
        ? "Formato combined de Apache, con la duración en ms al final de cada línea."
        : "JSON Lines: una entrada por línea, con fecha, usuario, IP, acción, ruta, código y detalle.";

  return (
    <form onSubmit={onSubmit} className="grid gap-4">
      <DialogHeader>
        <DialogTitle>Descargar registros</DialogTitle>
        <DialogDescription>
          El registro entero o un rango de tiempo, en orden cronológico. No se aplican los filtros de
          la vista ni hay límite de líneas.
        </DialogDescription>
      </DialogHeader>

      <div className="grid gap-1.5">
        <Label htmlFor={`${id}-log`}>Registro</Label>
        <Select value={log} onValueChange={setLog}>
          <SelectTrigger id={`${id}-log`} className="w-full">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {AUDIT_TABS.map((t) => (
              <SelectItem key={t} value={t}>
                {TAB_META[t].label}
              </SelectItem>
            ))}
            <SelectItem value={ALL_LOGS}>Todos (ZIP)</SelectItem>
          </SelectContent>
        </Select>
        <p className="text-xs text-muted-foreground">{format}</p>
      </div>

      <div className="grid gap-1.5">
        <Label htmlFor={`${id}-period`}>Periodo</Label>
        <Select value={period} onValueChange={(v) => setPeriod(v as "full" | "range")}>
          <SelectTrigger id={`${id}-period`} className="w-full">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="full">Completo</SelectItem>
            <SelectItem value="range">Rango de fechas</SelectItem>
          </SelectContent>
        </Select>
        {period === "range" && (
          <div className="flex flex-wrap items-center gap-2">
            <Input
              type="datetime-local"
              value={from}
              onChange={(e) => setFrom(e.target.value)}
              aria-label="Desde (UTC)"
              title="Desde (UTC), incluido"
              className="w-52"
            />
            <span className="text-xs text-muted-foreground">→</span>
            <Input
              type="datetime-local"
              value={to}
              onChange={(e) => setTo(e.target.value)}
              aria-label="Hasta (UTC)"
              title="Hasta (UTC), sin incluir"
              className="w-52"
            />
            <span className="text-xs text-muted-foreground">UTC</span>
          </div>
        )}
        {period === "range" && (
          <p className="text-xs text-muted-foreground">
            Sin inicio, desde la primera entrada; sin fin, hasta ahora.
          </p>
        )}
        {period === "full" && (log === "acceso" || log === ALL_LOGS) && (
          <p className="text-xs text-muted-foreground">
            El registro de acceso solo conserva los días que indica Configuración → General.
          </p>
        )}
      </div>

      {rangeError && period === "range" && (from || to) && (
        <p className="text-sm text-destructive">{rangeError}</p>
      )}

      <DialogFooter>
        <Button type="button" variant="outline" onClick={onDone}>
          Cancelar
        </Button>
        <Button type="submit" disabled={rangeError !== null}>
          <Download />
          Descargar
        </Button>
      </DialogFooter>
    </form>
  );
}
