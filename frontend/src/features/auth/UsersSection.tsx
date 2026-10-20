import { useCallback, useEffect, useId, useState, type FormEvent } from "react";
import { KeyRound, Loader2, Pencil, Plus, Power, Shuffle } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { formatUtc } from "@/lib/utils";
import { usersApi } from "@/services/auth";
import { PASSWORD_MIN, type Perm, type UserRead, type UserRole } from "@/types/auth";

import { GRANTABLE, ROLE_HELP, ROLE_LABEL, useAuth } from "./authContext";

const ROLES: UserRole[] = ["reader", "analyst", "admin", "master"];

/** Contraseña temporal aleatoria (el usuario la cambia al entrar). */
function randomPassword(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(15));
  return btoa(String.fromCharCode(...bytes)).replace(/[+/=]/g, "").slice(0, 20);
}

/**
 * Configuración → Usuarios (admins y masters). Alta con contraseña temporal, rol, permisos
 * adicionales, desactivar y contraseña temporal nueva. Las reglas las aplica el backend
 * (services/user_service.py): solo un master gestiona masters; nadie cambia su propio rol ni se
 * desactiva; siempre queda un master activo.
 */
export function UsersSection() {
  const { user: me } = useAuth();
  const [users, setUsers] = useState<UserRead[] | null>(null);
  // Hora de la carga: para saber qué bloqueos siguen vigentes sin leer el reloj al pintar.
  const [loadedAt, setLoadedAt] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState<UserRead | "new" | null>(null);
  const [resetting, setResetting] = useState<UserRead | null>(null);

  const load = useCallback(() => {
    usersApi
      .list()
      .then((list) => {
        setUsers(list);
        setLoadedAt(Date.now());
      })
      .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)));
  }, []);
  useEffect(load, [load]);

  const meMaster = me.role === "master";
  /** ¿Puede tocar a este usuario? (un admin no toca masters). */
  const canTouch = (u: UserRead) => meMaster || u.role !== "master";

  async function toggleActive(u: UserRead) {
    const verb = u.is_active ? "Desactivar" : "Reactivar";
    if (!window.confirm(`¿${verb} a «${u.name}»?${u.is_active ? " Se cerrarán sus sesiones." : ""}`)) {
      return;
    }
    setError(null);
    try {
      await usersApi.update(u.id, { is_active: !u.is_active });
      load();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-start gap-3">
        <p className="min-w-0 flex-1 text-sm text-muted-foreground">
          Usuarios locales. Los nuevos entran con una contraseña temporal que tienen que cambiar.
          No se borran: se desactivan, para conservar quién hizo cada cosa.
        </p>
        <Button onClick={() => setEditing("new")}>
          <Plus /> Nuevo usuario
        </Button>
      </div>
      {error && <p className="text-sm text-destructive">{error}</p>}
      {!users && !error && <Loader2 className="size-5 animate-spin text-muted-foreground" />}

      {users && (
        <Card className="py-0">
          <CardContent className="p-0">
            <ul className="divide-y">
              {users.map((u) => {
                const locked = u.locked_until !== null && Date.parse(u.locked_until) > loadedAt;
                const self = u.id === me.id;
                return (
                  <li
                    key={u.id}
                    className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3 text-sm"
                  >
                    <div className="grid min-w-48 flex-1 gap-0.5">
                      <span className="flex flex-wrap items-center gap-2">
                        <span className={u.is_active ? "font-medium" : "text-muted-foreground line-through"}>
                          {u.name}
                        </span>
                        <Badge variant={u.role === "master" || u.role === "admin" ? "default" : "secondary"}>
                          {ROLE_LABEL[u.role]}
                        </Badge>
                        {u.extra_permissions.map((p) => (
                          <Badge key={p} variant="outline">
                            {GRANTABLE[u.role]?.find((g) => g.perm === p)?.label ?? p}
                          </Badge>
                        ))}
                        {self && <span className="text-xs text-muted-foreground">(tú)</span>}
                        {!u.is_active && <Badge variant="outline">Desactivado</Badge>}
                        {locked && (
                          <Badge variant="outline" className="border-warning/50 text-warning">
                            Bloqueado
                          </Badge>
                        )}
                        {u.is_active && u.must_change_password && (
                          <Badge variant="outline">Contraseña temporal</Badge>
                        )}
                      </span>
                      <span className="text-xs text-muted-foreground">
                        <span className="font-mono">{u.username}</span> · último acceso{" "}
                        {u.last_login_at ? (
                          <span className="font-mono">{formatUtc(u.last_login_at)}</span>
                        ) : (
                          "nunca"
                        )}
                      </span>
                    </div>
                    {canTouch(u) && (
                      <div className="flex shrink-0 gap-1">
                        <Button size="sm" variant="ghost" onClick={() => setEditing(u)}>
                          <Pencil /> Editar
                        </Button>
                        <Button size="sm" variant="ghost" onClick={() => setResetting(u)}>
                          <KeyRound /> Contraseña
                        </Button>
                        {!self && (
                          <Button
                            size="sm"
                            variant="ghost"
                            className={u.is_active ? "hover:text-destructive" : ""}
                            onClick={() => void toggleActive(u)}
                          >
                            <Power /> {u.is_active ? "Desactivar" : "Reactivar"}
                          </Button>
                        )}
                      </div>
                    )}
                  </li>
                );
              })}
            </ul>
          </CardContent>
        </Card>
      )}

      <Dialog open={editing !== null} onOpenChange={(open) => !open && setEditing(null)}>
        <DialogContent className="sm:max-w-md">
          {editing && (
            <UserForm
              user={editing === "new" ? null : editing}
              self={editing !== "new" && editing.id === me.id}
              allowMaster={meMaster}
              onDone={() => {
                setEditing(null);
                load();
              }}
              onCancel={() => setEditing(null)}
            />
          )}
        </DialogContent>
      </Dialog>

      <Dialog open={resetting !== null} onOpenChange={(open) => !open && setResetting(null)}>
        <DialogContent className="sm:max-w-sm">
          {resetting && (
            <ResetPasswordForm
              user={resetting}
              onDone={() => {
                setResetting(null);
                load();
              }}
              onCancel={() => setResetting(null)}
            />
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}

function PasswordField({
  id,
  value,
  onChange,
}: {
  id: string;
  value: string;
  onChange: (value: string) => void;
}) {
  const tooShort = value.length > 0 && value.length < PASSWORD_MIN;
  return (
    <div className="grid gap-1.5">
      <Label htmlFor={id}>Contraseña temporal</Label>
      <div className="flex gap-2">
        <Input
          id={id}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          autoComplete="off"
          className="font-mono"
          aria-invalid={tooShort}
        />
        <Button type="button" variant="outline" onClick={() => onChange(randomPassword())}>
          <Shuffle /> Generar
        </Button>
      </div>
      <p className={tooShort ? "text-xs text-destructive" : "text-xs text-muted-foreground"}>
        Al menos {PASSWORD_MIN} caracteres. Pásasela al usuario: tendrá que cambiarla al entrar.
      </p>
    </div>
  );
}

function UserForm({
  user,
  self,
  allowMaster,
  onDone,
  onCancel,
}: {
  /** null = alta. */
  user: UserRead | null;
  self: boolean;
  allowMaster: boolean;
  onDone: () => void;
  onCancel: () => void;
}) {
  const id = useId();
  const [username, setUsername] = useState(user?.username ?? "");
  const [displayName, setDisplayName] = useState(user?.display_name ?? "");
  const [role, setRole] = useState<UserRole>(user?.role ?? "analyst");
  const [extras, setExtras] = useState<Perm[]>(user?.extra_permissions ?? []);
  const [password, setPassword] = useState(() => (user ? "" : randomPassword()));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const grantable = GRANTABLE[role] ?? [];
  const roles = ROLES.filter((r) => r !== "master" || allowMaster || user?.role === "master");

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    // Solo los permisos adicionales que admite el rol elegido.
    const extraPermissions = extras.filter((p) => grantable.some((g) => g.perm === p));
    try {
      if (user) {
        await usersApi.update(user.id, {
          display_name: displayName.trim() || null,
          ...(self ? {} : { role }),
          extra_permissions: extraPermissions,
        });
      } else {
        await usersApi.create({
          username: username.trim(),
          display_name: displayName.trim() || null,
          role,
          extra_permissions: extraPermissions,
          password,
        });
      }
      onDone();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={(e) => void submit(e)} className="grid gap-4">
      <DialogHeader>
        <DialogTitle>{user ? `Editar ${user.name}` : "Nuevo usuario"}</DialogTitle>
        {!user && (
          <DialogDescription>
            Entrará con la contraseña temporal y tendrá que cambiarla.
          </DialogDescription>
        )}
      </DialogHeader>
      <div className="grid gap-1.5">
        <Label htmlFor={`${id}-username`}>Usuario</Label>
        <Input
          id={`${id}-username`}
          value={username}
          onChange={(e) => setUsername(e.target.value)}
          disabled={user !== null}
          autoComplete="off"
          className="font-mono"
          required
        />
        {!user && (
          <p className="text-xs text-muted-foreground">
            Letras, números, «.», «_» o «-». No se puede cambiar después.
          </p>
        )}
      </div>
      <div className="grid gap-1.5">
        <Label htmlFor={`${id}-name`}>
          Nombre <span className="font-normal text-muted-foreground">(opcional)</span>
        </Label>
        <Input
          id={`${id}-name`}
          value={displayName}
          onChange={(e) => setDisplayName(e.target.value)}
          placeholder="Ejemplo: Ana Pérez"
        />
      </div>
      <div className="grid gap-1.5">
        <Label htmlFor={`${id}-role`}>Rol</Label>
        <Select value={role} onValueChange={(v) => setRole(v as UserRole)} disabled={self}>
          <SelectTrigger id={`${id}-role`} className="w-full">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {roles.map((r) => (
              <SelectItem key={r} value={r} description={ROLE_HELP[r]}>
                {ROLE_LABEL[r]}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <p className="text-xs text-muted-foreground">
          {self ? "No puedes cambiar tu propio rol." : ROLE_HELP[role]}
        </p>
      </div>
      {grantable.length > 0 && (
        <div className="grid gap-2">
          <span className="text-sm font-medium">Permisos adicionales</span>
          {grantable.map((g) => (
            <label key={g.perm} className="flex items-center gap-2 text-sm">
              <Checkbox
                checked={extras.includes(g.perm)}
                onCheckedChange={(v) =>
                  setExtras((list) =>
                    v === true ? [...list, g.perm] : list.filter((p) => p !== g.perm),
                  )
                }
              />
              {g.label}
            </label>
          ))}
        </div>
      )}
      {!user && <PasswordField id={`${id}-password`} value={password} onChange={setPassword} />}
      {error && <p className="text-sm text-destructive">{error}</p>}
      <DialogFooter>
        <Button type="button" variant="ghost" onClick={onCancel}>
          Cancelar
        </Button>
        <Button
          type="submit"
          disabled={busy || !username.trim() || (!user && password.length < PASSWORD_MIN)}
        >
          {busy && <Loader2 className="animate-spin" />}
          {user ? "Guardar" : "Crear usuario"}
        </Button>
      </DialogFooter>
    </form>
  );
}

function ResetPasswordForm({
  user,
  onDone,
  onCancel,
}: {
  user: UserRead;
  onDone: () => void;
  onCancel: () => void;
}) {
  const id = useId();
  const [password, setPassword] = useState(randomPassword);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await usersApi.resetPassword(user.id, password);
      onDone();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={(e) => void submit(e)} className="grid gap-4">
      <DialogHeader>
        <DialogTitle>Contraseña temporal</DialogTitle>
        <DialogDescription>
          Para «{user.name}». Se cierran sus sesiones y se desbloquea si estaba bloqueado.
        </DialogDescription>
      </DialogHeader>
      <PasswordField id={`${id}-password`} value={password} onChange={setPassword} />
      {error && <p className="text-sm text-destructive">{error}</p>}
      <DialogFooter>
        <Button type="button" variant="ghost" onClick={onCancel}>
          Cancelar
        </Button>
        <Button type="submit" disabled={busy || password.length < PASSWORD_MIN}>
          {busy && <Loader2 className="animate-spin" />}
          Poner contraseña
        </Button>
      </DialogFooter>
    </form>
  );
}
