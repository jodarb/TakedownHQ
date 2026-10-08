// `cn` es el paquete oficial de shadcn (sustituye a clsx + tailwind-merge).
// Los componentes de src/components/ui lo importan directamente desde "cn".
export { cn } from "cn";

/** Formatea un timestamp ISO 8601 como UTC explícito: 2026-10-08 14:03:21Z */
export function formatUtc(iso: string): string {
  return new Date(iso).toISOString().replace("T", " ").replace(/\.\d{3}Z$/, "Z");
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
