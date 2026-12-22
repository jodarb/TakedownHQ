// Contratos de las capturas web. Mantener sincronizado con backend/app/schemas/web_capture.py.

/** schemas/web_capture.py → RedirectHop */
export interface RedirectHop {
  url: string;
  status: number | null;
  /** http: redirección 3xx · browser: JavaScript o meta refresh. */
  via: "http" | "browser";
}

/** Campo de un formulario (tools/phishing.py). `kinds`: datos que pide (password, card…). */
export interface PhishingField {
  tag: string;
  type: string;
  name: string;
  autocomplete: string;
  placeholder: string;
  label: string;
  kinds: string[];
}

/** tools/phishing.py → analyze(): análisis de phishing de una captura. */
export interface PhishingAnalysis {
  forms: {
    action: string;
    method: string;
    /** El formulario envía los datos a otro sitio. */
    external: boolean;
    fields: PhishingField[];
    sensitive: string[];
  }[];
  loose_fields: PhishingField[];
  /** Datos que pide la página; `critical`, los de credenciales o pago. */
  sensitive: string[];
  critical: string[];
  data_destinations: { url: string; method: string; form?: boolean }[];
  /** [host, número de peticiones] */
  third_party_hosts: [string, number][];
  indicators: { kind: string; label: string; value: string; source: string }[];
  requests_seen: number;
}

/** Certificado TLS del host (capture/runner `_tls` + tools/web `_tls_summary`). */
export interface TlsCertificate {
  /** Motivo de no tener certificado (sin TLS en el 443, no resuelve…); el resto vale null. */
  error: string | null;
  tls_version: string;
  subject_cn: string | null;
  issuer_cn: string | null;
  issuer_org: string | null;
  self_signed: boolean;
  serial: string;
  sha256: string;
  not_before: string;
  not_after: string;
  expired: boolean;
  sans: string[];
  san_count: number;
  /** SAN de otros dominios registrados: posibles dominios hermanos del mismo kit (sin los
   * legítimos, que van en `legit_sans`). */
  foreign_sans: string[];
  /** Dominios hermanos que están en la lista de dominios legítimos (se ocultan). */
  legit_sans?: string[];
  /** Dominio legítimo que cubre al propio host: el certificado es de la plataforma y todos sus
   * hermanos se ocultan. */
  legit_host?: string | null;
}

/** schemas/web_capture.py → WebCaptureVariant: visita con otro user agent que vio un contenido
 * distinto del principal (rotación de user agents). */
export interface WebCaptureVariant {
  label: string;
  user_agent: string | null;
  /** Se visitó como un móvil (pantalla estrecha y táctil). */
  mobile: boolean;
  reachable: boolean;
  requested_url: string | null;
  final_url: string | null;
  status_code: number | null;
  title: string | null;
  redirect_chain: RedirectHop[];
  error: string | null;
  analysis: PhishingAnalysis | null;
  /** Qué la distingue de la visita principal. */
  differences: string[];
  screenshot_url: string | null;
}

/** schemas/web_capture.py → WebCaptureRead. Timestamps en ISO 8601 (UTC). */
export interface WebCapture {
  id: string;
  host: string;
  /** Ruta descubierta por «dirbuster» (p. ej. "/admin/"); nulo = captura de la raíz del host. */
  path: string | null;
  captured_at: string;
  reachable: boolean;
  requested_url: string | null;
  final_url: string | null;
  status_code: number | null;
  content_length: number | null;
  content_type: string | null;
  title: string | null;
  redirect_chain: RedirectHop[];
  visual_hash: string | null;
  error: string | null;
  changed: boolean;
  change_summary: string | null;
  /** Análisis de phishing; nulo en capturas anteriores a él. */
  analysis: PhishingAnalysis | null;
  /** Certificado TLS; nulo en capturas anteriores a esta comprobación. */
  tls: TlsCertificate | null;
  /** Ruta de la API que sirve la imagen PNG, o null si no hay captura. */
  screenshot_url: string | null;
  /** User agent principal (el de esta captura); nulo en capturas sin rotación. */
  user_agent: string | null;
  /** Todos los user agents con los que se visitó, en orden (el primero, el principal). */
  user_agents_checked: string[];
  /** Los que vieron un contenido distinto del principal. */
  ua_variants: WebCaptureVariant[];
}

/** schemas/web_capture.py → WebCapturePage */
export interface WebCapturePage {
  total: number;
  items: WebCapture[];
}

/** schemas/web_capture.py → WebHostSummary */
export interface WebHostSummary {
  host: string;
  captures: number;
  last_change_at: string | null;
  latest: WebCapture;
}
