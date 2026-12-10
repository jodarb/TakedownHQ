import { useEffect, useState } from "react";
import { Loader2, Search } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useDebouncedValue } from "@/hooks/useDebouncedValue";
import { cn, formatUtc } from "@/lib/utils";
import { auditApi, usersApi, type AuditFilters } from "@/services/auth";
import type { AuditEvent, UserRead } from "@/types/auth";

const PAGE = 200;
const ALL = "all";

/** Etiqueta de cada acción (nombre del endpoint en el backend); las que no estén, tal cual. */
const ACTION_LABELS: Record<string, string> = {
  login: "Inicio de sesión",
  logout: "Cierre de sesión",
  change_password: "Cambio de su contraseña",
  create_user: "Alta de usuario",
  update_user: "Edición de usuario",
  reset_user_password: "Contraseña temporal de usuario",
  create_asset: "Alta de activo",
  patch_asset: "Edición de activo",
  change_asset_status: "Cambio de estado",
  run_asset_tool: "Ejecución de herramienta",
  set_asset_schedule: "Periodicidad en un activo",
  stop_asset_schedules: "Apagar periódicas",
  resume_asset_schedules: "Reanudar periódicas",
  upload_asset_evidence: "Subida de evidencia",
  open_asset_case: "Apertura de caso",
  update_asset_case: "Edición de caso",
  create_case_request: "Alta de solicitud de takedown",
  parse_case_email: "Lectura de correo enviado",
  update_case_request: "Edición de solicitud de takedown",
  add_case_request_event: "Respuesta o nota en una solicitud",
  delete_case_request: "Borrado de solicitud (borrador)",
  download_evidence: "Descarga de evidencia",
  accept_ioc_suggestions: "Aceptar IOCs propuestos",
  bulk_status: "Cambio de estado en masa",
  bulk_patch: "Edición en masa",
  bulk_periodic: "Periódicas en masa",
  bulk_evidence: "Evidencia en masa",
  bulk_delete: "Eliminación de activos",
  create_client: "Alta de cliente",
  update_client: "Edición de cliente",
  delete_client: "Eliminación de cliente",
  mark_ioc: "Marcar IOC",
  update_ioc: "Edición de IOC",
  delete_ioc: "Eliminación de IOC",
  unmark_ioc: "Desmarcar IOC",
  export_iocs: "Exportación de IOCs",
  create_provider: "Alta de proveedor",
  update_provider: "Edición de proveedor",
  delete_provider: "Eliminación de proveedor",
  put_settings: "Configuración general",
  update_tool_config: "Configuración de herramienta",
  put_tool_wordlist: "Diccionario de herramienta",
  put_vps: "Configuración del VPS",
  delete_vps: "Borrado del VPS",
  test_vps: "Prueba del VPS",
  add_legit_domain: "Alta de dominio legítimo",
  remove_legit_domain: "Baja de dominio legítimo",
};

/**
 * Configuración → Auditoría (admins y masters): quién hizo qué y cuándo, con el resultado. Se
 * anotan las acciones que cambian algo, los inicios de sesión (también los fallidos), las
 * exportaciones de IOCs y las descargas de evidencias (backend/app/core/audit.py).
 */
