import { createContext, useContext } from "react";

import type { Me, Perm, UserRole } from "@/types/auth";

export interface AuthContextValue {
  user: Me;
  /** ¿Tiene el permiso? Para ocultar o desactivar lo que no puede hacer (el backend lo impide
   *  igualmente). */
  can: (perm: Perm) => boolean;
  /** ¿Ve los activos sin cliente? (si no, no puede dejar un activo sin cliente). */
  seesUnassigned: boolean;
  logout: () => Promise<void>;
  /** Tras cambiar algo del propio usuario (p. ej. la contraseña). */
  setUser: (user: Me) => void;
}

export const AuthContext = createContext<AuthContextValue | null>(null);

/** Usuario de la sesión. Solo dentro de `AuthGate` (toda la app tras el login). */
export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth fuera de AuthGate");
  return ctx;
}

/** Atajo: `const canWrite = useCan("asset.write")`. */
export function useCan(perm: Perm): boolean {
  return useAuth().can(perm);
}

export const ROLE_LABEL: Record<UserRole, string> = {
  reader: "Lector",
  analyst: "Analista",
  admin: "Admin",
  master: "Master",
};

export const ROLE_HELP: Record<UserRole, string> = {
  reader: "Solo lee y exporta IOCs. No puede cambiar nada.",
  analyst:
    "Da de alta y edita activos, lanza herramientas, marca IOCs y añade o edita proveedores. No cambia la configuración ni borra.",
  admin:
    "Además, clientes, borrado de activos e IOCs, proveedores, configuración, usuarios y auditoría.",
  master: "Como admin y, además, gestiona a otros masters.",
};

/** Permisos que se pueden dar a un analista además de los de su rol (core/permissions.GRANTABLE). */
export const GRANTABLE: Partial<Record<UserRole, { perm: Perm; label: string }[]>> = {
  analyst: [{ perm: "ioc.delete", label: "Puede borrar IOCs" }],
};
