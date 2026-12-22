import { ArrowDown, ArrowUp, RotateCcw } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { cn } from "@/lib/utils";

import {
  ASSET_COLUMN_KEYS,
  ASSET_COLUMNS,
  REQUIRED_COLUMN,
  type AssetColumnKey,
} from "../assets/assetColumns";

interface AssetColumnsSettingProps {
  /** Columnas visibles, en orden. */
  value: AssetColumnKey[];
  onChange: (value: AssetColumnKey[]) => void;
}

/**
 * Columnas de la lista de activos: casilla para mostrarla u ocultarla y flechas para ordenar las
 * visibles. Las visibles van arriba, en su orden; las ocultas, debajo. «Valor» no se puede quitar.
 */
export function AssetColumnsSetting({ value, onChange }: AssetColumnsSettingProps) {
  const hidden = ASSET_COLUMN_KEYS.filter((k) => !value.includes(k));
  const isDefault = value.join(",") === ASSET_COLUMN_KEYS.join(",");

  function toggle(key: AssetColumnKey, show: boolean) {
    if (show) {
      // Vuelve a su sitio por defecto: tras la última visible que la precede en ese orden.
      const rank = (k: AssetColumnKey) => ASSET_COLUMN_KEYS.indexOf(k);
      const at = value.findIndex((k) => rank(k) > rank(key));
      onChange(at === -1 ? [...value, key] : [...value.slice(0, at), key, ...value.slice(at)]);
    } else {
      onChange(value.filter((k) => k !== key));
    }
  }

  function move(index: number, delta: -1 | 1) {
    const next = value.filter((_, i) => i !== index);
    next.splice(index + delta, 0, value[index]!);
    onChange(next);
  }

  return (
    <div className="grid gap-2">
      <ul className="divide-y rounded-md border">
        {[...value, ...hidden].map((key) => {
          const visible = value.includes(key);
          const index = value.indexOf(key);
          const { label, title } = ASSET_COLUMNS[key];
          const required = key === REQUIRED_COLUMN;
          return (
            <li
              key={key}
              className={cn(
                "flex items-center gap-3 px-3 py-1.5 text-sm",
                !visible && "text-muted-foreground",
              )}
            >
              <Checkbox
                checked={visible}
                disabled={required}
                onCheckedChange={(v) => toggle(key, v === true)}
                aria-label={`Mostrar la columna ${label}`}
                title={required ? "Siempre visible" : undefined}
              />
              <span className="grid min-w-0 flex-1">
                <span className="font-medium">
                  {label}
                  {required && (
                    <span className="ml-2 text-xs font-normal text-muted-foreground">
                      (siempre visible)
                    </span>
                  )}
                </span>
                {title && (
                  <span className="truncate text-xs text-muted-foreground" title={title}>
                    {title}
                  </span>
                )}
              </span>
              {visible && (
                <span className="flex shrink-0 gap-0.5">
                  <Button
                    type="button"
                    size="icon"
                    variant="ghost"
                    className="size-7"
                    disabled={index === 0}
                    onClick={() => move(index, -1)}
                    aria-label={`Subir ${label}`}
                  >
                    <ArrowUp className="size-3.5" />
                  </Button>
                  <Button
                    type="button"
                    size="icon"
                    variant="ghost"
                    className="size-7"
                    disabled={index === value.length - 1}
                    onClick={() => move(index, 1)}
                    aria-label={`Bajar ${label}`}
                  >
                    <ArrowDown className="size-3.5" />
                  </Button>
                </span>
              )}
            </li>
          );
        })}
      </ul>
      <div>
        <Button
          type="button"
          size="sm"
          variant="outline"
          disabled={isDefault}
          onClick={() => onChange([...ASSET_COLUMN_KEYS])}
        >
          <RotateCcw /> Restablecer (todas, en el orden por defecto)
        </Button>
      </div>
    </div>
  );
}
