import { Navigate, useSearchParams } from "react-router";

import { useAuth } from "./authContext";
import { UsersSection } from "./UsersSection";

/**
 * Usuarios (/users, `user.manage`): altas, roles, visibilidad de clientes y contraseñas. El
 * registro de auditoría tiene su propia página (/audit); el antiguo `/users?seccion=auditoria`
 * redirige a ella.
 */
export function UsersPage() {
  const [params] = useSearchParams();
  const { can } = useAuth();
  if (params.get("seccion") === "auditoria") return <Navigate to="/audit" replace />;
  if (!can("user.manage")) return <Navigate to="/" replace />;

  return (
    <section className="relative min-h-0 min-w-0 flex-1 overflow-y-auto">
      <div className="mx-auto grid max-w-4xl gap-4 p-4 sm:p-6">
        <div>
          <h2 className="text-lg font-semibold tracking-tight">Usuarios</h2>
          <p className="text-sm text-muted-foreground">
            Altas, roles, visibilidad de clientes y contraseñas de los usuarios locales.
          </p>
        </div>
        <UsersSection />
      </div>
    </section>
  );
}
