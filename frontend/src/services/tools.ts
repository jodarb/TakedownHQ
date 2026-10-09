import type { ToolConfigUpdate, ToolRead, ToolWordlist } from "@/types/tools";

import { request } from "./api";

export const toolsApi = {
  list: () => request<ToolRead[]>("/tools"),
  updateConfig: (key: string, data: ToolConfigUpdate) =>
    request<ToolRead>(`/tools/${key}/config`, { method: "PUT", body: JSON.stringify(data) }),
  /** Diccionario actual de la herramienta, o null si no hay ninguno. */
  wordlist: (key: string) => request<ToolWordlist | null>(`/tools/${key}/wordlist`),
  /** Sube un .txt que reemplaza por completo el diccionario anterior. */
  uploadWordlist: (key: string, file: File) => {
    const body = new FormData();
    body.append("file", file);
    return request<ToolWordlist>(`/tools/${key}/wordlist`, { method: "PUT", body });
  },
};
