import { defang } from "@/lib/utils";
import type { AssetRead } from "@/types/assets";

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

interface Column {
  header: string;
  /** Ancho del contenido de un activo en esta columna (sin contar la cabecera). */
  cell: (asset: AssetRead, measure: ReturnType<typeof measurer>) => number;
  min: number;
  max: number;
}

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

const date = (iso: string | null, measure: ReturnType<typeof measurer>) =>
  measure(iso ? "0000-00-00" : "—", Boolean(iso));

// Mismo orden que las columnas de AssetsTable (después de la casilla, el ID y la marca de periódicas).
const COLUMNS: Column[] = [
  {
    header: "Tipo",
    // Icono (16) + hueco (8) + nombre del tipo.
    cell: (a, m) => 16 + 8 + m(ASSET_TYPE_META[a.type].label),
    min: 64,
    max: 160,
  },
  {
    header: "Valor",
    // Valor defanged + hueco (6) + botón copiar (16).
    cell: (a, m) => m(ASSET_TYPE_META[a.type].defang ? defang(a.value) : a.value, true) + 6 + 16,
    min: 160,
    max: 460,
  },
  {
    header: "Estado",
    // Badge: relleno y borde (≈ 20) + etiqueta + flecha del menú (12).
    cell: (a, m) => 20 + m(ASSET_STATUS_META[a.status].label, false, 500) + 12,
    min: 80,
    max: 140,
  },
  {
    header: "Aviso",
    // Etiqueta del aviso: relleno y borde (≈ 14) + texto a 11 px (≈ 0,92 del de 12 px).
    cell: (a, m) => {
      const alert = statusAlert(a);
      return alert ? 14 + m(alert.label, false, 500) * 0.92 : 0;
    },
    min: 50,
    max: 160,
  },
  {
    header: "En línea",
    // Punto (8) + hueco (6) + etiqueta.
    cell: (a, m) => 8 + 6 + m(livenessLabel(a)),
    min: 70,
    max: 150,
  },
  { header: "Plataforma", cell: (a, m) => m(a.platform ?? "—"), min: 60, max: 180 },
  { header: "Cliente", cell: (a, m) => m(a.client?.name ?? "Sin cliente"), min: 70, max: 220 },
  { header: "Detección", cell: (a, m) => date(a.detected_at, m), min: 60, max: 120 },
  { header: "WHOIS", cell: (a, m) => date(a.whois_created_at, m), min: 60, max: 120 },
  { header: "Alta", cell: (a, m) => date(a.created_at, m), min: 60, max: 120 },
];

/** Casilla de selección y marca de herramientas periódicas. */
const SELECT_WIDTH = 28;
const PERIODIC_WIDTH = 24;

/** Plantilla `grid-template-columns` para la cabecera y las filas. */
export function assetColumns(items: AssetRead[]): string {
  const measure = measurer();
  // ID (tras la casilla de selección): «#» + el número más alto, o la cabecera con sus flechas.
  const maxNumber = items.reduce((n, a) => Math.max(n, a.number), 0);
  const idWidth = Math.ceil(
    Math.max(measure(`#${maxNumber}`, true), measure("ID", false, 500) + SORT_ARROWS) + CELL_PAD,
  );
  const widths = COLUMNS.map((col) => {
    const header = measure(col.header, false, 500) + SORT_ARROWS;
    const content = items.reduce((w, a) => Math.max(w, col.cell(a, measure)), 0);
    return Math.ceil(Math.min(col.max, Math.max(col.min, header, content) + CELL_PAD));
  });
  return [SELECT_WIDTH, idWidth, PERIODIC_WIDTH, ...widths].map((w) => `${w}px`).join(" ");
}
