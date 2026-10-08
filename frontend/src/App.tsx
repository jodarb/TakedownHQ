// Punto de entrada de la UI: clientes a la izquierda, registro de activos a la derecha.
import { useState } from "react";
import { ShieldX } from "lucide-react";

import { HealthIndicator } from "@/components/common/HealthIndicator";
import { ThemeToggle } from "@/components/common/ThemeToggle";
import { ClientsSidebar, type ClientFilter } from "@/features/clients/ClientsSidebar";
import { useClients } from "@/features/clients/useClients";
import { AssetsPanel } from "@/features/assets/AssetsPanel";

export default function App() {
  const { clients, refresh } = useClients();
  const [clientFilter, setClientFilter] = useState<ClientFilter>("all");

  return (
    <div className="flex h-dvh flex-col">
      <header className="flex h-16 shrink-0 items-center gap-3 border-b px-4 sm:px-6">
        <div className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-gradient-to-br from-primary to-info text-primary-foreground shadow-md shadow-primary/20">
          <ShieldX className="size-5" />
        </div>
        <div className="min-w-0">
          <h1 className="text-lg font-semibold tracking-tight">TakedownHQ</h1>
          <p className="hidden truncate text-xs text-muted-foreground sm:block">
            Registro de activos de takedown
          </p>
        </div>
        <div className="ml-auto flex items-center gap-2 sm:gap-3">
          <HealthIndicator />
          <ThemeToggle />
        </div>
      </header>

      <div className="flex min-h-0 flex-1 flex-col md:flex-row">
        <aside className="flex max-h-[35dvh] shrink-0 flex-col border-b md:max-h-none md:w-72 md:border-r md:border-b-0">
          <ClientsSidebar
            clients={clients}
            selected={clientFilter}
            onSelect={setClientFilter}
            onChange={refresh}
          />
        </aside>
        <AssetsPanel
          clients={clients ?? []}
          clientFilter={clientFilter}
          onChange={() => void refresh()}
        />
      </div>
    </div>
  );
}
