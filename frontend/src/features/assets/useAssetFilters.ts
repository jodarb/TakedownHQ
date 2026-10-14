import { useCallback } from "react";
import { useSearchParams } from "react-router";

import type { ClientFilter } from "../clients/ClientsSidebar";
import { ASSET_STATUSES } from "./assetStatuses";
import { ASSET_TYPES } from "./assetTypes";
import { LIVENESS_FILTER_VALUES } from "./livenessFilters";

type FilterKey = "client" | "type" | "status" | "liveness" | "q";

function oneOf<T extends string>(value: string | null, allowed: readonly T[]): T | undefined {
  return allowed.find((v) => v === value);
}

/**
 * Filtros de la lista de activos guardados en la URL (?client=&type=&status=&liveness=&q=), para que
 * se conserven al volver desde el detalle y se puedan compartir.
 */
export function useAssetFilters() {
  const [params, setParams] = useSearchParams();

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
    status: oneOf(params.get("status"), ASSET_STATUSES),
    liveness: oneOf(params.get("liveness"), LIVENESS_FILTER_VALUES),
    q: params.get("q") ?? "",
    update,
  };
}

/** Lee la búsqueda de la lista guardada en `location.state` al abrir un detalle. */
export function backSearch(state: unknown): string {
  return typeof state === "object" && state !== null && "back" in state && typeof state.back === "string"
    ? state.back
    : "";
}
