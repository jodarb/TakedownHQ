import { useEffect, useState } from "react";

import { settingsApi } from "@/services/settings";
import type { AppSettingsRead } from "@/types/settings";

/** Configuración general (Configuración → General); null mientras carga o si no se pudo leer. */
export function useAppSettings(): AppSettingsRead | null {
  const [settings, setSettings] = useState<AppSettingsRead | null>(null);
  useEffect(() => {
    let cancelled = false;
    settingsApi
      .get()
      .then((s) => !cancelled && setSettings(s))
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, []);
  return settings;
}
