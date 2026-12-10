// Etiquetas y colores de los casos y sus solicitudes.
import type { CaseStatus, RequestEventKind, RequestStatus } from "@/types/cases";
import type { RouteKind } from "@/types/takedown";

export const REQUEST_STATUS_META: Record<
  RequestStatus,
  { label: string; description: string; className: string }
> = {
  draft: {
    label: "Borrador",
    description: "Preparada, sin enviar",
    className: "bg-muted text-muted-foreground",
  },
  sent: {
    label: "Enviada",
    description: "Enviada, sin respuesta del proveedor",
    className: "bg-primary/15 text-primary",
  },
  acknowledged: {
    label: "Con acuse",
    description: "El proveedor acusa recibo o la está tramitando",
    className: "bg-info/15 text-info",
  },
  resolved: {
    label: "Resuelta",
    description: "El proveedor dice haberlo retirado",
    className: "bg-success/15 text-success",
  },
  rejected: {
    label: "Rechazada",
    description: "El proveedor la deniega",
    className: "bg-destructive/15 text-destructive",
  },
  no_response: {
    label: "Sin respuesta",
    description: "Sin respuesta tras el plazo",
    className: "bg-warning/15 text-warning",
  },
};

export const REQUEST_STATUSES = Object.keys(REQUEST_STATUS_META) as RequestStatus[];

export const CASE_STATUS_META: Record<CaseStatus, { label: string; className: string }> = {
  open: { label: "Abierto", className: "bg-primary/15 text-primary" },
  closed: { label: "Cerrado", className: "bg-muted text-muted-foreground" },
};

export const EVENT_KIND_LABELS: Record<RequestEventKind, string> = {
  created: "Alta",
  status: "Estado",
  reply: "Respuesta del proveedor",
  note: "Nota",
};

/** Las mismas etiquetas que las vías (TakedownRoutesCard). */
export const ROUTE_KIND_LABELS: Record<RouteKind, string> = {
  registrar: "Registrador",
  registry: "Registro del TLD",
  cdn: "CDN",
  hosting: "Hosting",
  dns: "Proveedor DNS",
  mail: "Proveedor de correo",
  platform: "Plataforma",
  domain: "Dominio",
  blocklist: "Bloqueo",
};

/** Clave para relacionar una vía con las solicitudes que ya tiene: el proveedor del catálogo o,
 * si no lo tiene, el tipo y el nombre de la vía. */
export function routeKey(
  providerId: string | null,
  kind: RouteKind,
  providerName: string | null,
): string {
  return providerId ?? `${kind}:${(providerName ?? "").toLowerCase()}`;
}
