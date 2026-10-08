// `cn` es el paquete oficial de shadcn (sustituye a clsx + tailwind-merge).
// Los componentes de src/components/ui lo importan directamente desde "cn".
export { cn } from "cn";

/** Formatea un timestamp ISO 8601 como UTC explícito: 2026-10-08 14:03:21Z */
export function formatUtc(iso: string): string {
  return new Date(iso)
    .toISOString()
    .replace("T", " ")
    .replace(/\.\d{3}Z$/, "Z");
}

/** Solo la fecha de un timestamp ISO 8601, en UTC: 2026-10-08 */
export function formatUtcDate(iso: string): string {
  return new Date(iso).toISOString().slice(0, 10);
}

/** ISO 8601 → valor de <input type="datetime-local"> interpretado como UTC (2026-10-08T14:03). */
export function toUtcInput(iso: string | null): string {
  return iso ? new Date(iso).toISOString().slice(0, 16) : "";
}

/** Valor de <input type="datetime-local"> (introducido en UTC) → ISO 8601 con Z. */
export function fromUtcInput(value: string): string | null {
  return value ? `${value}:00Z` : null;
}

const BYTE_UNITS = ["B", "KB", "MB", "GB", "TB"];

/** Formatea un tamaño en bytes con unidades binarias: 482304 → "471.0 KB" */
export function formatBytes(bytes: number): string {
  let value = bytes;
  let unit = 0;
  while (value >= 1024 && unit < BYTE_UNITS.length - 1) {
    value /= 1024;
    unit++;
  }
  return unit === 0 ? `${value} B` : `${value.toFixed(1)} ${BYTE_UNITS[unit]}`;
}

/**
 * Neutraliza un indicador para mostrarlo sin riesgo de clic accidental:
 * https://mal.example.com/login → hxxps://mal[.]example[.]com/login · a@b.com → a[@]b[.]com
 */
export function defang(value: string): string {
  const url = /^([a-z][a-z0-9+.-]*):\/\/([^/?#]*)(.*)$/i.exec(value);
  if (url) {
    const [, scheme = "", host = "", rest = ""] = url;
    return `${scheme.replace(/^http/i, "hxxp")}://${host.replaceAll(".", "[.]")}${rest}`;
  }
  return value.replaceAll(".", "[.]").replace("@", "[@]");
}

const URL_IN_TEXT = /\b[a-z][a-z0-9+.-]*:\/\/[^\s«»"'<>]+/gi;
const HOST_IN_TEXT = /\b(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}\b/gi;

/**
 * Defang de las URLs y nombres de host que aparecen dentro de un texto libre (resúmenes de
 * cambios, errores…): «Cambió: https://a.com → b.com» → «Cambió: hxxps://a[.]com → b[.]com».
 */
export function defangText(text: string): string {
  return text
    .replace(URL_IN_TEXT, (url) => defang(url))
    .replace(HOST_IN_TEXT, (host) => host.replaceAll(".", "[.]"));
}

/** Resume errores de navegación: «… net::ERR_NAME_NOT_RESOLVED at https://…» → códigos únicos. */
export function summarizeNetError(error: string): string {
  const codes = [...new Set(error.match(/net::ERR_[A-Z_]+/g) ?? [])].map((c) =>
    c.replace("net::", ""),
  );
  return codes.length ? `Sin respuesta (${codes.join(", ")})` : defangText(error);
}
