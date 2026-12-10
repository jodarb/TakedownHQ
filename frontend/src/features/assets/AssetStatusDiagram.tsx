import { useId, useState, type KeyboardEvent } from "react";

import { formatUtc } from "@/lib/utils";
import type { AssetStatus, AssetStatusChange } from "@/types/assets";

import { AssetStatusBadge } from "./AssetStatusBadge";
import { ASSET_STATUSES, ASSET_STATUS_META } from "./assetStatuses";

// --- Geometría (unidades del viewBox) -------------------------------------------------

const NODE_W = 132;
const NODE_H = 44;
const GAP = 5; // separación entre la punta de la flecha y el nodo
const VIEW_W = 800;
const VIEW_H = 268;

/** Esquina superior izquierda de cada estado. Flujo principal en la fila central. */
const POSITIONS: Record<AssetStatus, { x: number; y: number }> = {
  detected: { x: 48, y: 112 },
  confirmed: { x: 248, y: 112 },
  requested: { x: 448, y: 112 },
  taken_down: { x: 648, y: 112 },
  discarded: { x: 148, y: 16 },
  rejected: { x: 448, y: 208 },
  reactivated: { x: 648, y: 208 },
};

/** Punto de entrada (alta del activo). */
const START = { cx: 14, cy: 134, hw: 5, hh: 5 };

/** Transiciones habituales que dibuja el diagrama. Las demás también son válidas. */
const EDGES: { from: AssetStatus; to: AssetStatus; offset?: number }[] = [
  { from: "detected", to: "confirmed" },
  { from: "confirmed", to: "requested" },
  { from: "requested", to: "taken_down" },
  { from: "detected", to: "discarded" },
  { from: "confirmed", to: "discarded" },
  { from: "requested", to: "rejected", offset: 12 },
  { from: "rejected", to: "requested", offset: 12 },
  { from: "taken_down", to: "reactivated" },
  { from: "reactivated", to: "requested" },
];

interface Box {
  cx: number;
  cy: number;
  hw: number;
  hh: number;
}

function box(status: AssetStatus): Box {
  const { x, y } = POSITIONS[status];
  return { cx: x + NODE_W / 2, cy: y + NODE_H / 2, hw: NODE_W / 2, hh: NODE_H / 2 };
}

/** Punto donde la semirrecta desde el centro de `b` en dirección (ux, uy) sale del rectángulo. */
function exitPoint(b: Box, ux: number, uy: number) {
  const t = Math.min(b.hw / Math.abs(ux || 1e-9), b.hh / Math.abs(uy || 1e-9));
  return { x: b.cx + ux * t, y: b.cy + uy * t };
}

/** Trazo entre dos cajas: recto, desplazado en paralelo (`offset`) o curvo (`bend`). */
function edgePath(a: Box, b: Box, { offset = 0, bend = 0 } = {}): string {
  const dx = b.cx - a.cx;
  const dy = b.cy - a.cy;
  const len = Math.hypot(dx, dy) || 1;
  const ux = dx / len;
  const uy = dy / len;
  // Perpendicular: con el mismo `offset`, la arista inversa queda al otro lado.
  const px = -uy * offset;
  const py = ux * offset;
  const p1 = exitPoint({ ...a, cx: a.cx + px, cy: a.cy + py }, ux, uy);
  const p2 = exitPoint({ ...b, cx: b.cx + px, cy: b.cy + py }, -ux, -uy);
  const start = `M ${p1.x + ux * GAP} ${p1.y + uy * GAP}`;
  const endX = p2.x - ux * GAP;
  const endY = p2.y - uy * GAP;
  if (!bend) return `${start} L ${endX} ${endY}`;
  const cx = (p1.x + p2.x) / 2 - uy * bend;
  const cy = (p1.y + p2.y) / 2 + ux * bend;
  return `${start} Q ${cx} ${cy} ${endX} ${endY}`;
}

/**
 * Curvatura para saltos que no están en EDGES: hacia arriba (negativa) y proporcional a la
 * distancia, para pasar por encima de los nodos intermedios en vez de atravesarlos.
 */
function jumpBend(a: Box, b: Box): number {
  if (a === START && b.cx === box("detected").cx && b.cy === box("detected").cy) return 0;
  return -Math.max(40, Math.hypot(b.cx - a.cx, b.cy - a.cy) * 0.3);
}

const mix = (color: string, pct: number) => `color-mix(in oklch, ${color} ${pct}%, transparent)`;

// --- Componente -------------------------------------------------------------------------

interface AssetStatusDiagramProps {
  status: AssetStatus;
  /** Historial del activo, del cambio más reciente al más antiguo. */
  changes: AssetStatusChange[];
  /** Si se da, los estados (salvo el actual) se pueden pulsar para pasar a ellos. */
  onSelect?: (status: AssetStatus) => void;
}

