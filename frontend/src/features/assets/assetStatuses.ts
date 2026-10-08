// Ciclo de vida del activo para la UI. Los valores deben coincidir con AssetStatus en
// backend/app/models/asset.py.
import type { AssetStatus } from "@/types/assets";

interface AssetStatusMeta {
  label: string;
  description: string;
  /** Clases del badge, con los colores semánticos de globals.css. */
  className: string;
  /** El mismo color como valor CSS, para SVG (diagrama de estados). */
  color: string;
}

export const ASSET_STATUS_META: Record<AssetStatus, AssetStatusMeta> = {
  detected: {
    label: "Detectado",
    description: "Registrado, pendiente de revisar",
    className: "bg-info/15 text-info",
    color: "var(--info)",
  },
  confirmed: {
    label: "Confirmado",
    description: "Verificado como malicioso, listo para solicitar la retirada",
    className: "bg-warning/15 text-warning",
    color: "var(--warning)",
  },
  requested: {
    label: "Solicitado",
    description: "Solicitud de takedown enviada",
    className: "bg-primary/15 text-primary",
    color: "var(--primary)",
  },
  taken_down: {
    label: "Retirado",
    description: "Ya no está accesible",
    className: "bg-success/15 text-success",
    color: "var(--success)",
  },
  rejected: {
    label: "Rechazado",
    description: "El proveedor deniega o no responde",
    className: "bg-destructive/15 text-destructive",
    color: "var(--destructive)",
  },
  reactivated: {
    label: "Reactivado",
    description: "Estaba retirado y vuelve a estar en línea",
    className: "bg-destructive/15 text-destructive",
    color: "var(--destructive)",
  },
  discarded: {
    label: "Descartado",
    description: "Falso positivo o fuera de alcance",
    className: "bg-muted text-muted-foreground",
    color: "var(--muted-foreground)",
  },
};

export const ASSET_STATUSES = Object.keys(ASSET_STATUS_META) as AssetStatus[];
