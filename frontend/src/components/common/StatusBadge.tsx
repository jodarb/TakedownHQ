import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

export type Status = "ok" | "success" | "error" | "failed" | "running" | "pending" | "unknown";

const styles: Record<Status, string> = {
  ok: "bg-success/15 text-success",
  success: "bg-success/15 text-success",
  error: "bg-destructive/15 text-destructive",
  failed: "bg-destructive/15 text-destructive",
  running: "bg-info/15 text-info",
  pending: "bg-warning/15 text-warning",
  unknown: "bg-muted text-muted-foreground",
};

export function StatusBadge({ status }: { status: Status }) {
  return (
    <Badge variant="outline" className={cn("border-transparent font-mono", styles[status])}>
      {status}
    </Badge>
  );
}
