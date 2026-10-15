import type { LegitDomain, LegitDomainCreate } from "@/types/legitDomains";

import { request } from "./api";

export const legitDomainsApi = {
  list: () => request<LegitDomain[]>("/legit-domains"),
  add: (data: LegitDomainCreate) =>
    request<LegitDomain>("/legit-domains", { method: "POST", body: JSON.stringify(data) }),
  remove: (domain: string) =>
    request<void>(`/legit-domains/${encodeURIComponent(domain)}`, { method: "DELETE" }),
};
