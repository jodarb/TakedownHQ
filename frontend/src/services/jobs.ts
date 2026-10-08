// Cliente de la API del ejemplo (jobs + timeline).
import type { JobCreate, JobRead, TimelineEventPage, TimelineQuery } from "@/types/jobs";

import { request, toSearchParams } from "./api";

export const jobsApi = {
  list: () => request<JobRead[]>("/jobs"),
  get: (id: string) => request<JobRead>(`/jobs/${id}`),
  create: (data: JobCreate) =>
    request<JobRead>("/jobs", { method: "POST", body: JSON.stringify(data) }),
  delete: (id: string) => request<void>(`/jobs/${id}`, { method: "DELETE" }),
  listEvents: (id: string, query: TimelineQuery, signal?: AbortSignal) =>
    request<TimelineEventPage>(`/jobs/${id}/events${toSearchParams({ ...query })}`, { signal }),
};
