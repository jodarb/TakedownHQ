import { useState, type FormEvent, type ReactNode } from "react";
import { Building2, IdCard, Inbox, Layers, Loader2, Plus, Trash2 } from "lucide-react";
import { Link } from "react-router";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils";
import { clientsApi } from "@/services/clients";
import type { ClientRead } from "@/types/clients";

import { useAuth } from "../auth/authContext";
import { CreditCounter } from "../credits/CreditCounter";

/** Filtro de cliente: todos, sin cliente o el id de un cliente concreto. */
export type ClientFilter = "all" | "unassigned" | (string & {});

interface ClientsSidebarProps {
  clients: ClientRead[] | null;
  /** `null` cuando la vista actual no está filtrada por cliente (p. ej. detalle de un activo). */
  selected: ClientFilter | null;
  onSelect: (filter: ClientFilter) => void;
  onChange: () => Promise<void>;
}

export function ClientsSidebar({ clients, selected, onSelect, onChange }: ClientsSidebarProps) {
  const [name, setName] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Crear y borrar clientes: solo admins.
  const { can, seesUnassigned } = useAuth();
  const canManage = can("client.manage");

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const trimmed = name.trim();
    if (!trimmed) return;
    setSubmitting(true);
    setError(null);
    try {
      const client = await clientsApi.create({ name: trimmed, notes: null });
      setName("");
      await onChange();
      onSelect(client.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSubmitting(false);
    }
  }

  async function onDelete(client: ClientRead) {
    if (!window.confirm(`¿Eliminar el cliente «${client.name}»?`)) return;
    setError(null);
    try {
      await clientsApi.delete(client.id);
      if (selected === client.id) onSelect("all");
      await onChange();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  return (
    <section className="flex min-h-0 flex-col">
      <div className="border-b p-3">
        <h2 className={cn("text-sm font-medium", canManage && "mb-2")}>Clientes</h2>
        {canManage && (
          <form onSubmit={onSubmit} className="flex gap-2">
            <Input
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Nuevo cliente"
              aria-label="Nombre del nuevo cliente"
            />
            <Button
              type="submit"
              size="icon"
              disabled={submitting || !name.trim()}
              aria-label="Añadir cliente"
            >
              {submitting ? <Loader2 className="animate-spin" /> : <Plus />}
            </Button>
          </form>
        )}
        {error && <p className="mt-2 text-xs text-destructive">{error}</p>}
      </div>

      <ul className="relative min-h-0 flex-1 overflow-y-auto py-1">
        <FilterItem active={selected === "all"} onClick={() => onSelect("all")} icon={<Layers />}>
          Todos los activos
        </FilterItem>
        {seesUnassigned && (
          <FilterItem
            active={selected === "unassigned"}
            onClick={() => onSelect("unassigned")}
            icon={<Inbox />}
          >
            Sin cliente
          </FilterItem>
        )}
        <li aria-hidden className="mx-3 my-1 border-t" />
        {clients?.length === 0 && (
          <li className="px-3 py-2 text-xs text-muted-foreground">Aún no hay clientes.</li>
        )}
        {clients?.map((client) => (
          <FilterItem
            key={client.id}
            active={selected === client.id}
            onClick={() => onSelect(client.id)}
            icon={<Building2 />}
            count={client.asset_count}
            // Créditos consumidos y restantes: solo si la opción general está activada y el
            // cliente tiene créditos (si no, el backend no los envía).
            detail={client.credits && <CreditCounter credits={client.credits} />}
            wideAction={canManage}
            action={
              <span className="flex items-center">
                {/* Ficha del cliente: dominios oficiales y dominios parecidos. */}
                <Button
                  asChild
                  variant="ghost"
                  size="icon"
                  className="size-7 opacity-0 group-hover:opacity-100 focus-visible:opacity-100"
                >
                  <Link
                    to={`/clients/${client.id}`}
                    aria-label={`Ficha de ${client.name}`}
                    title="Ficha del cliente: dominios oficiales y dominios parecidos"
                  >
                    <IdCard />
                  </Link>
                </Button>
                {canManage && (
                  <Button
                    variant="ghost"
                    size="icon"
                    className="size-7 opacity-0 group-hover:opacity-100 focus-visible:opacity-100"
                    onClick={() => void onDelete(client)}
                    aria-label={`Eliminar ${client.name}`}
                  >
                    <Trash2 />
                  </Button>
                )}
              </span>
            }
          >
            {client.name}
          </FilterItem>
        ))}
      </ul>
    </section>
  );
}

interface FilterItemProps {
  active: boolean;
  onClick: () => void;
  icon: ReactNode;
  count?: number;
  /** Línea debajo del nombre (créditos del cliente). */
  detail?: ReactNode;
  action?: ReactNode;
  /** La acción ocupa dos botones (más hueco a la derecha del nombre). */
  wideAction?: boolean;
  children: ReactNode;
}

function FilterItem({
  active,
  onClick,
  icon,
  count,
  detail,
  action,
  wideAction,
  children,
}: FilterItemProps) {
  return (
    <li className="group relative px-1.5">
      <button
        type="button"
        onClick={onClick}
        aria-current={active || undefined}
        className={cn(
          "flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-sm hover:bg-accent/60 [&>svg]:size-4 [&>svg]:shrink-0 [&>svg]:text-muted-foreground",
          active && "bg-accent font-medium",
          action && (wideAction ? "pr-16" : "pr-9"),
        )}
      >
        {icon}
        {detail ? (
          <span className="grid min-w-0 gap-0.5">
            <span className="truncate">{children}</span>
            <span className="font-normal">{detail}</span>
          </span>
        ) : (
          <span className="truncate">{children}</span>
        )}
        {count !== undefined && (
          <span className="ml-auto font-mono text-xs text-muted-foreground group-hover:invisible">
            {count.toLocaleString("es-ES")}
          </span>
        )}
      </button>
      {action && <span className="absolute top-1/2 right-2.5 -translate-y-1/2">{action}</span>}
    </li>
  );
}
