// Enlaces a las subsecciones de Usuarios (/users?seccion=…).

export type UsersSectionKey = "usuarios" | "auditoria";

/** Ruta de una subsección; sin parámetro, la lista de usuarios. */
export function usersPath(section: UsersSectionKey = "usuarios"): string {
  return section === "usuarios" ? "/users" : `/users?seccion=${section}`;
}
