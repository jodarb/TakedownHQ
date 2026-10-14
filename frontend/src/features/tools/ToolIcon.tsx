import { createElement } from "react";
import type { LucideProps } from "lucide-react";

import { toolIcon } from "./toolMeta";

/** Icono de una herramienta. Los iconos son componentes estáticos de Lucide (`TOOL_ICONS`): se
 * eligen al renderizar, pero no se crean componentes nuevos en cada render. */
export function ToolIcon({ toolKey, ...props }: { toolKey: string } & LucideProps) {
  return createElement(toolIcon(toolKey), props);
}
