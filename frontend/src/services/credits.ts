import type {
  ClientCreditStatus,
  ClientCreditUpdate,
  CreditOverview,
  CreditSettingsUpdate,
} from "@/types/credits";

import { request } from "./api";

/** Configuración → Créditos (solo admins: `settings.manage`). */
export const creditsApi = {
  get: () => request<CreditOverview>("/credits"),
  saveSettings: (data: CreditSettingsUpdate) =>
    request<CreditOverview>("/credits", { method: "PUT", body: JSON.stringify(data) }),
  /** Aplica la configuración general guardada a todos o solo a los clientes sin créditos. */
  applyDefaults: (onlyMissing: boolean) =>
    request<CreditOverview>("/credits/apply", {
      method: "POST",
      body: JSON.stringify({ only_missing: onlyMissing }),
    }),
  setClient: (clientId: string, data: ClientCreditUpdate) =>
    request<ClientCreditStatus>(`/credits/clients/${clientId}`, {
      method: "PUT",
      body: JSON.stringify(data),
    }),
  removeClient: (clientId: string) =>
    request<void>(`/credits/clients/${clientId}`, { method: "DELETE" }),
};
