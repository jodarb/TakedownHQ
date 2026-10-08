import type { Ioc, IocCreate, IocPage, IocQuery, IocUpdate } from "@/types/iocs";

import { request, toSearchParams } from "./api";

export const iocsApi = {
  list: ({ shareable, ...query }: IocQuery, signal?: AbortSignal) =>
    request<IocPage>(
      `/iocs${toSearchParams({
        ...query,
        shareable: shareable === undefined ? undefined : String(shareable),
      })}`,
      { signal },
    ),
  /** Marca un valor como IOC (o reutiliza el existente) y anota el avistamiento en el activo. */
  mark: (data: IocCreate) => request<Ioc>("/iocs", { method: "POST", body: JSON.stringify(data) }),
  update: (id: string, data: IocUpdate) =>
    request<Ioc>(`/iocs/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
  delete: (id: string) => request<void>(`/iocs/${id}`, { method: "DELETE" }),
  /** Desmarca el IOC en un activo; si se queda sin avistamientos, se borra. */
  unmark: (id: string, assetId: string) =>
    request<void>(`/iocs/${id}/sightings/${assetId}`, { method: "DELETE" }),
};
