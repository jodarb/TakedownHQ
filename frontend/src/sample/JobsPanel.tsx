import { useState, type FormEvent } from "react";
import { Loader2, Play, Trash2 } from "lucide-react";

import { StatusBadge } from "@/components/common/StatusBadge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { cn, formatUtc } from "@/lib/utils";
import { jobsApi } from "@/services/jobs";
import type { JobRead } from "@/types/jobs";

interface JobsPanelProps {
  jobs: JobRead[] | null;
  selectedId: string | null;
  onSelect: (id: string) => void;
  onChange: () => Promise<void>;
}

export function JobsPanel({ jobs, selectedId, onSelect, onChange }: JobsPanelProps) {
  const [name, setName] = useState("");
  const [submitting, setSubmitting] = useState(false);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const trimmed = name.trim();
    if (!trimmed) return;
    setSubmitting(true);
    try {
      const job = await jobsApi.create({ name: trimmed });
      setName("");
      await onChange();
      onSelect(job.id);
    } finally {
      setSubmitting(false);
    }
  }

  async function onDelete(id: string) {
    await jobsApi.delete(id);
    await onChange();
  }

  return (
    <section className="flex min-h-0 flex-col">
      <div className="border-b p-3">
        <h2 className="mb-2 text-sm font-medium">Ingestas</h2>
        <form onSubmit={onSubmit} className="flex gap-2">
          <Input
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="p. ej. WKS-042 triage"
            aria-label="Nombre de la ingesta"
          />
          <Button type="submit" size="icon" disabled={submitting || !name.trim()} aria-label="Lanzar">
            {submitting ? <Loader2 className="animate-spin" /> : <Play />}
          </Button>
        </form>
        <p className="mt-2 text-xs text-muted-foreground">
          Genera un timeline sintético de ~25.000 eventos en un worker de Celery.
        </p>
      </div>

      <ul className="min-h-0 flex-1 overflow-y-auto">
        {jobs?.length === 0 && (
          <li className="p-3 text-sm text-muted-foreground">Lanza una ingesta para empezar.</li>
        )}
        {jobs?.map((job) => (
          <li key={job.id} className="group relative border-b">
            <button
              type="button"
              onClick={() => onSelect(job.id)}
              className={cn(
                "flex w-full flex-col gap-1 px-3 py-2 text-left hover:bg-accent/60",
                job.id === selectedId && "bg-accent",
              )}
            >
              <span className="flex items-center gap-2 pr-8">
                <span className="truncate text-sm font-medium">{job.name}</span>
                <StatusBadge status={job.status} />
              </span>
              <span className="font-mono text-xs text-muted-foreground">
                {formatUtc(job.created_at)} · {job.event_count.toLocaleString("es-ES")} eventos
              </span>
            </button>
            <Button
              variant="ghost"
              size="icon"
              className="absolute top-1/2 right-1 size-7 -translate-y-1/2 opacity-0 group-hover:opacity-100 focus-visible:opacity-100"
              onClick={() => void onDelete(job.id)}
              aria-label={`Eliminar ${job.name}`}
            >
              <Trash2 />
            </Button>
          </li>
        ))}
      </ul>
    </section>
  );
}
