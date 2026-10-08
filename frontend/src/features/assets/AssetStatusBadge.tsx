import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import type { AssetStatus } from "@/types/assets";

import { ASSET_STATUS_META } from "./assetStatuses";

export function AssetStatusBadge({ status, className }: { status: AssetStatus; className?: string }) {
  const meta = ASSET_STATUS_META[status];
  return (
    <Badge
      variant="outline"
      className={cn("border-transparent", meta.className, className)}
      title={meta.description}
    >
      {meta.label}
    </Badge>
  );
}
