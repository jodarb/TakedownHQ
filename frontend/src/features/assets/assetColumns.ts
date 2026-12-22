import { defang } from "@/lib/utils";
import type { AssetRead, AssetSort } from "@/types/assets";

import { ASSET_STATUS_META } from "./assetStatuses";
import { livenessLabel } from "./livenessMeta";
import { ASSET_TYPE_META } from "./assetTypes";

/**
 * Anchos de las columnas de la lista de activos, ajustados al contenido de los activos cargados.
 *
 * Las filas están virtualizadas (cada una es una rejilla independiente), así que el navegador no
 * puede ajustar una columna al contenido de todas: se mide el texto más largo de cada columna con
 * la misma fuente que la tabla y se acota entre un mínimo (que quepa la cabecera con sus flechas) y
 * un máximo (lo que pase se recorta con «…»). Son anchos fijos, sin columnas elásticas: si sobra
 * espacio, queda a la derecha de la tabla.
 */

const TEXT_SIZE = "12px"; // text-xs

let canvas: HTMLCanvasElement | null = null;

function fontFamily(variable: "--font-sans" | "--font-mono"): string {
  const value = getComputedStyle(document.documentElement).getPropertyValue(variable).trim();
  return value || (variable === "--font-mono" ? "monospace" : "sans-serif");
}

function measurer(): (text: string, mono?: boolean, weight?: number) => number {
  canvas ??= document.createElement("canvas");
  const ctx = canvas.getContext("2d");
  const sans = fontFamily("--font-sans");
  const mono = fontFamily("--font-mono");
  return (text, isMono = false, weight = 400) => {
    if (!ctx) return text.length * 7.2;
    ctx.font = `${weight} ${TEXT_SIZE} ${isMono ? mono : sans}`;
    return ctx.measureText(text).width;
  };
}

/** Cabecera: etiqueta en negrita media + hueco + flechas de ordenar. */
const SORT_ARROWS = 4 + 12;
/** Aire entre columnas además del hueco de la rejilla, y margen por redondeos de la medida. */
const CELL_PAD = 16;

/**
 * Aviso en texto de la columna «Aviso» de la lista (ver StatusAlert de AssetsTable): la sugerencia
 * de una regla del ciclo de vida («Posible caída» si sugiere «Retirado») o, si no hay, que es un
 * reactivado.
 */
export function statusAlert(
  asset: AssetRead,
): { kind: "down" | "suggest" | "back"; label: string } | null {
  if (asset.status_suggestion === "taken_down") return { kind: "down", label: "Posible caída" };
  if (asset.status_suggestion)
    return {
      kind: "suggest",
      label: `Sugiere ${ASSET_STATUS_META[asset.status_suggestion].label}`,
    };
  if (asset.status === "reactivated") return { kind: "back", label: "Vuelve tras retirada" };
  return null;
}

/**
 * Columnas que se pueden mostrar en la lista, en su orden por defecto. Las elige un admin en
 * Configuración → General (`AppSettings.asset_list_columns`). Mantener sincronizado con
 * `ASSET_LIST_COLUMNS` de backend/app/models/app_settings.py.
 */
export const ASSET_COLUMN_KEYS = [
  "number",
  "periodic",
  "type",
  "value",
  "status",
  "alert",
  "liveness",
  "platform",
  "client",
  "ticket",
  "detected_at",
  "requested_at",
  "taken_down_at",
  "whois_created_at",
  "created_at",
] as const;
export type AssetColumnKey = (typeof ASSET_COLUMN_KEYS)[number];

/** Sin ella, una fila no dice qué activo es: no se puede quitar. */
export const REQUIRED_COLUMN: AssetColumnKey = "value";

type Measure = ReturnType<typeof measurer>;

export interface AssetColumnMeta {
  /** Cabecera de la lista y nombre en la configuración. */
  label: string;
  /** Explicación (tooltip de la cabecera y de la configuración). */
  title?: string;
  /** Sin `sort`, la columna no se ordena (cabecera sin flechas). */
  sort?: AssetSort;
  /** Ancho fijo, sin medir el contenido. */
  fixed?: number;
  /** Ancho del contenido de un activo en esta columna (sin contar la cabecera). */
  cell?: (asset: AssetRead, measure: Measure) => number;
  min?: number;
  max?: number;
}

const date = (iso: string | null, measure: Measure) =>
  measure(iso ? "0000-00-00" : "—", Boolean(iso));

