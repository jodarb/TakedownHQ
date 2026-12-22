import type { ClientCreate, ClientRead, VariantPage, VariantScan } from "@/types/clients";

import { request, toSearchParams } from "./api";

export const clientsApi = {
  list: () => request<ClientRead[]>("/clients"),
  create: (data: ClientCreate) =>
    request<ClientRead>("/clients", { method: "POST", body: JSON.stringify(data) }),
  update: (id: string, data: ClientCreate) =>
    request<ClientRead>(`/clients/${id}`, { method: "PUT", body: JSON.stringify(data) }),
  delete: (id: string) => request<void>(`/clients/${id}`, { method: "DELETE" }),
  get: (id: string) => request<ClientRead>(`/clients/${id}`),
  /** Reemplaza los dominios oficiales (admite defanged y `www.`). */
  setOfficialDomains: (id: string, domains: string[]) =>
    request<ClientRead>(`/clients/${id}/official-domains`, {
      method: "PUT",
      body: JSON.stringify({ domains }),
    }),
  variants: (id: string, query: { registered?: boolean; q?: string; limit?: number } = {}) =>
    request<VariantPage>(
      `/clients/${id}/variants${toSearchParams({
        ...query,
        registered: query.registered === undefined ? undefined : String(query.registered),
      })}`,
    ),
  scanVariants: (id: string) =>
    request<VariantScan>(`/clients/${id}/variants/scan`, { method: "POST" }),
};
