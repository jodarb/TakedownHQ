import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { Loader2 } from "lucide-react";

import { ApiError, UNAUTHORIZED_EVENT } from "@/services/api";
import { authApi } from "@/services/auth";
import type { Me, Perm } from "@/types/auth";

import { AuthContext, type AuthContextValue } from "./authContext";
import { ChangePasswordForm } from "./ChangePasswordForm";
import { LoginPage, LoginShell } from "./LoginPage";

/**
 * Sesión: pregunta quién es el usuario al arrancar (`GET /auth/me`) y, según la respuesta, muestra
 * el login, el cambio obligatorio de contraseña (contraseña temporal) o la app. Si la API responde
 * 401 en cualquier momento (sesión caducada o cerrada), vuelve al login.
 */
export function AuthGate({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<Me | null | undefined>(undefined);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    authApi
      .me()
      .then(setUser)
      .catch((err: unknown) => {
        if (err instanceof ApiError && err.status === 401) setUser(null);
        else setError(err instanceof Error ? err.message : String(err));
      });
    const expired = () => setUser(null);
    window.addEventListener(UNAUTHORIZED_EVENT, expired);
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, expired);
  }, []);

  const logout = useCallback(async () => {
    try {
      await authApi.logout();
    } finally {
      setUser(null);
    }
  }, []);

  const value = useMemo<AuthContextValue | null>(() => {
    if (!user) return null;
    const perms = new Set<Perm>(user.permissions);
    return {
      user,
      can: (perm) => perms.has(perm),
      seesUnassigned: user.sees_all_clients || user.see_unassigned,
      logout,
      setUser,
    };
  }, [user, logout]);

  if (user === undefined) {
    return (
      <div className="flex h-dvh items-center justify-center text-sm text-muted-foreground">
        {error ? (
          <p className="text-destructive">No se pudo conectar con la API: {error}</p>
        ) : (
          <Loader2 className="size-5 animate-spin" />
        )}
      </div>
    );
  }
  if (user === null || value === null) return <LoginPage onLogin={setUser} />;
  if (user.must_change_password) {
    return (
      <LoginShell
        title="Cambia tu contraseña"
        description="Estás usando una contraseña temporal. Elige una nueva para continuar."
      >
        <ChangePasswordForm onChanged={setUser} onCancel={() => void logout()} cancelLabel="Salir" />
      </LoginShell>
    );
  }
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
