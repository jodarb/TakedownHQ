import { ChevronDown } from "lucide-react";

import {
  DropdownMenu,
  DropdownMenuCheckboxItem,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { cn } from "@/lib/utils";
import type { AssetStatus } from "@/types/assets";

import { ASSET_STATUSES, ASSET_STATUS_META } from "./assetStatuses";

/**
 * Filtro de estado de la lista de activos con selección múltiple: los activos en cualquiera de
 * los estados marcados. Sin ninguno marcado, todos los estados. El menú sigue abierto al marcar.
 */
export function StatusFilter({
  value,
  onChange,
}: {
  value: readonly AssetStatus[];
  onChange: (value: AssetStatus[]) => void;
}) {
  const selected = new Set(value);
  const [only] = value;
  const label =
    value.length === 0
      ? "Todos los estados"
      : value.length === 1 && only
        ? ASSET_STATUS_META[only].label
        : `${value.length} estados`;

  function toggle(status: AssetStatus, checked: boolean) {
    // Se conserva el orden del ciclo de vida, no el de los clics.
    onChange(ASSET_STATUSES.filter((s) => (s === status ? checked : selected.has(s))));
  }

  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        aria-label="Filtrar por estado"
        title={value.map((s) => ASSET_STATUS_META[s].label).join(", ") || undefined}
        className={cn(
          "flex h-9 w-44 items-center justify-between gap-2 rounded-md border border-input bg-transparent px-3 py-2 text-sm whitespace-nowrap shadow-xs transition-[color,box-shadow] outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50 dark:bg-input/30 dark:hover:bg-input/50",
          value.length > 0 && "border-primary/60",
        )}
      >
        <span className="truncate">{label}</span>
        <ChevronDown className="size-4 shrink-0 text-muted-foreground" />
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="w-52">
        {ASSET_STATUSES.map((s) => (
          <DropdownMenuCheckboxItem
            key={s}
            checked={selected.has(s)}
            onCheckedChange={(checked) => toggle(s, checked === true)}
            onSelect={(e) => e.preventDefault()}
          >
            <span
              className="size-2 rounded-full"
              style={{ backgroundColor: ASSET_STATUS_META[s].color }}
            />
            {ASSET_STATUS_META[s].label}
          </DropdownMenuCheckboxItem>
        ))}
        <DropdownMenuSeparator />
        <DropdownMenuItem disabled={value.length === 0} onSelect={() => onChange([])}>
          Todos los estados
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
