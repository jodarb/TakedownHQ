import { formatUtc } from "@/lib/utils";
import type { AssetPropertyChange } from "@/types/tools";

import { toolIcon } from "./toolMeta";

interface ToolMarkerProps {
  field: string;
  /**
   * Valor actual de la propiedad; si ya no coincide con el de la herramienta, no se marca.
   * Se omite en propiedades que solo modifican herramientas (p. ej. diccionarios).
   */
  current?: string | null;
  /** Log de cambios del activo, del más reciente al más antiguo. */
  changes: AssetPropertyChange[];
  toolNames: Record<string, string>;
}

/** Icono junto a una propiedad cuyo valor actual lo puso una herramienta. */
export function ToolMarker({ field, current, changes, toolNames }: ToolMarkerProps) {
  // También cubre los cambios por clave de un diccionario («dns_records.MX»).
  const last = changes.find((c) => c.field === field || c.field.startsWith(`${field}.`));
  if (!last || (current !== undefined && !sameValue(last.new_value, current))) return null;
  const Icon = toolIcon(last.tool_key);
  const name = toolNames[last.tool_key] ?? last.tool_key;
  return (
    <span
      className="inline-flex items-center gap-1 rounded-full bg-primary/15 px-1.5 py-0.5 text-[11px] text-primary"
      title={`Actualizado por ${name} · ${formatUtc(last.changed_at)}`}
    >
      <Icon className="size-3" />
      {name}
    </span>
  );
}

/** Compara valores serializados; las fechas ISO se comparan por instante. */
function sameValue(a: string | null, b: string | null): boolean {
  if (a === b) return true;
  if (a === null || b === null) return false;
  const ta = Date.parse(a);
  const tb = Date.parse(b);
  return !Number.isNaN(ta) && ta === tb;
}
