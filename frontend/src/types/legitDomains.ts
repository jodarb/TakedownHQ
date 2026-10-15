// Contratos de la API de dominios legítimos. Mantener sincronizado con
// backend/app/schemas/legit_domain.py.

/** schemas/legit_domain.py → LegitDomainCreate */
export interface LegitDomainCreate {
  /** Se normaliza en el servidor (minúsculas, punycode, sin `*.`; admite defanged). */
  domain: string;
  note: string | null;
}

/** schemas/legit_domain.py → LegitDomainRead */
export interface LegitDomain {
  domain: string;
  note: string | null;
  created_at: string;
}
