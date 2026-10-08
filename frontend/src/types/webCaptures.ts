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

/** schemas/web_capture.py → WebCaptureRead. Timestamps en ISO 8601 (UTC). */
export interface WebCapture {
  id: string;
  host: string;
  captured_at: string;
  reachable: boolean;
  requested_url: string | null;
  final_url: string | null;
  status_code: number | null;
  title: string | null;
  redirect_chain: RedirectHop[];
  visual_hash: string | null;
  error: string | null;
  changed: boolean;
  change_summary: string | null;
  /** Análisis de phishing; nulo en capturas anteriores a él. */
  analysis: PhishingAnalysis | null;
  /** Ruta de la API que sirve la imagen PNG, o null si no hay captura. */
  screenshot_url: string | null;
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
