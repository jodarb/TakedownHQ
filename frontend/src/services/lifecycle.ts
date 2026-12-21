import type { LifecycleRule, LifecycleRuleWrite, Signal } from "@/types/lifecycle";

import { request } from "./api";

export const lifecycleApi = {
  signals: () => request<Signal[]>("/lifecycle/signals"),
  rules: () => request<LifecycleRule[]>("/lifecycle/rules"),
  create: (data: LifecycleRuleWrite) =>
    request<LifecycleRule>("/lifecycle/rules", { method: "POST", body: JSON.stringify(data) }),
  update: (id: string, data: LifecycleRuleWrite) =>
    request<LifecycleRule>(`/lifecycle/rules/${id}`, {
      method: "PUT",
      body: JSON.stringify(data),
    }),
  remove: (id: string) => request<void>(`/lifecycle/rules/${id}`, { method: "DELETE" }),
  reorder: (ids: string[]) =>
    request<LifecycleRule[]>("/lifecycle/rules/order", {
      method: "PUT",
      body: JSON.stringify({ ids }),
    }),
};
