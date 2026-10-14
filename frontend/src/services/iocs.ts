import type {
  ExportFormat,
  ExportTlp,
  Ioc,
  IocCreate,
  IocExportSummary,
  IocKey,
  IocPage,
  IocQuery,
  IocSuggestion,
  IocUpdate,
} from "@/types/iocs";

import { API_BASE, errorMessage, request, toSearchParams } from "./api";

function querySearch({ shareable, ...query }: IocQuery, extra: Record<string, string> = {}) {
  return toSearchParams({
    ...query,
    shareable: shareable === undefined ? undefined : String(shareable),
    ...extra,
  });
}

export const iocsApi = {
  list: (query: IocQuery, signal?: AbortSignal) =>
    request<IocPage>(`/iocs${querySearch(query)}`, { signal }),
  /** Cuántos de los IOCs filtrados se exportarían con ese TLP máximo. */
  exportSummary: (query: IocQuery, maxTlp: ExportTlp, signal?: AbortSignal) =>
    request<IocExportSummary>(`/iocs/export/summary${querySearch(query, { max_tlp: maxTlp })}`, {
      signal,
    }),
  /** Descarga la exportación (fichero adjunto) con el nombre que propone el servidor. */
  exportFile: async (query: IocQuery, format: ExportFormat, maxTlp: ExportTlp) => {
    const res = await fetch(
      `${API_BASE}/iocs/export${querySearch(query, { format, max_tlp: maxTlp })}`,
    );
    if (!res.ok) throw new Error(await errorMessage(res));
    const disposition = res.headers.get("Content-Disposition") ?? "";
    const filename = /filename="([^"]+)"/.exec(disposition)?.[1] ?? `takedownhq-iocs.${format}`;
    return { blob: await res.blob(), filename };
  },
  /** IOCs propuestos de un activo (lo que han encontrado sus herramientas, sin marcar). */
  suggestions: (assetId: string, signal?: AbortSignal) =>
    request<IocSuggestion[]>(`/assets/${assetId}/ioc-suggestions`, { signal }),
  /** Acepta las propuestas indicadas, o todas sin `items`. */
  acceptSuggestions: (assetId: string, items?: IocKey[]) =>
    request<{ marked: number }>(`/assets/${assetId}/ioc-suggestions/accept`, {
      method: "POST",
      body: JSON.stringify({ items: items ?? null }),
    }),
  /** Marca un valor como IOC (o reutiliza el existente) y anota el avistamiento en el activo. */
  mark: (data: IocCreate) => request<Ioc>("/iocs", { method: "POST", body: JSON.stringify(data) }),
  update: (id: string, data: IocUpdate) =>
    request<Ioc>(`/iocs/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
  delete: (id: string) => request<void>(`/iocs/${id}`, { method: "DELETE" }),
  /** Desmarca el IOC en un activo; si se queda sin avistamientos, se borra. */
  unmark: (id: string, assetId: string) =>
    request<void>(`/iocs/${id}/sightings/${assetId}`, { method: "DELETE" }),
};
