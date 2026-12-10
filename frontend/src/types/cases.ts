// Contratos de los casos de takedown. Mantener sincronizado con backend/app/schemas/takedown_case.py.
import type { AssetStatus, AssetType } from "./assets";
import type { ClientRef } from "./clients";
import type { ChannelKind, RouteKind } from "./takedown";

/** models/takedown_case.py → CaseStatus */
export type CaseStatus = "open" | "closed";

/** models/takedown_case.py → RequestStatus */
export type RequestStatus =
  | "draft"
  | "sent"
  | "acknowledged"
  | "resolved"
  | "rejected"
  | "no_response";

/** models/takedown_case.py → RequestEventKind */
export type RequestEventKind = "created" | "status" | "reply" | "note";

/** schemas/takedown_case.py → RequestEventRead */
export interface RequestEvent {
  id: string;
  kind: RequestEventKind;
  from_status: RequestStatus | null;
  to_status: RequestStatus | null;
  note: string | null;
  occurred_at: string;
  actor_name: string | null;
}

/** schemas/takedown_case.py → TakedownRequestRead */
export interface TakedownRequest {
  id: string;
  provider_id: string | null;
  route_kind: RouteKind;
  provider_name: string | null;
  route_reason: string | null;
  channel_kind: ChannelKind;
  channel_value: string;
  subject: string | null;
  body: string | null;
  evidence_ids: string[];
  reference: string | null;
  status: RequestStatus;
  sent_at: string | null;
  last_activity_at: string;
  created_at: string;
  actor_name: string | null;
  /** Del más reciente al más antiguo. */
  events: RequestEvent[];
}

/** schemas/takedown_case.py → TakedownCaseRead */
export interface TakedownCase {
  id: string;
  asset_id: string;
  status: CaseStatus;
  notes: string | null;
  close_reason: string | null;
  opened_at: string;
  closed_at: string | null;
  actor_name: string | null;
  requests: TakedownRequest[];
  /** «Solicitado» si ya se ha enviado alguna solicitud y el activo aún no lo está. */
  status_suggestion: AssetStatus | null;
}

/** schemas/takedown_case.py → TakedownCaseListItem */
export interface TakedownCaseListItem {
  id: string;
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
  requests_total: number;
  requests_by_status: Partial<Record<RequestStatus, number>>;
  providers: string[];
  last_activity_at: string | null;
}

export interface TakedownCaseList {
  items: TakedownCaseListItem[];
  total: number;
}

export interface CaseQuery {
  status?: CaseStatus;
  request_status?: RequestStatus;
  client_id?: string;
  provider_id?: string;
  q?: string;
  limit?: number;
  offset?: number;
}

/** schemas/takedown_case.py → TakedownCaseUpdate (solo los campos enviados). */
export interface TakedownCaseUpdate {
  status?: CaseStatus;
  notes?: string | null;
  close_reason?: string | null;
}

/** schemas/takedown_case.py → TakedownRequestCreate */
export interface TakedownRequestCreate {
  provider_id: string | null;
  route_kind: RouteKind;
  provider_name: string | null;
  route_reason: string | null;
  channel_kind: ChannelKind;
  channel_value: string;
  subject: string | null;
  body: string | null;
  evidence_ids: string[];
  reference: string | null;
  status: "draft" | "sent";
  sent_at: string | null;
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

/** schemas/takedown_case.py → TakedownRequestUpdate (solo los campos enviados). */
export interface TakedownRequestUpdate {
  channel_kind?: ChannelKind;
  channel_value?: string;
  subject?: string | null;
  body?: string | null;
  evidence_ids?: string[];
  reference?: string | null;
  status?: RequestStatus;
  sent_at?: string | null;
  note?: string | null;
}

/** schemas/takedown_case.py → RequestEventCreate */
export interface RequestEventCreate {
  kind: "reply" | "note";
  note: string;
  occurred_at: string | null;
}
