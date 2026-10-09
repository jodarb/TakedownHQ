import type {
  AssetCreate,
  AssetPage,
  AssetQuery,
  AssetRead,
  AssetHistoryEntry,
  AssetStatusUpdate,
  AssetPatch,
  AssetSubdomains,
} from "@/types/assets";
import type { Evidence } from "@/types/evidence";
import type { TakedownRoutes } from "@/types/takedown";
import type { WebCapture, WebCapturePage, WebHostSummary } from "@/types/webCaptures";
import type { AssetPropertyChange, ToolRun, ToolRunPage, ToolRunQuery } from "@/types/tools";

import { request, toSearchParams } from "./api";

export const assetsApi = {
  list: ({ unassigned, ...query }: AssetQuery, signal?: AbortSignal) =>
    request<AssetPage>(
      `/assets${toSearchParams({ ...query, unassigned: unassigned ? "true" : undefined })}`,
      { signal },
    ),
  get: (id: string) => request<AssetRead>(`/assets/${id}`),
  create: (data: AssetCreate) =>
    request<AssetRead>("/assets", { method: "POST", body: JSON.stringify(data) }),
  /** Solo cliente, naturaleza y notas; se aplican únicamente los campos enviados. */
  patch: (id: string, data: AssetPatch) =>
    request<AssetRead>(`/assets/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
  changeStatus: (id: string, data: AssetStatusUpdate) =>
    request<AssetRead>(`/assets/${id}/status`, { method: "POST", body: JSON.stringify(data) }),
  webHosts: (id: string) => request<WebHostSummary[]>(`/assets/${id}/web-hosts`),
  /** Rutas descubiertas por «dirbuster» (última por host+ruta), ordenadas por host y ruta. */
  discoveredRoutes: (id: string) => request<WebCapture[]>(`/assets/${id}/discovered-routes`),
  webCaptures: (id: string, query: { host?: string; limit?: number; offset?: number } = {}) =>
    request<WebCapturePage>(`/assets/${id}/web-captures${toSearchParams({ ...query })}`),
  takedownRoutes: (id: string) => request<TakedownRoutes>(`/assets/${id}/takedown-routes`),
  subdomains: (id: string) => request<AssetSubdomains>(`/assets/${id}/subdomains`),
  evidence: (id: string) => request<Evidence[]>(`/assets/${id}/evidence`),
  uploadEvidence: (id: string, file: File, title: string, note: string | null) => {
    const body = new FormData();
    body.append("file", file);
    body.append("title", title);
    if (note) body.append("note", note);
    return request<Evidence>(`/assets/${id}/evidence`, { method: "POST", body });
  },
  history: (id: string) => request<AssetHistoryEntry[]>(`/assets/${id}/history`),
  runTool: (id: string, toolKey: string, params?: Record<string, unknown>) =>
    request<ToolRun>(`/assets/${id}/tools/${toolKey}/runs`, {
      method: "POST",
      body: JSON.stringify({ params: params ?? null }),
    }),
  toolRuns: (id: string, query: ToolRunQuery = {}) =>
    request<ToolRunPage>(`/assets/${id}/tool-runs${toSearchParams({ ...query })}`),
  propertyChanges: (id: string) => request<AssetPropertyChange[]>(`/assets/${id}/property-changes`),
};
