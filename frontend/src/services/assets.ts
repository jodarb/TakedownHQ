import type {
  AssetCreate,
  AssetPage,
  AssetQuery,
  AssetRead,
  AssetStatusChange,
  AssetStatusUpdate,
  AssetUpdate,
} from "@/types/assets";

import { request, toSearchParams } from "./api";

export const assetsApi = {
  list: ({ unassigned, ...query }: AssetQuery, signal?: AbortSignal) =>
    request<AssetPage>(
      `/assets${toSearchParams({ ...query, unassigned: unassigned ? "true" : undefined })}`,
      { signal },
    ),
  create: (data: AssetCreate) =>
    request<AssetRead>("/assets", { method: "POST", body: JSON.stringify(data) }),
  update: (id: string, data: AssetUpdate) =>
    request<AssetRead>(`/assets/${id}`, { method: "PUT", body: JSON.stringify(data) }),
  changeStatus: (id: string, data: AssetStatusUpdate) =>
    request<AssetRead>(`/assets/${id}/status`, { method: "POST", body: JSON.stringify(data) }),
  history: (id: string) => request<AssetStatusChange[]>(`/assets/${id}/history`),
  delete: (id: string) => request<void>(`/assets/${id}`, { method: "DELETE" }),
};
