// Enlaces a las subsecciones de Configuración (/settings?seccion=…).

export type SettingsSection =
  | "general"
  | "herramientas"
  | "vps"
  | "legitimos";

export const SETTINGS_SECTIONS: SettingsSection[] = [
  "general",
  "herramientas",
  "vps",
  "legitimos",
];

/** Ruta de una subsección; en Herramientas, `query` filtra por nombre (`?q=`). */
export function settingsPath(section: SettingsSection = "general", query?: string): string {
  const params = new URLSearchParams();
  if (section !== "general") params.set("seccion", section);
  if (query) params.set("q", query);
  const search = params.toString();
  return `/settings${search ? `?${search}` : ""}`;
}
