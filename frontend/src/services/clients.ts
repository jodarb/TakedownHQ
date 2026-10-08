import type { ClientCreate, ClientRead } from "@/types/clients";

import { request } from "./api";

export const clientsApi = {
  list: () => request<ClientRead[]>("/clients"),
  create: (data: ClientCreate) =>
    request<ClientRead>("/clients", { method: "POST", body: JSON.stringify(data) }),
  update: (id: string, data: ClientCreate) =>
    request<ClientRead>(`/clients/${id}`, { method: "PUT", body: JSON.stringify(data) }),
  delete: (id: string) => request<void>(`/clients/${id}`, { method: "DELETE" }),
};
