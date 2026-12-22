import { useCallback, useMemo } from "react";
import { useSearchParams } from "react-router";

import type { AssetSort, AssetStatus, SortOrder } from "@/types/assets";

import type { ClientFilter } from "../clients/ClientsSidebar";
import { ASSET_STATUSES } from "./assetStatuses";
import { ASSET_TYPES } from "./assetTypes";
import { LIVENESS_FILTER_VALUES } from "./livenessFilters";

type FilterKey = "client" | "type" | "status" | "liveness" | "q" | "sort" | "order";

const SORTS: readonly AssetSort[] = [
  "number",
  "type",
  "value",
  "status",
  "liveness",
  "platform",
  "client",
  "ticket",
  "detected_at",
  "requested_at",
  "taken_down_at",
  "whois_created_at",
  "created_at",
];
const ORDERS: readonly SortOrder[] = ["asc", "desc"];

/** Orden por defecto (sin `sort` en la URL): los más recientes primero. */
export const DEFAULT_SORT: AssetSort = "created_at";
export const DEFAULT_ORDER: SortOrder = "desc";

function oneOf<T extends string>(value: string | null, allowed: readonly T[]): T | undefined {
  return allowed.find((v) => v === value);
}

/** Estados del filtro (`?status=detected,confirmed`): los válidos, sin repetir y en el orden del
 * ciclo de vida. */
function parseStatuses(value: string | null): AssetStatus[] {
  const names = new Set((value ?? "").split(","));
  return ASSET_STATUSES.filter((s) => names.has(s));
}

/**
 * Filtros y orden de la lista de activos guardados en la URL
 * (?client=&type=&status=&liveness=&q=&sort=&order=; `status`, uno o varios separados por comas),
 * para que se conserven al volver desde el detalle y se puedan compartir. Sin `sort`, los más
 * recientes primero.
 */
export function useAssetFilters() {
  const [params, setParams] = useSearchParams();
  const rawStatus = params.get("status");
  // Memorizado por el texto de la URL: el array es el mismo mientras no cambie el filtro.
  const status = useMemo(() => parseStatuses(rawStatus), [rawStatus]);

  const update = useCallback(
    (changes: Partial<Record<FilterKey, string | undefined>>) => {
      setParams(
        (prev) => {
          const next = new URLSearchParams(prev);
          for (const [key, value] of Object.entries(changes)) {
            if (!value || value === "all") next.delete(key);
            else next.set(key, value);
          }
          return next;
        },
        { replace: true },
      );
    },
    [setParams],
  );

  return {
    client: (params.get("client") ?? "all") as ClientFilter,
    type: oneOf(params.get("type"), ASSET_TYPES),
    status,
    liveness: oneOf(params.get("liveness"), LIVENESS_FILTER_VALUES),
    q: params.get("q") ?? "",
    sort: oneOf(params.get("sort"), SORTS),
    order: oneOf(params.get("order"), ORDERS),
    update,
  };
}

/** Lee la búsqueda de la lista guardada en `location.state` al abrir un detalle. */
export function backSearch(state: unknown): string {
  return typeof state === "object" && state !== null && "back" in state && typeof state.back === "string"
    ? state.back
    : "";
}
