import type { VpsCheck, VpsRead, VpsTest, VpsUpdate } from "@/types/vps";

import { request } from "./api";

export const vpsApi = {
  get: () => request<VpsRead>("/vps"),
  save: (data: VpsUpdate) => request<VpsRead>("/vps", { method: "PUT", body: JSON.stringify(data) }),
  remove: () => request<void>("/vps", { method: "DELETE" }),
  /** ¿Disponible? Levanta el túnel si hace falta y comprueba que está sano. */
  check: () => request<VpsCheck>("/vps/check", { method: "POST" }),
  /** Levanta el túnel si hace falta y devuelve la IP pública de salida. */
  test: () => request<VpsTest>("/vps/test", { method: "POST" }),
};
