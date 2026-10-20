import type { HealthResponse } from "@/types/api";

export const API_BASE = "/api/v1";

/** Evento de `window` cuando la API responde 401 (ver `features/auth/AuthGate.tsx`). */
export const UNAUTHORIZED_EVENT = "tdhq:unauthorized";

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

/** Extrae el `detail` de FastAPI (texto o lista de errores de validación de Pydantic). */
export async function errorMessage(res: Response): Promise<string> {
  try {
    const body: unknown = await res.json();
    if (typeof body === "object" && body !== null && "detail" in body) {
      const { detail } = body;
      if (typeof detail === "string") return detail;
      if (Array.isArray(detail)) {
        return detail
          .map((d: unknown) =>
            typeof d === "object" && d !== null && "msg" in d ? String(d.msg) : String(d),
          )
          .map((msg) => msg.replace(/^Value error, /, ""))
          .join("; ");
      }
    }
  } catch {
    // Respuesta sin JSON: usar el estado HTTP.
  }
  return `${res.status} ${res.statusText}`;
}

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  // Con FormData (subida de ficheros) el navegador pone el Content-Type multipart con su boundary.
  const isForm = init?.body instanceof FormData;
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: { ...(isForm ? {} : { "Content-Type": "application/json" }), ...init?.headers },
  });
  if (!res.ok) {
    // Sesión caducada o cerrada en otra parte: AuthGate vuelve a la pantalla de login. El propio
    // login (credenciales incorrectas) no cuenta.
    if (res.status === 401 && path !== "/auth/login") {
      window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
    }
    throw new ApiError(res.status, await errorMessage(res));
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export function toSearchParams(params: Record<string, string | number | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== "") search.set(key, String(value));
  }
  const qs = search.toString();
  return qs ? `?${qs}` : "";
}

export const api = {
  health: () => request<HealthResponse>("/health"),
};
