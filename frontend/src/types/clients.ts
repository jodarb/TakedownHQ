// Contratos de la API de clientes. Mantener sincronizado con backend/app/schemas/client.py.

/** schemas/client.py → ClientCreate */
export interface ClientCreate {
  name: string;
  notes: string | null;
}

/** schemas/client.py → ClientRef */
export interface ClientRef {
  id: string;
  name: string;
}

/** schemas/client.py → ClientRead. Timestamps en ISO 8601 (UTC). */
export interface ClientRead {
  id: string;
  name: string;
  notes: string | null;
  asset_count: number;
  created_at: string;
  updated_at: string;
}
