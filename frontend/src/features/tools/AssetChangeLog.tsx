import { ArrowRight } from "lucide-react";

import { formatUtc } from "@/lib/utils";
import type { AssetPropertyChange } from "@/types/tools";

import { fieldLabel, formatFieldValue, toolIcon } from "./toolMeta";

interface AssetChangeLogProps {
  changes: AssetPropertyChange[];
  /** Nombre visible de cada herramienta por clave. */
  toolNames: Record<string, string>;
}

/** Log de propiedades del activo modificadas por herramientas. */
export function AssetChangeLog({ changes, toolNames }: AssetChangeLogProps) {
  if (changes.length === 0) {
    return (
      <p className="text-sm text-muted-foreground">
        Ninguna herramienta ha modificado todavía este activo.
      </p>
    );
  }
  return (
    <ol className="grid gap-3">
      {changes.map((c) => {
        const Icon = toolIcon(c.tool_key);
        return (
          <li key={c.id} className="grid gap-1">
            <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted-foreground">
              <span className="font-mono">{formatUtc(c.changed_at)}</span>
              <span className="flex items-center gap-1 rounded-full bg-primary/15 px-2 py-0.5 text-primary">
                <Icon className="size-3" />
                {toolNames[c.tool_key] ?? c.tool_key}
              </span>
            </div>
            <p className="flex flex-wrap items-center gap-1.5 text-sm">
              <span className="font-medium">{fieldLabel(c.field)}</span>
              <span className="font-mono text-xs text-muted-foreground line-through decoration-muted-foreground/50">
                {formatFieldValue(c.field, c.old_value)}
              </span>
              <ArrowRight className="size-3 text-muted-foreground" />
              <span className="font-mono text-xs">{formatFieldValue(c.field, c.new_value)}</span>
            </p>
          </li>
        );
      })}
    </ol>
  );
}