export function AuditSection() {
  const [users, setUsers] = useState<UserRead[]>([]);
  const [userId, setUserId] = useState(ALL);
  const [result, setResult] = useState<"all" | "true" | "false">("all");
  const [query, setQuery] = useState("");
  const q = useDebouncedValue(query, 300);
  const [items, setItems] = useState<AuditEvent[] | null>(null);
  const [total, setTotal] = useState(0);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const filters: AuditFilters = {
    user_id: userId === ALL ? undefined : userId,
    q: q.trim() || undefined,
    failed: result === "all" ? undefined : result,
  };

  useEffect(() => {
    usersApi.list().then(setUsers).catch(() => setUsers([]));
  }, []);

  useEffect(() => {
    let cancelled = false;
    setItems(null);
    setError(null);
    auditApi
      .list({ ...filters, limit: PAGE })
      .then((page) => {
        if (cancelled) return;
        setItems(page.items);
        setTotal(page.total);
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(err instanceof Error ? err.message : String(err));
      });
    return () => {
      cancelled = true;
    };
    // oxlint-disable-next-line react/exhaustive-deps -- `filters` se deriva de estos tres valores
  }, [userId, result, q]);

  async function loadMore() {
    if (!items) return;
    setLoadingMore(true);
    try {
      const page = await auditApi.list({ ...filters, limit: PAGE, offset: items.length });
      setItems([...items, ...page.items]);
      setTotal(page.total);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoadingMore(false);
    }
  }

  return (
    <div className="grid gap-4">
      <p className="text-sm text-muted-foreground">
        Quién hizo qué y cuándo: acciones que cambian algo (también las rechazadas), inicios de
        sesión, exportaciones de IOCs y descargas de evidencias. Las horas, en UTC.
      </p>
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative w-full sm:w-64">
          <Search className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Usuario o ruta…"
            aria-label="Buscar por usuario o ruta"
            className="pl-8"
          />
        </div>
        <Select value={userId} onValueChange={setUserId}>
          <SelectTrigger className="w-48" aria-label="Usuario">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={ALL}>Todos los usuarios</SelectItem>
            {users.map((u) => (
              <SelectItem key={u.id} value={u.id}>
                {u.name}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Select value={result} onValueChange={(v) => setResult(v as typeof result)}>
          <SelectTrigger className="w-44" aria-label="Resultado">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">Cualquier resultado</SelectItem>
            <SelectItem value="false">Correctas</SelectItem>
            <SelectItem value="true">Con error o rechazadas</SelectItem>
          </SelectContent>
        </Select>
        {items && (
          <span className="font-mono text-xs text-muted-foreground">
            {total.toLocaleString("es-ES")} {total === 1 ? "entrada" : "entradas"}
          </span>
        )}
      </div>

      {error && <p className="text-sm text-destructive">{error}</p>}
      {!items && !error && <Loader2 className="size-5 animate-spin text-muted-foreground" />}
      {items?.length === 0 && (
        <p className="text-sm text-muted-foreground">No hay entradas con estos filtros.</p>
      )}
      {items && items.length > 0 && (
        <Card className="py-0">
          <CardContent className="p-0">
            <ul className="divide-y">
              {items.map((e) => (
                <AuditRow key={e.id} event={e} />
              ))}
            </ul>
          </CardContent>
        </Card>
      )}
      {items && items.length < total && (
        <Button
          variant="outline"
          className="w-fit"
          onClick={() => void loadMore()}
          disabled={loadingMore}
        >
          {loadingMore && <Loader2 className="animate-spin" />}
          Cargar más
        </Button>
      )}
    </div>
  );
}

function AuditRow({ event }: { event: AuditEvent }) {
  const failed = event.status_code >= 400;
  const detail = event.detail ? JSON.stringify(event.detail) : null;
  return (
    <li className="grid gap-0.5 px-4 py-2 text-sm">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-0.5">
        <span className="font-mono text-xs text-muted-foreground">{formatUtc(event.at)}</span>
        <span className="font-medium">{event.username ?? "—"}</span>
        <span>{ACTION_LABELS[event.action] ?? event.action}</span>
        <span
          className={cn(
            "rounded px-1.5 font-mono text-xs",
            failed ? "bg-destructive/15 text-destructive" : "bg-success/15 text-success",
          )}
          title={failed ? "Rechazada o con error" : "Correcta"}
        >
          {event.status_code}
        </span>
        {event.ip && <span className="font-mono text-xs text-muted-foreground">{event.ip}</span>}
      </div>
      <span className="truncate font-mono text-xs text-muted-foreground" title={detail ?? undefined}>
        {event.method} {event.path}
        {detail && ` · ${detail}`}
      </span>
    </li>
  );
}
