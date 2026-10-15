import { useState } from "react";
import { ChevronRight, CornerDownRight } from "lucide-react";

import { cn, defang } from "@/lib/utils";
import type { WebCapture } from "@/types/webCaptures";

/**
 * Cadena de redirecciones de una captura (saltos HTTP 3xx y navegaciones por JavaScript o meta),
 * plegada: «N redirecciones» y, al desplegarla, cada URL por la que pasa con su código. No pinta
 * nada si no hay redirecciones.
 */
export function RedirectChain({
  capture,
  defaultOpen = false,
}: {
  capture: WebCapture;
  defaultOpen?: boolean;
}) {
  const [open, setOpen] = useState(defaultOpen);
  if (capture.redirect_chain.length < 2) return null;
  return (
    <div className="grid gap-1">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className="flex w-fit items-center gap-1 text-xs text-primary hover:underline"
      >
        <ChevronRight className={cn("size-3.5 transition-transform", open && "rotate-90")} />
        {capture.redirect_chain.length - 1}{" "}
        {capture.redirect_chain.length === 2 ? "redirección" : "redirecciones"}
      </button>
      {open && (
        <ol className="grid gap-0.5 font-mono text-xs">
          {capture.redirect_chain.map((hop, i) => (
            <li
              key={`${i}-${hop.url}`}
              className="flex items-start gap-1.5"
              style={{ paddingLeft: `${i * 12}px` }}
            >
              {i > 0 && (
                <CornerDownRight className="mt-0.5 size-3 shrink-0 text-muted-foreground" />
              )}
              <span className="break-all">{defang(hop.url)}</span>
              <span className="shrink-0 text-muted-foreground">
                {hop.status ?? (hop.via === "browser" ? "JS/meta" : "")}
              </span>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
