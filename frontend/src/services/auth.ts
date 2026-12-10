import type {
  AccessLogPage,
  AuditCategory,
  AuditPage,
  Me,
  UserCreate,
  UserRead,
  UserUpdate,
} from "@/types/auth";

import { API_BASE, request, toSearchParams } from "./api";

export const authApi = {
  me: () => request<Me>("/auth/me"),
  login: (username: string, password: string) =>
    request<Me>("/auth/login", { method: "POST", body: JSON.stringify({ username, password }) }),
  logout: () => request<void>("/auth/logout", { method: "POST" }),
  changePassword: (current_password: string, new_password: string) =>
    request<Me>("/auth/password", {
      method: "POST",
      body: JSON.stringify({ current_password, new_password }),
    }),
};

export const usersApi = {
  list: () => request<UserRead[]>("/users"),
  create: (data: UserCreate) =>
    request<UserRead>("/users", { method: "POST", body: JSON.stringify(data) }),
  update: (id: string, data: UserUpdate) =>
    request<UserRead>(`/users/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
  resetPassword: (id: string, password: string) =>
    request<UserRead>(`/users/${id}/password`, {
      method: "POST",
      body: JSON.stringify({ password }),
    }),
};

/** Filtros comunes de los registros (fechas en ISO 8601, UTC). */
interface LogFilters {
  user_id?: string;
  ip?: string;
  q?: string;
  since?: string;
  until?: string;
  limit?: number;
  offset?: number;
}

export interface AuditFilters extends LogFilters {
  category: AuditCategory;
  action?: string;
  failed?: "true" | "false";
}

export interface AccessFilters extends LogFilters {
  /** "true" = sin sesión; "false" = con sesión. */
  anonymous?: "true" | "false";
  method?: string;
  /** Código («404») o clase («4xx»). */
  status?: string;
}

/** Registro que se puede descargar entero o por rango (`GET /audit/download`). */
export type DownloadLog = "activity" | "admin" | "users" | "access";

export const auditApi = {
  list: (filters: AuditFilters) =>
    request<AuditPage>(`/audit${toSearchParams({ ...filters })}`),
  actions: (category: AuditCategory) =>
    request<string[]>(`/audit/actions${toSearchParams({ category })}`),
  access: (filters: AccessFilters) =>
    request<AccessLogPage>(`/audit/access${toSearchParams({ ...filters })}`),
  /** URL de descarga del registro de acceso filtrado, en formato de Apache. */
  accessExportUrl: (filters: AccessFilters) =>
    `${API_BASE}/audit/access/export${toSearchParams({ ...filters, limit: undefined, offset: undefined })}`,
  /** URL de descarga de un registro (o de los cuatro, `all`, en un ZIP), entero o por rango. */
  downloadUrl: (log: DownloadLog | "all", since?: string, until?: string) =>
    `${API_BASE}/audit/download${toSearchParams({ log, since, until })}`,
};
