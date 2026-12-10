import { useState } from "react";
import { TriangleAlert } from "lucide-react";

import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";

import { useAuth } from "./authContext";
import { ChangePasswordForm } from "./ChangePasswordForm";

/** Aviso bajo el logo mientras la sesión use la contraseña por defecto (`admin`), como en
 *  IntelChecker. «Cámbiala» abre el cambio de contraseña; al cambiarla, el aviso desaparece. */
export function DefaultPasswordWarning() {
  const { user, setUser } = useAuth();
  const [changing, setChanging] = useState(false);
  if (!user.default_password) return null;

  return (
    <>
      <div
        role="alert"
        className="inline-flex items-center gap-2 rounded-md border-2 border-yellow-500/60 bg-yellow-500/10 px-3 py-1.5 text-xs text-yellow-800 sm:whitespace-nowrap dark:text-yellow-200"
      >
        <TriangleAlert className="size-4 shrink-0 text-yellow-600 dark:text-yellow-400" />
        <span>
          Contraseña por defecto. Cámbiala antes de pasar a producción:{" "}
          <button
            type="button"
            onClick={() => setChanging(true)}
            className="font-semibold underline underline-offset-2 hover:no-underline"
          >
            Cambiar contraseña
          </button>
        </span>
      </div>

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
