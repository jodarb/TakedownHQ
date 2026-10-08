import { useCallback, useEffect, useRef, useState } from "react";

import { jobsApi } from "@/services/jobs";
import type { EventSource, TimelineEvent } from "@/types/jobs";

const PAGE_SIZE = 500;

interface State {
  items: TimelineEvent[];
  total: number;
  loading: boolean;
  error: Error | null;
}

const INITIAL: State = { items: [], total: 0, loading: false, error: null };

interface Options {
  q: string;
  source: EventSource | undefined;
  /** Cambia cuando el job termina de ingerir para recargar desde el principio. */
  refreshKey: unknown;
}

/** Carga paginada (scroll infinito) de los eventos de un job. */
export function useTimelineEvents(jobId: string | null, { q, source, refreshKey }: Options) {
  const [state, setState] = useState<State>(INITIAL);
  const controllerRef = useRef<AbortController | null>(null);

  const fetchPage = useCallback(
    async (offset: number) => {
      if (!jobId) return;
      controllerRef.current?.abort();
      const controller = new AbortController();
      controllerRef.current = controller;
      setState((s) => ({ ...s, loading: true, error: null }));
      try {
        const page = await jobsApi.listEvents(
          jobId,
          { q: q || undefined, source, offset, limit: PAGE_SIZE },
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
    [jobId, q, source],
  );

  useEffect(() => {
    setState(INITIAL);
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
