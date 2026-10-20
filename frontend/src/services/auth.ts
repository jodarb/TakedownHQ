import type { AuditPage, Me, UserCreate, UserRead, UserUpdate } from "@/types/auth";

import { request, toSearchParams } from "./api";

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

export interface AuditFilters {
  user_id?: string;
  q?: string;
  failed?: "true" | "false";
  limit?: number;
  offset?: number;
}

export const auditApi = {
  list: (filters: AuditFilters) =>
    request<AuditPage>(`/audit${toSearchParams({ ...filters })}`),
};
