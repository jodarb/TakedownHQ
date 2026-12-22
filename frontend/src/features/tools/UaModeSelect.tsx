import { Users } from "lucide-react";

import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { cn } from "@/lib/utils";

/**
 * User agents de una ejecución manual: todos los de la rotación o solo el principal. Por defecto,
 * lo que diga la configuración de la herramienta (`configured`).
 */
export function UaModeSelect({
  value,
  configured,
  onChange,
  disabled = false,
  className,
}: {
  value: boolean;
  /** `ua_rotation` de la configuración de la herramienta (se marca como «por defecto»). */
  configured: boolean;
  onChange: (rotation: boolean) => void;
  disabled?: boolean;
  className?: string;
}) {
  const suffix = (rotation: boolean) => (rotation === configured ? " · por defecto" : "");
  return (
    <Select
      value={value ? "all" : "main"}
      onValueChange={(v) => onChange(v === "all")}
      disabled={disabled}
    >
      <SelectTrigger
        size="sm"
        className={cn("h-7 gap-1.5 text-xs", className)}
        aria-label="User agents de la ejecución"
        title="Con qué user agents se visita el objetivo en esta ejecución (se eligen en Configuración → General)"
      >
        <Users className="size-3.5 text-muted-foreground" />
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        <SelectItem value="all">Todos los user agents{suffix(true)}</SelectItem>
        <SelectItem value="main">Solo el principal{suffix(false)}</SelectItem>
      </SelectContent>
    </Select>
  );
}
