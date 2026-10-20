import { useState } from "react";
import { KeyRound, LogOut, UserRound } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";

import { ROLE_LABEL, useAuth } from "./authContext";
import { ChangePasswordForm } from "./ChangePasswordForm";

/** Usuario de la sesión en la cabecera: nombre y rol, cambiar contraseña y cerrar sesión. */
export function UserMenu() {
  const { user, logout, setUser } = useAuth();
  const [changing, setChanging] = useState(false);

  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="outline" className="h-9 gap-2 rounded-full px-3.5">
            <UserRound />
            <span className="hidden max-w-40 truncate sm:inline">{user.name}</span>
            <span className="hidden text-xs text-muted-foreground lg:inline">
              {ROLE_LABEL[user.role]}
            </span>
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="w-56">
          <DropdownMenuLabel className="grid gap-0.5">
            <span className="truncate">{user.name}</span>
            <span className="truncate font-mono text-xs font-normal text-muted-foreground">
              {user.username} · {ROLE_LABEL[user.role]}
            </span>
          </DropdownMenuLabel>
          <DropdownMenuSeparator />
          <DropdownMenuItem onSelect={() => setChanging(true)}>
            <KeyRound />
            Cambiar contraseña
          </DropdownMenuItem>
          <DropdownMenuItem onSelect={() => void logout()}>
            <LogOut />
            Cerrar sesión
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>

      <Dialog open={changing} onOpenChange={setChanging}>
        <DialogContent className="sm:max-w-sm">
          <DialogHeader>
            <DialogTitle>Cambiar contraseña</DialogTitle>
            <DialogDescription>Se cerrarán tus sesiones en otros navegadores.</DialogDescription>
          </DialogHeader>
          <ChangePasswordForm
            onChanged={(me) => {
              setUser(me);
              setChanging(false);
            }}
            onCancel={() => setChanging(false)}
          />
        </DialogContent>
      </Dialog>
    </>
  );
}
