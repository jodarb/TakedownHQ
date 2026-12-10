import { History, Users } from "lucide-react";
import { Navigate, useSearchParams } from "react-router";

import { SectionTab } from "@/components/common/SectionTab";

import { AuditSection } from "./AuditSection";
import { useAuth } from "./authContext";
import type { UsersSectionKey } from "./usersLinks";
import { UsersSection } from "./UsersSection";

/**
 * Usuarios (/users), en subsecciones (`?seccion=auditoria`; sin parámetro, Usuarios): gestión de
 * usuarios con `user.manage` y registro de auditoría con `audit.read`. Sin ninguno de los dos,
 * vuelve a la lista de activos.
 */
export function UsersPage() {
  const [params, setParams] = useSearchParams();
  const { can } = useAuth();
  const allowed: UsersSectionKey[] = [];
  if (can("user.manage")) allowed.push("usuarios");
  if (can("audit.read")) allowed.push("auditoria");
  if (allowed.length === 0) return <Navigate to="/" replace />;

  const requested = (params.get("seccion") ?? "usuarios") as UsersSectionKey;
  const section = allowed.includes(requested) ? requested : allowed[0];

  function show(next: UsersSectionKey) {
    setParams(next === "usuarios" ? {} : { seccion: next }, { replace: true });
  }

  return (
    <section className="relative min-h-0 min-w-0 flex-1 overflow-y-auto">
      <div className="mx-auto grid max-w-4xl gap-4 p-4 sm:p-6">
        <div>
          <h2 className="text-lg font-semibold tracking-tight">Usuarios</h2>
          <p className="text-sm text-muted-foreground">
            Altas, roles, visibilidad de clientes y contraseñas de los usuarios locales, y registro
            de auditoría de sus acciones.
          </p>
        </div>

        {allowed.length > 1 && (
          <div
            role="tablist"
            aria-label="Subsecciones de usuarios"
            className="flex w-fit flex-wrap gap-1 rounded-lg border bg-muted/30 p-1"
          >
            <SectionTab
              active={section === "usuarios"}
              onClick={() => show("usuarios")}
              icon={<Users className="size-4" />}
            >
              Usuarios
            </SectionTab>
            <SectionTab
              active={section === "auditoria"}
              onClick={() => show("auditoria")}
              icon={<History className="size-4" />}
            >
              Auditoría
            </SectionTab>
          </div>
        )}

        {section === "auditoria" ? <AuditSection /> : <UsersSection />}
      </div>
    </section>
  );
}
