import { useCallback, useEffect, useState } from "react";

import { clientsApi } from "@/services/clients";
import type { ClientRead } from "@/types/clients";

/** Lista de clientes con recarga manual tras crear, editar o borrar. */
export function useClients() {
  const [clients, setClients] = useState<ClientRead[] | null>(null);
  const [error, setError] = useState<Error | null>(null);

  const refresh = useCallback(async () => {
    try {
      setClients(await clientsApi.list());
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err : new Error(String(err)));
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  return { clients, error, refresh };
}
