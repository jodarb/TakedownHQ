import type {
  CaseQuery,
  ParsedEmail,
  RequestEventCreate,
  TakedownCase,
  TakedownCaseList,
  TakedownCaseUpdate,
  TakedownRequestCreate,
  TakedownRequestUpdate,
} from "@/types/cases";

import { request, toSearchParams } from "./api";

/** Casos de takedown: uno por activo (`/assets/{id}/case`) y la lista (`/cases`). */
export const casesApi = {
  list: (query: CaseQuery, signal?: AbortSignal) =>
    request<TakedownCaseList>(`/cases${toSearchParams({ ...query })}`, { signal }),
  /** El caso del activo, o `null` si aún no tiene. */
  get: (assetId: string) => request<TakedownCase | null>(`/assets/${assetId}/case`),
  open: (assetId: string, notes: string | null = null) =>
    request<TakedownCase>(`/assets/${assetId}/case`, {
      method: "POST",
      body: JSON.stringify({ notes }),
    }),
  update: (assetId: string, data: TakedownCaseUpdate) =>
    request<TakedownCase>(`/assets/${assetId}/case`, {
      method: "PATCH",
      body: JSON.stringify(data),
    }),
  /** Crea la solicitud (y el caso, si el activo no tiene). */
  createRequest: (assetId: string, data: TakedownRequestCreate) =>
    request<TakedownCase>(`/assets/${assetId}/case/requests`, {
      method: "POST",
      body: JSON.stringify(data),
    }),
  updateRequest: (assetId: string, requestId: string, data: TakedownRequestUpdate) =>
    request<TakedownCase>(`/assets/${assetId}/case/requests/${requestId}`, {
      method: "PATCH",
      body: JSON.stringify(data),
    }),
  addEvent: (assetId: string, requestId: string, data: RequestEventCreate) =>
    request<TakedownCase>(`/assets/${assetId}/case/requests/${requestId}/events`, {
      method: "POST",
      body: JSON.stringify(data),
    }),
  /** Lee un correo ya enviado (.eml) para rellenar una solicitud. No guarda nada. */
  parseEmail: (assetId: string, file: File) => {
    const body = new FormData();
    body.append("file", file);
    return request<ParsedEmail>(`/assets/${assetId}/case/parse-email`, { method: "POST", body });
  },
  /** Solo borradores. */
  deleteRequest: (assetId: string, requestId: string) =>
    request<void>(`/assets/${assetId}/case/requests/${requestId}`, { method: "DELETE" }),
};
