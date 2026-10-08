import { useState } from "react";
import { Check, Copy } from "lucide-react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

/** Copia el valor real (sin defang) al portapapeles. */
export function CopyButton({ value, className }: { value: string; className?: string }) {
  const [copied, setCopied] = useState(false);

  async function onCopy() {
    await navigator.clipboard.writeText(value);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  }

  return (
    <Button
      variant="ghost"
      size="icon"
      className={cn("size-6 shrink-0 [&_svg]:size-3.5", className)}
      onClick={() => void onCopy()}
      aria-label="Copiar valor original"
      title="Copiar valor original"
    >
      {copied ? <Check className="text-success" /> : <Copy />}
    </Button>
  );
}
