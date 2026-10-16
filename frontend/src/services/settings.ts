import type { AppSettingsRead, AppSettingsUpdate } from "@/types/settings";

import { request } from "./api";

export const settingsApi = {
  get: () => request<AppSettingsRead>("/settings"),
  save: (data: AppSettingsUpdate) =>
    request<AppSettingsRead>("/settings", { method: "PUT", body: JSON.stringify(data) }),
};
