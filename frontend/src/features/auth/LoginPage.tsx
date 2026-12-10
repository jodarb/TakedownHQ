import { useState, type FormEvent, type ReactNode } from "react";
import { Loader2 } from "lucide-react";

import { ThemeToggle } from "@/components/common/ThemeToggle";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { authApi } from "@/services/auth";
import type { Me } from "@/types/auth";

/** Marco de las pantallas sin sesión: logo, título y una tarjeta centrada. */
export function LoginShell({
  title,
  description,
  children,
}: {
  title: string;
  description?: string;
  children: ReactNode;
}) {
  return (
    <div className="relative flex min-h-dvh flex-col items-center justify-center gap-6 p-4">
      <div className="absolute top-4 right-4">
        <ThemeToggle />
      </div>
      <div className="flex flex-col items-center gap-2">
        <img src="/logo.png" alt="" className="h-24 w-auto" />
        <h1 className="brand-wordmark flex flex-col items-center">
          <span className="text-[2.5rem]">
            <span className="brand-ink">TAKEDOWN</span>
            <span className="brand-steel">HQ</span>
          </span>
          <span className="brand-tagline mt-1 text-[0.6rem] font-semibold text-muted-foreground uppercase">
            Gestión de takedowns
          </span>
        </h1>
      </div>
      <Card className="w-full max-w-sm">
        <CardHeader>
          <CardTitle className="text-base">{title}</CardTitle>
          {description && <CardDescription>{description}</CardDescription>}
        </CardHeader>
        <CardContent>{children}</CardContent>
      </Card>
    </div>
  );
}

export function LoginPage({ onLogin }: { onLogin: (user: Me) => void }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      onLogin(await authApi.login(username, password));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setPassword("");
    } finally {
      setBusy(false);
    }
  }

  return (
    <LoginShell title="Iniciar sesión">
      <form onSubmit={(e) => void submit(e)} className="grid gap-4">
        <div className="grid gap-1.5">
          <Label htmlFor="login-username">Usuario</Label>
          <Input
            id="login-username"
            autoComplete="username"
            autoFocus
            required
            value={username}
            onChange={(e) => setUsername(e.target.value)}
          />
        </div>
        <div className="grid gap-1.5">
          <Label htmlFor="login-password">Contraseña</Label>
          <Input
            id="login-password"
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </div>
        {error && <p className="text-sm text-destructive">{error}</p>}
        <Button type="submit" disabled={busy || !username || !password}>
          {busy && <Loader2 className="animate-spin" />}
          Entrar
        </Button>
      </form>
    </LoginShell>
  );
}
