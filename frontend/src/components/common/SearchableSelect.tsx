import { useState, type ReactNode } from "react";
import { Check, ChevronsUpDown, Loader2 } from "lucide-react";

import {
  Command,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from "@/components/ui/command";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { cn } from "@/lib/utils";

export interface SearchableOption {
  value: string;
  label: string;
  description?: string;
  /** Opción «vacía» (sin cliente, sin determinar…): se muestra atenuada. */
  muted?: boolean;
}

interface SearchableSelectProps {
  value: string;
  options: SearchableOption[];
  /** Puede ser asíncrono: el desplegable muestra un indicador hasta que termina. */
  onSelect: (value: string) => void | Promise<void>;
  /** Contenido del disparador (el valor actual tal como se muestra). */
  children: ReactNode;
  searchPlaceholder?: string;
  emptyText?: string;
  ariaLabel: string;
  /** Solo muestra el valor (sin permiso para cambiarlo). */
  readOnly?: boolean;
}

/**
 * Valor que, al pulsarlo, abre un desplegable con buscador para cambiarlo. Pensado para editar
 * en línea un campo de una ficha (cliente, naturaleza…).
 */
export function SearchableSelect({
  value,
  options,
  onSelect,
  children,
  searchPlaceholder = "Buscar…",
  emptyText = "Sin resultados.",
  ariaLabel,
  readOnly = false,
}: SearchableSelectProps) {
  const [open, setOpen] = useState(false);
  const [saving, setSaving] = useState(false);

  if (readOnly) return <span className="inline-flex max-w-full min-w-0 truncate">{children}</span>;

  async function choose(next: string) {
    setOpen(false);
    if (next === value) return;
    setSaving(true);
    try {
      await onSelect(next);
    } finally {
      setSaving(false);
    }
  }

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger
        disabled={saving}
        aria-label={ariaLabel}
        className="group -mx-1.5 inline-flex max-w-full items-center gap-1.5 rounded-md px-1.5 py-0.5 text-left hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none disabled:opacity-60"
      >
        <span className="min-w-0 truncate">{children}</span>
        {saving ? (
          <Loader2 className="size-3.5 shrink-0 animate-spin text-muted-foreground" />
        ) : (
          <ChevronsUpDown className="size-3.5 shrink-0 text-muted-foreground opacity-0 group-hover:opacity-100 group-focus-visible:opacity-100" />
        )}
      </PopoverTrigger>
      <PopoverContent className="w-72 p-0" align="start">
        <Command>
          <CommandInput placeholder={searchPlaceholder} />
          <CommandList>
            <CommandEmpty>{emptyText}</CommandEmpty>
            <CommandGroup>
              {options.map((o) => (
                <CommandItem
                  key={o.value}
                  // cmdk filtra por `value`: se busca por etiqueta y descripción.
                  value={`${o.label} ${o.description ?? ""} ${o.value}`}
                  onSelect={() => void choose(o.value)}
                  className="items-start"
                >
                  <Check
                    className={cn("mt-0.5 size-4", o.value === value ? "opacity-100" : "opacity-0")}
                  />
                  <span className="grid gap-0.5">
                    <span className={cn(o.muted && "text-muted-foreground")}>{o.label}</span>
                    {o.description && (
                      <span className="text-xs text-muted-foreground">{o.description}</span>
                    )}
                  </span>
                </CommandItem>
              ))}
            </CommandGroup>
          </CommandList>
        </Command>
      </PopoverContent>
    </Popover>
  );
}
