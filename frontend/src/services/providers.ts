import type { ProviderCreate, ProviderRead } from "@/types/providers";

import { request } from "./api";

export const providersApi = {
  list: () => request<ProviderRead[]>("/providers"),
  get: (id: string) => request<ProviderRead>(`/providers/${id}`),
  create: (data: ProviderCreate) =>
    request<ProviderRead>("/providers", { method: "POST", body: JSON.stringify(data) }),
  update: (id: string, data: ProviderCreate) =>
    request<ProviderRead>(`/providers/${id}`, { method: "PUT", body: JSON.stringify(data) }),
  delete: (id: string) => request<void>(`/providers/${id}`, { method: "DELETE" }),
};
