import type {
  CaseEventCreate,
  CaseQuery,
  ParsedEmail,
  TakedownCase,
  TakedownCaseCreate,
  TakedownCaseList,
  TakedownCaseUpdate,
} from "@/types/cases";

import { request, toSearchParams } from "./api";

/**
 * Casos de takedown: cada uno, una petición de retirada a una vía. Los de un activo van bajo
 * `/assets/{id}/cases`; la lista de todos, en `/cases`. Lo que cambia un caso devuelve el caso.
 */
export const casesApi = {
  list: (query: CaseQuery, signal?: AbortSignal) =>
    request<TakedownCaseList>(
      `/cases${toSearchParams({ ...query, open: query.open === undefined ? undefined : String(query.open) })}`,
      { signal },
    ),
  /** Los casos del activo: los abiertos primero y, dentro, del más reciente al más antiguo. */
  forAsset: (assetId: string) => request<TakedownCase[]>(`/assets/${assetId}/cases`),
  open: (assetId: string, data: TakedownCaseCreate) =>
    request<TakedownCase>(`/assets/${assetId}/cases`, {
      method: "POST",
      body: JSON.stringify(data),
    }),
  update: (assetId: string, caseId: string, data: TakedownCaseUpdate) =>
    request<TakedownCase>(`/assets/${assetId}/cases/${caseId}`, {
      method: "PATCH",
      body: JSON.stringify(data),
    }),
  addEvent: (assetId: string, caseId: string, data: CaseEventCreate) =>
    request<TakedownCase>(`/assets/${assetId}/cases/${caseId}/events`, {
      method: "POST",
      body: JSON.stringify(data),
    }),
  /** Anexa al caso evidencias del activo que aún no son de ningún caso. */
  attachEvidence: (assetId: string, caseId: string, evidenceIds: string[]) =>
    request<TakedownCase>(`/assets/${assetId}/cases/${caseId}/evidence/attach`, {
      method: "POST",
      body: JSON.stringify({ evidence_ids: evidenceIds }),
    }),
  /** Lee un correo ya enviado (.eml) para rellenar un caso. No guarda nada. */
  parseEmail: (assetId: string, file: File) => {
    const body = new FormData();
    body.append("file", file);
    return request<ParsedEmail>(`/assets/${assetId}/cases/parse-email`, { method: "POST", body });
  },
  /** Solo los pendientes de enviar. */
  remove: (assetId: string, caseId: string) =>
    request<void>(`/assets/${assetId}/cases/${caseId}`, { method: "DELETE" }),
};
