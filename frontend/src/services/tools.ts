import type { ToolConfigUpdate, ToolRead } from "@/types/tools";

import { request } from "./api";

export const toolsApi = {
  list: () => request<ToolRead[]>("/tools"),
  updateConfig: (key: string, data: ToolConfigUpdate) =>
    request<ToolRead>(`/tools/${key}/config`, { method: "PUT", body: JSON.stringify(data) }),
};
