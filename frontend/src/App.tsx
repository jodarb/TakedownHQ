// Punto de entrada de la UI. Cada herramienta define aquí su propio layout.
import { ThemeToggle } from "@/components/common/ThemeToggle";

export default function App() {
  return (
    <main className="flex h-dvh flex-col items-center justify-center gap-4">
      <h1 className="text-2xl font-semibold tracking-tight">Nuevo proyecto</h1>
      <p className="text-sm text-muted-foreground">Edita src/App.tsx para empezar.</p>
      <ThemeToggle />
    </main>
  );
}
