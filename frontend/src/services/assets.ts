import type {
  AssetCreate,
  AssetPage,
  AssetQuery,
  AssetRead,
  AssetHistoryEntry,
  AssetStatusUpdate,
  AssetPatch,
  AssetSubdomains,
  AssetDomainLink,
  AssetScheduleUpdate,
  WebUrlAsset,
} from "@/types/assets";
import type { BulkPatch, BulkResult, BulkStatus } from "@/types/bulk";
import type { Evidence } from "@/types/evidence";
import type { TakedownRoutes } from "@/types/takedown";
import type { WebCapture, WebCapturePage, WebHostSummary } from "@/types/webCaptures";
import type { AssetPropertyChange, ToolRun, ToolRunPage, ToolRunQuery } from "@/types/tools";

import { API_BASE, errorMessage, request, toSearchParams } from "./api";

export const assetsApi = {
  list: ({ unassigned, status, ...query }: AssetQuery, signal?: AbortSignal) =>
    request<AssetPage>(
      `/assets${toSearchParams({
        ...query,
        status: status?.join(","),
        unassigned: unassigned ? "true" : undefined,
      })}`,
      { signal },
    ),
  /**
   * CSV de los activos con esos filtros y orden (todos, no solo los cargados), con las columnas
   * indicadas en su orden o, sin `columns`, con todas. Devuelve el fichero y el nombre que propone
   * el servidor.
   */
  exportCsv: async ({ unassigned, status, ...query }: AssetQuery, columns?: readonly string[]) => {
    const search = toSearchParams({
      ...query,
      status: status?.join(","),
      unassigned: unassigned ? "true" : undefined,
      columns: columns?.join(","),
    });
    const res = await fetch(`${API_BASE}/assets/export${search}`);
    if (!res.ok) throw new Error(await errorMessage(res));
    const disposition = res.headers.get("Content-Disposition") ?? "";
    const filename = /filename="([^"]+)"/.exec(disposition)?.[1] ?? "takedownhq-activos.csv";
    return { blob: await res.blob(), filename };
  },
  get: (id: string) => request<AssetRead>(`/assets/${id}`),
  /** `allowDirect`: el usuario acepta que las herramientas de alta que tocan al objetivo sin VPS
   * salgan por la IP del servidor (si no, no se lanzan). Usar DirectEgressContext.createAsset,
   * que lo pregunta. */
  create: (data: AssetCreate, allowDirect = false) =>
    request<AssetRead>(`/assets${allowDirect ? "?allow_direct=true" : ""}`, {
      method: "POST",
      body: JSON.stringify(data),
    }),
  /** Solo cliente, naturaleza y notas; se aplican únicamente los campos enviados. */
  patch: (id: string, data: AssetPatch) =>
    request<AssetRead>(`/assets/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
  /** `allowDirect` como en `create`, para las herramientas que dispara el nuevo estado. */
  changeStatus: (id: string, data: AssetStatusUpdate, allowDirect = false) =>
    request<AssetRead>(`/assets/${id}/status${allowDirect ? "?allow_direct=true" : ""}`, {
      method: "POST",
      body: JSON.stringify(data),
    }),
  webHosts: (id: string) => request<WebHostSummary[]>(`/assets/${id}/web-hosts`),
  /** Rutas descubiertas por «dirbuster» (última por host+ruta), ordenadas por host y ruta. */
  discoveredRoutes: (id: string) => request<WebCapture[]>(`/assets/${id}/discovered-routes`),
  /** Webs del activo (raíces de host y rutas) ya registradas como activos de tipo URL. */
  webAssets: (id: string) => request<WebUrlAsset[]>(`/assets/${id}/web-assets`),
  webCaptures: (id: string, query: { host?: string; limit?: number; offset?: number } = {}) =>
    request<WebCapturePage>(`/assets/${id}/web-captures${toSearchParams({ ...query })}`),
  takedownRoutes: (id: string) => request<TakedownRoutes>(`/assets/${id}/takedown-routes`),
  /** Periodicidad de una herramienta en el activo (prioridad sobre los disparadores). */
  setSchedule: (id: string, toolKey: string, data: AssetScheduleUpdate, allowDirect = false) =>
    request<AssetRead>(
      `/assets/${id}/schedules/${toolKey}${allowDirect ? "?allow_direct=true" : ""}`,
      { method: "PUT", body: JSON.stringify(data) },
    ),
  /** Apaga las periódicas en marcha del activo (todas o las de una herramienta). */
  stopSchedules: (id: string, reason: "manual" | "closure", toolKey?: string) =>
    request<AssetRead>(`/assets/${id}/schedules/stop`, {
      method: "POST",
      body: JSON.stringify({ reason, tool_key: toolKey ?? null }),
    }),
  /** Reanuda las periódicas apagadas del activo (todas o las de una herramienta). */
  resumeSchedules: (id: string, toolKey?: string) =>
    request<AssetRead>(`/assets/${id}/schedules/resume`, {
      method: "POST",
      body: JSON.stringify({ tool_key: toolKey ?? null }),
    }),
  domain: (id: string) => request<AssetDomainLink>(`/assets/${id}/domain`),
  subdomains: (id: string) => request<AssetSubdomains>(`/assets/${id}/subdomains`),
  evidence: (id: string) => request<Evidence[]>(`/assets/${id}/evidence`),
  /** Sube una evidencia al caso `caseId` del activo o, sin él, al activo. */
  uploadEvidence: (
    id: string,
    file: File,
    title: string,
    note: string | null,
    caseId: string | null = null,
  ) => {
    const body = new FormData();
    body.append("file", file);
    body.append("title", title);
    if (note) body.append("note", note);
    if (caseId) body.append("case_id", caseId);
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
  /** Acciones en masa (`/assets/bulk/...`). `allowDirect` como en `changeStatus`. */
  bulk: {
    status: (data: BulkStatus, allowDirect = false) =>
      request<BulkResult>(`/assets/bulk/status${allowDirect ? "?allow_direct=true" : ""}`, {
        method: "POST",
        body: JSON.stringify(data),
      }),
    /** Desactiva (`enabled = false`, cancela las pendientes) o reactiva las periódicas. */
    periodic: (ids: string[], enabled: boolean) =>
      request<BulkResult>("/assets/bulk/periodic", {
        method: "POST",
        body: JSON.stringify({ ids, enabled }),
      }),
    patch: (data: BulkPatch) =>
      request<BulkResult>("/assets/bulk/patch", { method: "POST", body: JSON.stringify(data) }),
    evidence: (ids: string[], file: File, title: string, note: string | null) => {
      const body = new FormData();
      for (const id of ids) body.append("asset_ids", id);
      body.append("file", file);
      body.append("title", title);
      if (note) body.append("note", note);
      return request<BulkResult>("/assets/bulk/evidence", { method: "POST", body });
    },
    remove: (ids: string[]) =>
      request<BulkResult>("/assets/bulk/delete", { method: "POST", body: JSON.stringify({ ids }) }),
  },
};
