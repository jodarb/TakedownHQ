import { useEffect, useId, useState } from "react";
import { Download, Loader2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { iocsApi } from "@/services/iocs";
import type { ExportFormat, ExportTlp, IocExportSummary, IocQuery } from "@/types/iocs";

import { TLP_META } from "./iocMeta";

const FORMATS: { value: ExportFormat; label: string; description: string }[] = [
  { value: "csv", label: "CSV", description: "Hoja de cálculo o importación genérica" },
  { value: "stix", label: "STIX 2.1", description: "Bundle para OpenCTI u otras plataformas" },
  { value: "misp", label: "MISP", description: "Evento JSON para importar en MISP" },
];
const EXPORT_TLPS: ExportTlp[] = ["clear", "green", "amber"];

function plural(n: number, singular: string, pluralForm = `${singular}s`) {
  return `${n.toLocaleString("es-ES")} ${n === 1 ? singular : pluralForm}`;
}

/**
 * Exportación de los IOCs filtrados en la página. Solo salen los compartibles con un TLP no más
 * restrictivo que el elegido (TLP:RED nunca); no salen las notas ni los activos o clientes.
 */
export function IocExportDialog({
  open,
  onOpenChange,
  filters,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  filters: IocQuery;
}) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-lg">
        {open && <ExportForm filters={filters} onDone={() => onOpenChange(false)} />}
      </DialogContent>
    </Dialog>
  );
}

function ExportForm({ filters, onDone }: { filters: IocQuery; onDone: () => void }) {
  const id = useId();
  const [format, setFormat] = useState<ExportFormat>("csv");
  const [maxTlp, setMaxTlp] = useState<ExportTlp>("amber");
  const [summary, setSummary] = useState<IocExportSummary | null>(null);
  const [downloading, setDownloading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const filtersKey = JSON.stringify(filters);

  useEffect(() => {
    const controller = new AbortController();
    setSummary(null);
    iocsApi
      .exportSummary(JSON.parse(filtersKey) as IocQuery, maxTlp, controller.signal)
      .then(setSummary)
      .catch((err: unknown) => {
        if (!controller.signal.aborted) setError(err instanceof Error ? err.message : String(err));
      });
    return () => controller.abort();
  }, [filtersKey, maxTlp]);

  async function download() {
    setDownloading(true);
    setError(null);
    try {
      const { blob, filename } = await iocsApi.exportFile(filters, format, maxTlp);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = filename;
      link.click();
      URL.revokeObjectURL(url);
      onDone();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setDownloading(false);
    }
  }

  const excluded = summary ? summary.matching - summary.exportable : 0;
  const exportCount =
    summary && format === "stix" ? summary.exportable - summary.stix_unsupported : summary?.exportable;

  return (
    <div className="grid gap-4">
      <DialogHeader>
        <DialogTitle>Exportar IOCs</DialogTitle>
        <DialogDescription>
          Los IOCs de la lista con los filtros actuales. Solo salen los compartibles y con un TLP que
          lo permita; las notas y los activos o clientes en que se vieron no se exportan.
        </DialogDescription>
      </DialogHeader>

      <div className="grid gap-4 sm:grid-cols-2">
        <div className="grid content-start gap-2">
          <Label htmlFor={`${id}-format`}>Formato</Label>
          <Select value={format} onValueChange={(v) => setFormat(v as ExportFormat)}>
            <SelectTrigger id={`${id}-format`} className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {FORMATS.map((f) => (
                <SelectItem key={f.value} value={f.value}>
                  {f.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          <p className="text-xs text-muted-foreground">
            {FORMATS.find((f) => f.value === format)?.description}
          </p>
        </div>
        <div className="grid content-start gap-2">
          <Label htmlFor={`${id}-tlp`}>TLP máximo</Label>
          <Select value={maxTlp} onValueChange={(v) => setMaxTlp(v as ExportTlp)}>
            <SelectTrigger id={`${id}-tlp`} className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {EXPORT_TLPS.map((t) => (
                <SelectItem key={t} value={t}>
                  {TLP_META[t].label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
      </div>

      <div className="rounded-md border bg-muted/30 p-3 text-sm">
        {summary === null ? (
          <span className="flex items-center gap-2 text-muted-foreground">
            <Loader2 className="size-4 animate-spin" /> Calculando…
          </span>
        ) : (
          <div className="grid gap-1">
            <p>
              Se exportarán <strong>{plural(exportCount ?? 0, "IOC")}</strong> de{" "}
              {plural(summary.matching, "filtrado")}.
            </p>
            {excluded > 0 && (
              <p className="text-xs text-muted-foreground">
                Fuera:{" "}
                {[
                  summary.excluded_not_shareable > 0 &&
                    `${plural(summary.excluded_not_shareable, "no compartible")}`,
                  summary.excluded_tlp > 0 &&
                    `${plural(summary.excluded_tlp, "con TLP más restrictivo", "con TLP más restrictivo")}`,
                ]
                  .filter(Boolean)
                  .join(" · ")}
                .
              </p>
            )}
            {format === "stix" && summary.stix_unsupported > 0 && (
              <p className="text-xs text-muted-foreground">
                {plural(summary.stix_unsupported, "IOC")} (Telegram, carteras, teléfonos u otros) no
                tienen equivalente en STIX 2.1 y solo salen en CSV y MISP.
              </p>
            )}
            {format === "misp" && (
              <p className="text-xs text-muted-foreground">
                Se importa como evento sin publicar y visible solo para tu organización.
              </p>
            )}
          </div>
        )}
      </div>

      {error && <p className="text-sm text-destructive">{error}</p>}

      <DialogFooter>
        <Button variant="outline" onClick={onDone}>
          Cancelar
        </Button>
        <Button onClick={() => void download()} disabled={downloading || !exportCount}>
          {downloading ? <Loader2 className="size-4 animate-spin" /> : <Download className="size-4" />}
          Descargar
        </Button>
      </DialogFooter>
    </div>
  );
}
