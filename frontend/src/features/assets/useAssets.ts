import { useCallback, useEffect, useRef, useState } from "react";

import { assetsApi } from "@/services/assets";
import type { AssetQuery, AssetRead } from "@/types/assets";

const PAGE_SIZE = 500;

interface State {
  items: AssetRead[];
  total: number;
  loading: boolean;
  error: Error | null;
}

const INITIAL: State = { items: [], total: 0, loading: false, error: null };

type Filters = Omit<AssetQuery, "limit" | "offset">;

/**
 * Carga paginada (scroll infinito) de activos. Cambiar `refreshKey` recarga desde el
 * principio (p. ej. tras crear, editar o eliminar).
 */
export function useAssets(
  { client_id, unassigned, type, status, liveness, q, sort, order }: Filters,
  refreshKey: unknown,
) {
  const [state, setState] = useState<State>(INITIAL);
  const controllerRef = useRef<AbortController | null>(null);

  const fetchPage = useCallback(
    async (offset: number) => {
      controllerRef.current?.abort();
      const controller = new AbortController();
      controllerRef.current = controller;
      setState((s) => ({ ...s, loading: true, error: null }));
      try {
        const page = await assetsApi.list(
          {
            client_id,
            unassigned,
            type,
            status,
            liveness,
            q: q || undefined,
            sort,
            order,
            offset,
            limit: PAGE_SIZE,
          },
          controller.signal,
        );
        setState((s) => ({
          items: offset === 0 ? page.items : [...s.items, ...page.items],
          total: page.total,
          loading: false,
          error: null,
        }));
      } catch (err) {
        if (controller.signal.aborted) return;
        setState((s) => ({
          ...s,
          loading: false,
          error: err instanceof Error ? err : new Error(String(err)),
        }));
      }
    },
    [client_id, unassigned, type, status, liveness, q, sort, order],
  );

  useEffect(() => {
    void fetchPage(0);
    return () => controllerRef.current?.abort();
  }, [fetchPage, refreshKey]);

  const hasMore = state.items.length < state.total;
  const { loading, items } = state;
  const loadMore = useCallback(() => {
    if (!loading && hasMore) void fetchPage(items.length);
  }, [loading, hasMore, items.length, fetchPage]);

  return { ...state, hasMore, loadMore };
}
