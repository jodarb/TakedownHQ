// Logo de la organización que despliega la app: `logo-light.png` (tema claro) y `logo-dark.png`
// (tema oscuro) en la raíz del repositorio (ignorados por git). Alias `@branding`
// (vite.config.ts): la raíz del repo en local, `/branding` en Docker. Globs y no imports porque
// los dos son opcionales: si falta uno, el mapa queda vacío y la compilación sigue. Se resuelven
// al compilar: añadir, cambiar o quitar un logo pide reconstruir el frontend.
const light = Object.values(
  import.meta.glob<string>("@branding/logo-light.png", { eager: true, query: "?url", import: "default" }),
)[0];
const dark = Object.values(
  import.meta.glob<string>("@branding/logo-dark.png", { eager: true, query: "?url", import: "default" }),
)[0];

/** URL del logo de empresa para cada tema (si solo hay uno, sirve para los dos), o null. */
const either = light ?? dark;
export const companyLogo: { light: string; dark: string } | null = either
  ? { light: light ?? either, dark: dark ?? either }
  : null;
