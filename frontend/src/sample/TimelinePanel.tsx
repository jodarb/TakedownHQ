import { useState } from "react";
import { Search } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useDebouncedValue } from "@/hooks/useDebouncedValue";
import { cn } from "@/lib/utils";
import type { EventSource, JobRead } from "@/types/jobs";

import { SOURCES, SOURCE_STYLES } from "./sources";
import { TimelineTable } from "./TimelineTable";
import { useTimelineEvents } from "./useTimelineEvents";

export function TimelinePanel({ job }: { job: JobRead | null }) {
  const [query, setQuery] = useState("");
  const [source, setSource] = useState<EventSource | undefined>(undefined);
  const q = useDebouncedValue(query.trim());

  const timeline = useTimelineEvents(job?.id ?? null, {
    q,
    source,
    refreshKey: `${job?.status}:${job?.event_count}`,
  });

  if (!job) {
    return (
      <section className="flex flex-1 items-center justify-center text-sm text-muted-foreground">
        Selecciona una ingesta para ver su timeline.
      </section>
    );
  }

  return (
    <section className="flex min-h-0 min-w-0 flex-1 flex-col">
      <div className="flex flex-wrap items-center gap-2 border-b p-3">
        <div className="relative min-w-48 flex-1">
          <Search className="absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Buscar ruta, acción o hash (p. ej. Public, 4624, service_installed)"
            className="pl-8 font-mono text-xs"
            aria-label="Buscar en el timeline"
          />
        </div>
        <div className="flex flex-wrap gap-1" role="group" aria-label="Filtrar por fuente">
          <Button
            size="sm"
            variant={source === undefined ? "secondary" : "ghost"}
            aria-pressed={source === undefined}
            onClick={() => setSource(undefined)}
          >
            Todas
          </Button>
          {SOURCES.map((s) => (
            <Button
              key={s}
              size="sm"
              variant={source === s ? "secondary" : "ghost"}
              aria-pressed={source === s}
              onClick={() => setSource(source === s ? undefined : s)}
            >
              <span className={cn("size-1.5 rounded-full bg-current", SOURCE_STYLES[s])} />
              {s}
            </Button>
          ))}
        </div>
        <span className="ml-auto font-mono text-xs text-muted-foreground">
          {timeline.total.toLocaleString("es-ES")} / {job.event_count.toLocaleString("es-ES")} eventos
        </span>
      </div>

      {timeline.error ? (
        <p className="p-3 text-sm text-destructive">Error al cargar eventos: {timeline.error.message}</p>
      ) : job.status !== "success" && timeline.total === 0 ? (
        <p className="p-3 text-sm text-muted-foreground">
          La ingesta está en estado <span className="font-mono">{job.status}</span>…
        </p>
      ) : (
        <TimelineTable
          items={timeline.items}
          hasMore={timeline.hasMore}
          loading={timeline.loading}
          onLoadMore={timeline.loadMore}
        />
      )}
    </section>
  );
}
