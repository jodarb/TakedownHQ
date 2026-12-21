// Etiquetas y colores de los casos.
import type { AssetStatus } from "@/types/assets";
import type { CaseEventKind, CaseStatus, TakedownCase } from "@/types/cases";
import type { RouteKind } from "@/types/takedown";

export const CASE_STATUS_META: Record<
  CaseStatus,
  { label: string; description: string; className: string; dot: string }
> = {
  pending: {
    label: "Pendiente de enviar",
    description: "Preparado, aún sin enviar al proveedor",
    className: "bg-warning/15 text-warning",
    dot: "bg-warning",
  },
  sent: {
    label: "Enviado",
    description: "Enviado al proveedor, a la espera de que lo retire",
    className: "bg-primary/15 text-primary",
    dot: "bg-primary",
  },
  succeeded: {
    label: "Resuelto con éxito",
    description: "El proveedor lo ha retirado",
    className: "bg-success/15 text-success",
    dot: "bg-success",
  },
  failed: {
    label: "Resuelto sin éxito",
    description: "El proveedor lo rechaza, no responde o se abandona esta vía",
    className: "bg-destructive/15 text-destructive",
    dot: "bg-destructive",
  },
};

export const CASE_STATUSES = Object.keys(CASE_STATUS_META) as CaseStatus[];

/** Abierto: pendiente de enviar o enviado. */
export function isOpen(status: CaseStatus): boolean {
  return status === "pending" || status === "sent";
}

/** Cómo quedan los casos abiertos al cerrar el activo: retirado → con éxito; si no (descartado),
 * sin éxito. */
export function caseResolution(assetStatus: AssetStatus): "succeeded" | "failed" {
  return assetStatus === "taken_down" ? "succeeded" : "failed";
}

export const EVENT_KIND_LABELS: Record<CaseEventKind, string> = {
  created: "Alta",
  status: "Estado",
  reply: "Respuesta del proveedor",
  note: "Nota",
};

/** Etiquetas de los tipos de vía (las mismas en las vías y en los casos). */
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

/** El mismo orden que `GET /assets/{id}/cases`: abiertos primero y, dentro, el más reciente. */
export function sortCases(cases: TakedownCase[]): TakedownCase[] {
  return [...cases].sort(
    (a, b) => Number(isOpen(b.status)) - Number(isOpen(a.status)) || b.number - a.number,
  );
}

/** Sustituye el caso (o lo añade si es nuevo) y reordena. */
export function upsertCase(cases: TakedownCase[] | undefined, updated: TakedownCase): TakedownCase[] {
  const rest = (cases ?? []).filter((c) => c.id !== updated.id);
  return sortCases([...rest, updated]);
}

/** Clave de la vía de un caso, para saber qué vías tienen ya un caso abierto. */
export function caseRouteKey(c: TakedownCase): string | null {
  return c.route_kind ? routeKey(c.provider_id, c.route_kind, c.provider_name) : null;
}
