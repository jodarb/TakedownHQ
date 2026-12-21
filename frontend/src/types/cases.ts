// Contratos de los casos de takedown. Mantener sincronizado con backend/app/schemas/takedown_case.py.
import type { AssetStatus, AssetType } from "./assets";
import type { ClientRef } from "./clients";
import type { ChannelKind, RouteKind } from "./takedown";

/** models/takedown_case.py → CaseStatus. Abiertos: pendiente de enviar y enviado; resueltos: con
 * éxito y sin éxito. */
export type CaseStatus = "pending" | "sent" | "succeeded" | "failed";

/** models/takedown_case.py → CaseEventKind */
export type CaseEventKind = "created" | "status" | "reply" | "note";

/** schemas/takedown_case.py → CaseEventRead */
export interface CaseEvent {
  id: string;
  kind: CaseEventKind;
  from_status: CaseStatus | null;
  to_status: CaseStatus | null;
  note: string | null;
  occurred_at: string;
  actor_name: string | null;
}

/** schemas/takedown_case.py → TakedownCaseRead: una petición de retirada a una vía. */
export interface TakedownCase {
  id: string;
  asset_id: string;
  /** Número del caso dentro del activo (1, 2, 3…). */
  number: number;
  status: CaseStatus;
  notes: string | null;
  opened_at: string;
  closed_at: string | null;
  actor_name: string | null;
  /** La vía (nulos solo en casos antiguos que no tenían solicitud). */
  provider_id: string | null;
  route_kind: RouteKind | null;
  provider_name: string | null;
  route_reason: string | null;
  channel_kind: ChannelKind | null;
  channel_value: string | null;
  subject: string | null;
  body: string | null;
  reference: string | null;
  sent_at: string | null;
  /** El correo enviado (.eml), una de las evidencias del caso. */
  email_evidence_id: string | null;
  last_activity_at: string;
  /** Del más reciente al más antiguo. */
  events: CaseEvent[];
  /** «Solicitado» si ya se ha enviado y el activo aún no lo está. */
  status_suggestion: AssetStatus | null;
}

/** schemas/takedown_case.py → TakedownCaseListItem */
export interface TakedownCaseListItem {
  id: string;
  number: number;
  status: CaseStatus;
  opened_at: string;
  closed_at: string | null;
  asset: {
    id: string;
    number: number;
    type: AssetType;
    value: string;
    status: AssetStatus;
    client: ClientRef | null;
  };
  route_kind: RouteKind | null;
  provider_name: string | null;
  channel_value: string | null;
  reference: string | null;
  sent_at: string | null;
  last_activity_at: string;
}

export interface TakedownCaseList {
  items: TakedownCaseListItem[];
  total: number;
}

export interface CaseQuery {
  status?: CaseStatus;
  /** true: pendientes de enviar y enviados; false: resueltos. */
  open?: boolean;
  client_id?: string;
  provider_id?: string;
  q?: string;
  limit?: number;
  offset?: number;
}

/** schemas/takedown_case.py → TakedownCaseCreate */
export interface TakedownCaseCreate {
  provider_id: string | null;
  route_kind: RouteKind;
  provider_name: string | null;
  route_reason: string | null;
  channel_kind: ChannelKind;
  channel_value: string;
  subject: string | null;
  body: string | null;
  reference: string | null;
  notes: string | null;
  status: "pending" | "sent";
  sent_at: string | null;
  /** Evidencias del activo (sin caso) que pasan al caso. */
  evidence_ids: string[];
  /** El correo enviado, ya subido como evidencia del activo; pasa al caso. */
  email_evidence_id: string | null;
}

/** schemas/takedown_case.py → TakedownCaseUpdate (solo los campos enviados). */
export interface TakedownCaseUpdate {
  status?: CaseStatus;
  notes?: string | null;
  channel_kind?: ChannelKind;
  channel_value?: string;
  subject?: string | null;
  body?: string | null;
  reference?: string | null;
  sent_at?: string | null;
  note?: string | null;
  email_evidence_id?: string | null;
}

/** schemas/takedown_case.py → CaseEventCreate */
export interface CaseEventCreate {
  kind: "reply" | "note";
  note: string;
  occurred_at: string | null;
}

/** services/email_parse.py → ParsedAttachment */
export interface ParsedAttachment {
  filename: string | null;
  content_type: string;
  size: number;
  sha256: string;
}

/** services/email_parse.py → ParsedEmail: un correo ya enviado (.eml) leído en el servidor. */
export interface ParsedEmail {
  from_address: string | null;
  to: string[];
  cc: string[];
  subject: string | null;
  /** ISO 8601 en UTC. */
  date: string | null;
  message_id: string | null;
  body: string | null;
  attachments: ParsedAttachment[];
}
