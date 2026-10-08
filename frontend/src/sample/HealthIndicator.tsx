import { usePolling } from "@/hooks/usePolling";
import { cn } from "@/lib/utils";
import { api } from "@/services/api";
import type { ComponentStatus } from "@/types/api";

function Dot({ label, status }: { label: string; status: ComponentStatus | undefined }) {
  return (
    <span className="flex items-center gap-1.5" title={`${label}: ${status ?? "desconocido"}`}>
      <span className="relative flex size-2">
        {status === "ok" && (
          <span className="absolute inline-flex size-full animate-ping rounded-full bg-success opacity-40 [animation-duration:3s]" />
        )}
        <span
          className={cn(
            "relative inline-flex size-2 rounded-full",
            status === "ok" && "bg-success",
            status === "error" && "bg-destructive",
            status === undefined && "bg-muted-foreground/40",
          )}
        />
      </span>
      <span className="hidden sm:inline">{label}</span>
    </span>
  );
}

export function HealthIndicator() {
  const { data, error } = usePolling(api.health, 10_000);
  const apiStatus: ComponentStatus | undefined = error ? "error" : data?.status;

  return (
    <div className="flex h-9 items-center gap-3 rounded-full border bg-card/60 px-3.5 text-xs text-muted-foreground sm:gap-4">
      <Dot label="API" status={apiStatus} />
      <Dot label="PostgreSQL" status={error ? undefined : data?.database} />
      <Dot label="Redis" status={error ? undefined : data?.redis} />
    </div>
  );
}
