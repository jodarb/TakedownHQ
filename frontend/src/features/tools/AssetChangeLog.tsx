import { ArrowRight } from "lucide-react";

import { defangText, formatUtc } from "@/lib/utils";
import type { AssetPropertyChange } from "@/types/tools";

import { fieldLabel, formatFieldValue, toolIcon } from "./toolMeta";

interface AssetChangeLogProps {
  changes: AssetPropertyChange[];
  /** Nombre visible de cada herramienta por clave. */
  toolNames: Record<string, string>;
}

/** Recuento de una propiedad lista tal como lo guarda el worker («3 elementos»). */
const COUNT = /^\d+ elementos?$/;
/** Valor nuevo de una propiedad lista: «N elementos · +A: a, b · −B: c» (ver `_list_change` en
 * workers/tool_runner.py). Las etiquetas pueden contener « · » (hosting), así que no se parte por ahí. */
const LIST_CHANGE = /^(\d+ elementos?)(?: · (\+\d+: .*?))?(?: · (−\d+: .*))?$/s;

interface ListChange {
  before: string;
  after: string;
  added: string | null;
  removed: string | null;
}

function parseListChange(c: AssetPropertyChange): ListChange | null {
  if (!c.old_value || !c.new_value || !COUNT.test(c.old_value)) return null;
  const m = LIST_CHANGE.exec(c.new_value);
  if (!m) return null;
  return { before: c.old_value, after: m[1] ?? "", added: m[2] ?? null, removed: m[3] ?? null };
}

/**
 * Log de propiedades del activo modificadas por herramientas. Cada entrada, separada de la
 * siguiente por una línea sutil: fecha y herramienta, campo, valor anterior → nuevo (en listas, el
 * número de elementos) y, en listas, lo añadido y lo quitado.
 */
export function AssetChangeLog({ changes, toolNames }: AssetChangeLogProps) {
  if (changes.length === 0) {
    return (
      <p className="text-sm text-muted-foreground">
        Ninguna herramienta ha modificado todavía este activo.
      </p>
    );
  }
  return (
    <ol className="divide-y divide-border/40">
      {changes.map((c) => {
        const Icon = toolIcon(c.tool_key);
        const list = parseListChange(c);
        return (
          <li key={c.id} className="grid gap-1 py-3 first:pt-0 last:pb-0">
            <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted-foreground">
              <span className="font-mono">{formatUtc(c.changed_at)}</span>
              <span className="flex items-center gap-1 rounded-full bg-primary/15 px-2 py-0.5 text-primary">
                <Icon className="size-3" />
                {toolNames[c.tool_key] ?? c.tool_key}
              </span>
            </div>
            <p className="text-sm font-medium">{fieldLabel(c.field)}</p>
            <p className="flex flex-wrap items-center gap-1.5">
              {list ? (
                <span className="font-mono text-xs text-muted-foreground line-through decoration-muted-foreground/50">
                  {list.before}
                </span>
              ) : (
                <FieldValue field={c.field} value={c.old_value} previous />
              )}
              <ArrowRight className="size-3 text-muted-foreground" />
              {list ? (
                <span className="font-mono text-xs">{list.after}</span>
              ) : (
                <FieldValue field={c.field} value={c.new_value} />
              )}
            </p>
            {list && (list.added || list.removed) && (
              <div className="grid gap-0.5 font-mono text-xs break-words">
                {list.added && <p className="text-success">{defangText(list.added)}</p>}
                {list.removed && <p className="text-destructive">{defangText(list.removed)}</p>}
              </div>
            )}
          </li>
        );
      })}
    </ol>
  );
}

/** Valor anterior (tachado) o nuevo de una propiedad. Sin valor, la etiqueta «VACÍO», que no se
 * confunde con un valor real. */
function FieldValue({
  field,
  value,
  previous = false,
}: {
  field: string;
  value: string | null;
  previous?: boolean;
}) {
  if (value === null) {
    return (
      <span className="rounded border border-dashed border-muted-foreground/40 px-1 text-[10px] font-medium tracking-wide text-muted-foreground">
        VACÍO
      </span>
    );
  }
  return (
    <span
      className={
        previous
          ? "font-mono text-xs text-muted-foreground line-through decoration-muted-foreground/50"
          : "font-mono text-xs"
      }
    >
      {formatFieldValue(field, value)}
    </span>
  );
}
