import type { EventSource } from "@/types/jobs";

export const SOURCES: EventSource[] = ["MFT", "EVTX", "Prefetch", "Registry"];

export const SOURCE_STYLES: Record<EventSource, string> = {
  MFT: "text-info",
  EVTX: "text-warning",
  Prefetch: "text-success",
  Registry: "text-primary",
};