/**
 * Diagrama del ciclo de vida: resalta el estado actual y la transición por la que llegó;
 * atenúa los estados que el activo no ha recorrido. Con `onSelect`, cada estado es un botón para
 * pasar a él (el cambio lo confirma quien lo recibe).
 */
export function AssetStatusDiagram({ status, changes, onSelect }: AssetStatusDiagramProps) {
  const uid = useId().replace(/:/g, "");
  // Estado bajo el cursor (o con el foco): se dibuja la flecha del cambio que haría el clic.
  const [hovered, setHovered] = useState<AssetStatus | null>(null);
  const target = onSelect && hovered && hovered !== status ? hovered : null;
  const last = changes[0];
  const color = ASSET_STATUS_META[status].color;

  const visited = new Set<AssetStatus>([status]);
  for (const c of changes) {
    visited.add(c.to_status);
    if (c.from_status) visited.add(c.from_status);
  }

  // Transición resaltada: la del último cambio, si sigue llevando al estado actual.
  const lastFrom = last && last.to_status === status ? last.from_status : undefined;
  const fromBox = lastFrom === null ? START : lastFrom ? box(lastFrom) : undefined;
  const lastEdge = lastFrom ? EDGES.find((e) => e.from === lastFrom && e.to === status) : undefined;
  const highlightPath = fromBox
    ? lastEdge
      ? edgePath(fromBox, box(status), { offset: lastEdge.offset })
      : edgePath(fromBox, box(status), { bend: jumpBend(fromBox, box(status)) })
    : undefined;

  // Flecha del cambio propuesto (estado actual → estado bajo el cursor): por la transición
  // habitual si la hay; si no, curva por encima de los nodos intermedios.
  const targetEdge = target ? EDGES.find((e) => e.from === status && e.to === target) : undefined;
  const targetPath = target
    ? targetEdge
      ? edgePath(box(status), box(target), { offset: targetEdge.offset })
      : edgePath(box(status), box(target), { bend: jumpBend(box(status), box(target)) })
    : undefined;

  return (
    <div className="grid gap-4">
      <svg
        viewBox={`0 0 ${VIEW_W} ${VIEW_H}`}
        className="mx-auto w-full max-w-3xl"
        role={onSelect ? "group" : "img"}
        aria-label={`Ciclo de vida del activo. Estado actual: ${ASSET_STATUS_META[status].label}`}
      >
        <defs>
          <marker
            id={`${uid}-arrow`}
            viewBox="0 0 10 10"
            refX="8"
            refY="5"
            markerWidth="7"
            markerHeight="7"
            orient="auto-start-reverse"
          >
            <path d="M0 0 L10 5 L0 10 z" style={{ fill: "var(--muted-foreground)" }} />
          </marker>
          <marker
            id={`${uid}-arrow-active`}
            viewBox="0 0 10 10"
            refX="8"
            refY="5"
            markerWidth="6"
            markerHeight="6"
            orient="auto-start-reverse"
          >
            <path d="M0 0 L10 5 L0 10 z" style={{ fill: color }} />
          </marker>
          <marker
            id={`${uid}-arrow-target`}
            viewBox="0 0 10 10"
            refX="8"
            refY="5"
            markerWidth="6"
            markerHeight="6"
            orient="auto-start-reverse"
          >
            <path d="M0 0 L10 5 L0 10 z" style={{ fill: "var(--primary)" }} />
          </marker>
        </defs>

        {/* Entrada (alta) */}
        <circle cx={START.cx} cy={START.cy} r={START.hw} style={{ fill: "var(--muted-foreground)" }} />
        <path
          d={edgePath(START, box("detected"))}
          markerEnd={`url(#${uid}-arrow)`}
          style={{ stroke: "var(--muted-foreground)", strokeOpacity: 0.5 }}
          strokeWidth={1.25}
          fill="none"
        />

        {/* Transiciones habituales */}
        {EDGES.map((e) => (
          <path
            key={`${e.from}-${e.to}`}
            d={edgePath(box(e.from), box(e.to), { offset: e.offset })}
            markerEnd={`url(#${uid}-arrow)`}
            style={{ stroke: "var(--muted-foreground)", strokeOpacity: 0.5 }}
            strokeWidth={1.25}
            fill="none"
          />
        ))}

        {/* Última transición: halo + trazo animado en el color del estado actual */}
        {highlightPath && (
          <g
            style={{
              filter: `drop-shadow(0 0 4px ${color})`,
              // Mientras se propone otro cambio, la última transición pasa a segundo plano.
              opacity: targetPath ? 0.3 : 1,
              transition: "opacity 150ms",
            }}
          >
            <path d={highlightPath} style={{ stroke: mix(color, 35) }} strokeWidth={7} fill="none" strokeLinecap="round" />
            <path
              d={highlightPath}
              markerEnd={`url(#${uid}-arrow-active)`}
              style={{ stroke: color }}
              strokeWidth={2.5}
              strokeDasharray="10 10"
              className="animate-flow"
              fill="none"
            />
          </g>
        )}

        {/* Cambio propuesto: del estado actual al que está bajo el cursor */}
        {targetPath && (
          <g style={{ filter: "drop-shadow(0 0 4px var(--primary))" }} pointerEvents="none">
            <path
              d={targetPath}
              style={{ stroke: mix("var(--primary)", 30) }}
              strokeWidth={7}
              fill="none"
              strokeLinecap="round"
            />
            <path
              d={targetPath}
              markerEnd={`url(#${uid}-arrow-target)`}
              style={{ stroke: "var(--primary)" }}
              strokeWidth={2.5}
              strokeDasharray="10 10"
              className="animate-flow"
              fill="none"
            />
          </g>
        )}

        {/* Estados */}
        {ASSET_STATUSES.map((s) => {
          const { x, y } = POSITIONS[s];
          const meta = ASSET_STATUS_META[s];
          const current = s === status;
          const seen = visited.has(s);
          const clickable = !!onSelect && !current;
          return (
            <g
              key={s}
              style={{ opacity: current || seen ? 1 : 0.4 }}
              {...(clickable && {
                role: "button",
                tabIndex: 0,
                "aria-label": `Pasar a ${meta.label}`,
                className: "status-node-clickable cursor-pointer outline-none",
                onClick: () => onSelect(s),
                onMouseEnter: () => setHovered(s),
                onMouseLeave: () => setHovered((h) => (h === s ? null : h)),
                onFocus: () => setHovered(s),
                onBlur: () => setHovered((h) => (h === s ? null : h)),
                onKeyDown: (e: KeyboardEvent) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    onSelect(s);
                  }
                },
              })}
            >
              <title>
                {clickable
                  ? `${meta.label}: ${meta.description}. Pulsa para pasar a este estado`
                  : `${meta.label}: ${meta.description}`}
              </title>
              {current && (
                <rect
                  x={x - 6}
                  y={y - 6}
                  width={NODE_W + 12}
                  height={NODE_H + 12}
                  rx={16}
                  className="animate-pulse"
                  style={{ fill: mix(meta.color, 12), stroke: mix(meta.color, 45) }}
                />
              )}
              <rect
                x={x}
                y={y}
                width={NODE_W}
                height={NODE_H}
                rx={11}
                strokeWidth={current ? 2 : 1}
                strokeDasharray={current || seen ? undefined : "4 4"}
                style={{
                  fill: current ? `color-mix(in oklch, ${meta.color} 22%, var(--card))` : "var(--card)",
                  stroke: current ? meta.color : seen ? mix(meta.color, 70) : "var(--border)",
                  filter: current ? `drop-shadow(0 0 10px ${mix(meta.color, 70)})` : undefined,
                }}
              />
              <text
                x={x + NODE_W / 2}
                y={y + NODE_H / 2}
                textAnchor="middle"
                dominantBaseline="central"
                fontSize={14}
                fontWeight={current ? 600 : 500}
                style={{
                  fill: current ? meta.color : seen ? "var(--foreground)" : "var(--muted-foreground)",
                }}
              >
                {meta.label}
              </text>
            </g>
          );
        })}
      </svg>

      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
        <span className="flex items-center gap-1.5">
          Estado actual <AssetStatusBadge status={status} />
        </span>
        {onSelect && (
          <span
            className={`text-xs sm:order-last sm:ml-auto ${target ? "text-primary" : "text-muted-foreground"}`}
          >
            {target
              ? `Pulsa para pasar a «${ASSET_STATUS_META[target].label}»`
              : "Pulsa un estado para pasar a él"}
          </span>
        )}
        {last && last.to_status === status && (
          <span className="flex items-center gap-1.5 text-muted-foreground">
            {last.from_status ? (
              <>
                viene de <AssetStatusBadge status={last.from_status} />
              </>
            ) : (
              "desde el alta"
            )}
            <span className="font-mono text-xs">· {formatUtc(last.changed_at)}</span>
          </span>
        )}
      </div>
      {last?.note && last.to_status === status && (
        <p className="-mt-2 text-sm whitespace-pre-wrap [overflow-wrap:anywhere] text-muted-foreground">“{last.note}”</p>
      )}
    </div>
  );
}
