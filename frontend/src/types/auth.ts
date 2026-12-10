// Contratos de la API de autenticación, usuarios y auditoría. Mantener sincronizado con
// backend/app/schemas/{auth,user,audit}.py y backend/app/core/permissions.py.

/** models/user.py → UserRole */
export type UserRole = "reader" | "analyst" | "admin" | "master";

/** core/permissions.py → Perm */
export type Perm =
  | "asset.write"
  | "asset.delete"
  | "tool.run"
  | "ioc.write"
  | "ioc.delete"
  | "client.manage"
  | "provider.write"
  | "provider.delete"
  | "settings.manage"
  | "user.manage"
  | "audit.read";

/** schemas/user.py → UserRead. Timestamps en ISO 8601 (UTC). */
export interface UserRead {
  id: string;
  username: string;
  display_name: string | null;
  /** display_name o, si no hay, username. */
  name: string;
  role: UserRole;
  extra_permissions: Perm[];
  is_active: boolean;
  /** Visibilidad (lectores y analistas; admins y masters ven siempre todo). */
  all_clients: boolean;
  see_unassigned: boolean;
  client_ids: string[];
  must_change_password: boolean;
  locked_until: string | null;
  last_login_at: string | null;
  created_at: string;
}

/** schemas/user.py → Me: el usuario de la sesión con sus permisos efectivos. */
export interface Me extends UserRead {
  permissions: Perm[];
  /** Admin, master o con «todos los clientes». */
  sees_all_clients: boolean;
  /** Sigue con la contraseña por defecto del master inicial (`admin`): la cabecera avisa. */
  default_password: boolean;
}

/** schemas/user.py → UserCreate */
export interface UserCreate {
  username: string;
  display_name: string | null;
  role: UserRole;
  extra_permissions: Perm[];
  all_clients: boolean;
  see_unassigned: boolean;
  client_ids: string[];
  password: string;
}

/** schemas/user.py → UserUpdate (solo los campos enviados) */
export interface UserUpdate {
  display_name?: string | null;
  role?: UserRole;
  extra_permissions?: Perm[];
  is_active?: boolean;
  all_clients?: boolean;
  see_unassigned?: boolean;
  client_ids?: string[];
}

/** models/audit.py → AuditCategory: registro al que va cada acción. */
export type AuditCategory = "activity" | "admin" | "users";

/** schemas/audit.py → AuditEventRead */
export interface AuditEvent {
  id: string;
  at: string;
  user_id: string | null;
  username: string | null;
  action: string;
  category: AuditCategory;
  method: string;
  path: string;
  status_code: number;
  ip: string | null;
  detail: Record<string, unknown> | null;
}

/** schemas/audit.py → AuditPage */
export interface AuditPage {
  total: number;
  items: AuditEvent[];
}

/** schemas/audit.py → AccessLogRead: una petición a la API, como el access.log de Apache. */
export interface AccessLogEntry {
  id: string;
  at: string;
  ip: string | null;
  user_id: string | null;
  /** Nulo = sin sesión. */
  username: string | null;
  method: string;
  /** Ruta con la query. */
  path: string;
  http_version: string;
  status_code: number;
  /** Bytes de la respuesta; nulo si no se conoce. */
  size: number | null;
  duration_ms: number;
  referer: string | null;
  user_agent: string | null;
  /** La entrada en formato combined de Apache, con la duración (ms) al final. */
  line: string;
}

/** schemas/audit.py → AccessLogPage */
export interface AccessLogPage {
  total: number;
  items: AccessLogEntry[];
}

/** schemas/user.py → PASSWORD_MIN */
export const PASSWORD_MIN = 12;
