import type {
  AssetCreate,
  AssetPage,
  AssetQuery,
  AssetRead,
  AssetStatusChange,
  AssetStatusUpdate,
  AssetSubdomains,
  AssetUpdate,
} from "@/types/assets";
import type { TakedownRoutes } from "@/types/takedown";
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
  update: (id: string, data: AssetUpdate) =>
    request<AssetRead>(`/assets/${id}`, { method: "PUT", body: JSON.stringify(data) }),
  changeStatus: (id: string, data: AssetStatusUpdate) =>
    request<AssetRead>(`/assets/${id}/status`, { method: "POST", body: JSON.stringify(data) }),
  takedownRoutes: (id: string) => request<TakedownRoutes>(`/assets/${id}/takedown-routes`),
  subdomains: (id: string) => request<AssetSubdomains>(`/assets/${id}/subdomains`),
  history: (id: string) => request<AssetStatusChange[]>(`/assets/${id}/history`),
  runTool: (id: string, toolKey: string) =>
    request<ToolRun>(`/assets/${id}/tools/${toolKey}/runs`, { method: "POST" }),
  toolRuns: (id: string, query: ToolRunQuery = {}) =>
    request<ToolRunPage>(`/assets/${id}/tool-runs${toSearchParams({ ...query })}`),
  propertyChanges: (id: string) => request<AssetPropertyChange[]>(`/assets/${id}/property-changes`),
  delete: (id: string) => request<void>(`/assets/${id}`, { method: "DELETE" }),
};
