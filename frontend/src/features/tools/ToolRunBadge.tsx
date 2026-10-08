import { Loader2 } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import type { ToolRunStatus } from "@/types/tools";

import { isActiveRun, RUN_STATUS_META } from "./toolMeta";

export function ToolRunBadge({ status }: { status: ToolRunStatus }) {
  const meta = RUN_STATUS_META[status];
  return (
    <Badge variant="outline" className={cn("border-transparent", meta.className)}>
      {isActiveRun(status) && <Loader2 className="animate-spin" />}
      {meta.label}
    </Badge>
  );
}