export const ASSET_COLUMNS: Record<AssetColumnKey, AssetColumnMeta> = {
  number: {
    label: "ID",
    title: "ID del activo, incremental (no cambia nunca)",
    sort: "number",
    cell: (a, m) => m(`#${a.number}`, true),
    max: 120,
  },
  periodic: {
    label: "Periódicas",
    title: "Herramientas periódicas: se ejecutan solas sobre el activo cada cierto tiempo",
    fixed: 24,
  },
  type: {
    label: "Tipo",
    sort: "type",
    // Icono (16) + hueco (8) + nombre del tipo.
    cell: (a, m) => 16 + 8 + m(ASSET_TYPE_META[a.type].label),
    min: 64,
    max: 160,
  },
  value: {
    label: "Valor",
    sort: "value",
    // Valor defanged + hueco (6) + botón copiar (16).
    cell: (a, m) => m(ASSET_TYPE_META[a.type].defang ? defang(a.value) : a.value, true) + 6 + 16,
    min: 160,
    max: 460,
  },
  status: {
    label: "Estado",
    title: "Por el orden del ciclo de vida",
    sort: "status",
    // Badge: relleno y borde (≈ 20) + etiqueta + flecha del menú (12).
    cell: (a, m) => 20 + m(ASSET_STATUS_META[a.status].label, false, 500) + 12,
    min: 80,
    max: 140,
  },
  alert: {
    label: "Aviso",
    title:
      "Sugerencia de una regla del ciclo de vida (p. ej. posible caída) o vuelve tras retirada (reactivado)",
    // Etiqueta del aviso: relleno y borde (≈ 14) + texto a 11 px (≈ 0,92 del de 12 px).
    cell: (a, m) => {
      const alert = statusAlert(a);
      return alert ? 14 + m(alert.label, false, 500) * 0.92 : 0;
    },
    min: 50,
    max: 160,
  },
  liveness: {
    label: "En línea",
    title:
      "Resultado de «¿Sigue en línea?»: en línea, fuera de línea, no se pudo comprobar o sin comprobar",
    sort: "liveness",
    // Punto (8) + hueco (6) + etiqueta.
    cell: (a, m) => 8 + 6 + m(livenessLabel(a)),
    min: 70,
    max: 150,
  },
  platform: { label: "Plataforma", sort: "platform", cell: (a, m) => m(a.platform ?? "—"), min: 60, max: 180 },
  client: {
    label: "Cliente",
    sort: "client",
    cell: (a, m) => m(a.client?.name ?? "Sin cliente"),
    min: 70,
    max: 220,
  },
  ticket: {
    label: "Ticket",
    title: "Referencia del ticket (texto libre)",
    sort: "ticket",
    cell: (a, m) => m(a.ticket ?? "—"),
    min: 60,
    max: 200,
  },
  detected_at: {
    label: "Detección",
    title: "Fecha de detección (UTC)",
    sort: "detected_at",
    cell: (a, m) => date(a.detected_at, m),
    min: 60,
    max: 120,
  },
  requested_at: {
    label: "Solicitado",
    title: "Fecha de solicitud de la retirada (UTC): a mano o la del primer caso",
    sort: "requested_at",
    cell: (a, m) => date(a.requested_at, m),
    min: 60,
    max: 120,
  },
  taken_down_at: {
    label: "Retirado",
    title: "Fecha de retirada (UTC): a mano o la del paso a «Retirado»",
    sort: "taken_down_at",
    cell: (a, m) => date(a.taken_down_at, m),
    min: 60,
    max: 120,
  },
  whois_created_at: {
    label: "WHOIS",
    title: "Fecha de creación del dominio según WHOIS (UTC)",
    sort: "whois_created_at",
    cell: (a, m) => date(a.whois_created_at, m),
    min: 60,
    max: 120,
  },
  created_at: {
    label: "Alta",
    title: "Fecha de alta en TakedownHQ (UTC)",
    sort: "created_at",
    cell: (a, m) => date(a.created_at, m),
    min: 60,
    max: 120,
  },
};

/**
 * Columnas a mostrar a partir de la configuración: sin las desconocidas ni las repetidas, y con
 * «Valor» siempre. Sin configuración (aún cargando), todas.
 */
export function visibleColumns(keys: readonly string[] | null | undefined): AssetColumnKey[] {
  if (!keys) return [...ASSET_COLUMN_KEYS];
  const known = [
    ...new Set(keys.filter((k): k is AssetColumnKey => (ASSET_COLUMN_KEYS as readonly string[]).includes(k))),
  ];
  return known.includes(REQUIRED_COLUMN) ? known : [REQUIRED_COLUMN, ...known];
}

/** Casilla de selección, siempre la primera. */
const SELECT_WIDTH = 28;

/** Plantilla `grid-template-columns` para la cabecera y las filas (casilla + `keys`). */
export function assetColumns(items: AssetRead[], keys: readonly AssetColumnKey[]): string {
  const measure = measurer();
  const widths = keys.map((key) => {
    const col = ASSET_COLUMNS[key];
    if (col.fixed !== undefined) return col.fixed;
    const header = measure(col.label, false, 500) + (col.sort ? SORT_ARROWS : 0);
    const content = col.cell ? items.reduce((w, a) => Math.max(w, col.cell!(a, measure)), 0) : 0;
    const width = Math.max(col.min ?? 0, header, content) + CELL_PAD;
    return Math.ceil(col.max === undefined ? width : Math.min(col.max, width));
  });
  return [SELECT_WIDTH, ...widths].map((w) => `${w}px`).join(" ");
}
