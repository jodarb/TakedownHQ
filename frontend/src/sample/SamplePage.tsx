// Vista de ejemplo (eliminable): triage de un timeline forense en paneles divididos.
// Demuestra el patrón completo: API → Celery → PostgreSQL → tabla virtualizada.
import { useState } from "react";
import { Shield } from "lucide-react";

import { ThemeToggle } from "@/components/common/ThemeToggle";
import { usePolling } from "@/hooks/usePolling";
import { jobsApi } from "@/services/jobs";

import { HealthIndicator } from "./HealthIndicator";
import { JobsPanel } from "./JobsPanel";
import { TimelinePanel } from "./TimelinePanel";

export function SamplePage() {
  const jobs = usePolling(jobsApi.list, 2_000);
  const [selectedId, setSelectedId] = useState<string | null>(null);

  // Si no hay selección (o se eliminó), usar la ingesta más reciente.
  const selectedJob = jobs.data?.find((j) => j.id === selectedId) ?? jobs.data?.[0] ?? null;

  return (
    <div className="flex h-dvh flex-col">
      <header className="relative shrink-0 overflow-hidden border-b">
        {/* Halo decorativo con el color primario */}
        <div
          aria-hidden
          className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_60%_120%_at_0%_0%,var(--color-primary)_0%,transparent_60%)] opacity-[0.08]"
        />
        <div className="relative flex h-24 items-center gap-4 px-4 sm:px-6">
          <div className="flex size-10 shrink-0 items-center justify-center rounded-xl sm:size-12 bg-gradient-to-br from-primary to-info text-primary-foreground shadow-lg shadow-primary/20">
            <Shield className="size-5 sm:size-6" />
          </div>
          <div className="min-w-0">
            <h1 className="flex items-center gap-2.5 text-lg font-semibold tracking-tight sm:text-2xl">
              <span className="truncate">Timeline Explorer</span>
              <span className="hidden rounded-full border px-2 py-0.5 text-xs font-medium tracking-normal text-muted-foreground sm:inline">
                ejemplo
              </span>
            </h1>
            <p className="mt-0.5 hidden truncate text-base text-muted-foreground sm:block">
              Triage de timeline forense · MFT, EVTX, Prefetch y Registro
            </p>
          </div>
          <div className="ml-auto flex items-center gap-2 sm:gap-3">
            <HealthIndicator />
            <ThemeToggle />
          </div>
        </div>
      </header>

      <div className="flex min-h-0 flex-1 flex-col md:flex-row">
        <aside className="flex max-h-[40dvh] shrink-0 flex-col border-b md:max-h-none md:w-80 md:border-r md:border-b-0">
          <JobsPanel
            jobs={jobs.data}
            selectedId={selectedJob?.id ?? null}
            onSelect={setSelectedId}
            onChange={jobs.refresh}
          />
        </aside>
        <TimelinePanel key={selectedJob?.id ?? "none"} job={selectedJob} />
      </div>
    </div>
  );
}
