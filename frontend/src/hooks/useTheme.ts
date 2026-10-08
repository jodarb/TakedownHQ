import { useSyncExternalStore } from "react";

export type Theme = "light" | "dark";

// Mantener sincronizado con el script inline de index.html (evita el parpadeo al cargar).
const STORAGE_KEY = "theme";

const listeners = new Set<() => void>();

function readStoredTheme(): Theme {
  try {
    if (localStorage.getItem(STORAGE_KEY) === "light") return "light";
  } catch {
    // localStorage no disponible (modo privado, etc.)
  }
  return "dark";
}

let current: Theme = readStoredTheme();

export function setTheme(theme: Theme): void {
  current = theme;
  try {
    localStorage.setItem(STORAGE_KEY, theme);
  } catch {
    // Se aplica igualmente aunque no se pueda persistir.
  }
  document.documentElement.classList.toggle("dark", theme === "dark");
  listeners.forEach((listener) => listener());
}

export function toggleTheme(): void {
  setTheme(current === "dark" ? "light" : "dark");
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/** Tema claro/oscuro. Oscuro por defecto; la elección se persiste en localStorage. */
export function useTheme() {
  const theme = useSyncExternalStore(subscribe, () => current);
  return { theme, setTheme, toggleTheme };
}
