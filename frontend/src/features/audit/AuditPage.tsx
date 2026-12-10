import { useEffect, useState, type ReactNode } from "react";
import {
  Download,
  FileText,
  Globe,
  Loader2,
  RefreshCw,
  Search,
  Settings,
  Users,
} from "lucide-react";
import { Navigate, useSearchParams } from "react-router";

import { SectionTab } from "@/components/common/SectionTab";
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
import { cn, formatBytes, formatUtc } from "@/lib/utils";
import { auditApi, usersApi, type AccessFilters, type AuditFilters } from "@/services/auth";
import type { AccessLogEntry, AuditEvent, UserRead } from "@/types/auth";

import { useAuth } from "../auth/authContext";
import { DownloadLogsDialog } from "./DownloadLogsDialog";
import {
  actionLabel,
  AUDIT_TABS,
  DEFAULT_RANGE,
  HTTP_METHODS,
  rangeBounds,
  STATUS_FILTERS,
  TAB_CATEGORY,
  TAB_META,
  TIME_RANGES,
  type AuditTab,
  type TimeRange,
} from "./auditMeta";

const PAGE = 200;
const ALL = "all";
const ANONYMOUS = "anonymous";

const TAB_ICONS: Record<AuditTab, ReactNode> = {
  actividad: <FileText className="size-4" />,
  admin: <Settings className="size-4" />,
  usuarios: <Users className="size-4" />,
  acceso: <Globe className="size-4" />,
};

// Filtros propios de cada pestaña: se quitan de la URL al cambiar de pestaña.
const TAB_PARAMS = ["accion", "resultado", "metodo", "estado"];

/**
 * Auditoría (/audit, `audit.read`: admins y masters). Cuatro registros en pestañas
 * (`?registro=`): actividad, administración y usuarios (backend/app/core/audit.py) y acceso, una
 * línea por petición a la API como el access.log de Apache. Todos se filtran por tiempo, usuario,
 * IP y texto, más los filtros propios de cada uno; los filtros van en la URL. Horas en UTC.
 */
export function AuditPage() {
  const { can } = useAuth();
  const [params, setParams] = useSearchParams();
  const [users, setUsers] = useState<UserRead[]>([]);
  const [downloading, setDownloading] = useState(false);

  useEffect(() => {
    usersApi.list().then(setUsers).catch(() => setUsers([]));
  }, []);

  if (!can("audit.read")) return <Navigate to="/" replace />;

  const requested = params.get("registro") as AuditTab | null;
  const tab: AuditTab = requested && AUDIT_TABS.includes(requested) ? requested : "actividad";

  function setParam(key: string, value: string | null) {
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        if (value) next.set(key, value);
        else next.delete(key);
        return next;
      },
      { replace: true },
    );
  }

  function showTab(next: AuditTab) {
    setParams(
      (prev) => {
        const p = new URLSearchParams(prev);
        for (const key of TAB_PARAMS) p.delete(key);
        if (next === "actividad") p.delete("registro");
        else p.set("registro", next);
        return p;
      },
      { replace: true },
    );
  }

  return (
    <section className="relative min-h-0 min-w-0 flex-1 overflow-y-auto">
      <div className="mx-auto grid max-w-6xl gap-4 p-4 sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold tracking-tight">Auditoría</h2>
            <p className="text-sm text-muted-foreground">
              Quién hizo qué, cuándo y desde dónde. Las horas, en UTC.
            </p>
          </div>
          <Button type="button" variant="outline" onClick={() => setDownloading(true)}>
            <Download />
            Descargar registros
          </Button>
        </div>
        <DownloadLogsDialog open={downloading} onOpenChange={setDownloading} tab={tab} />

        <div
          role="tablist"
          aria-label="Registros"
          className="flex w-fit flex-wrap gap-1 rounded-lg border bg-muted/30 p-1"
        >
          {AUDIT_TABS.map((t) => (
            <SectionTab key={t} active={tab === t} onClick={() => showTab(t)} icon={TAB_ICONS[t]}>
              {TAB_META[t].label}
            </SectionTab>
          ))}
        </div>
        <p className="text-sm text-muted-foreground">{TAB_META[tab].description}</p>

        {tab === "acceso" ? (
          <AccessLogView key="acceso" params={params} setParam={setParam} users={users} />
        ) : (
          <AuditLogView key={tab} tab={tab} params={params} setParam={setParam} users={users} />
        )}
      </div>
    </section>
  );
}

interface ViewProps {
  params: URLSearchParams;
  setParam: (key: string, value: string | null) => void;
  users: UserRead[];
}

/** Filtros comunes: rango de tiempo, usuario, IP y texto. */
function useCommonFilters(params: URLSearchParams) {
  const range = (params.get("rango") as TimeRange | null) ?? DEFAULT_RANGE;
  return {
    range: TIME_RANGES.some((r) => r.value === range) ? range : DEFAULT_RANGE,
    from: params.get("desde") ?? "",
    to: params.get("hasta") ?? "",
    user: params.get("usuario") ?? ALL,
    ip: params.get("ip") ?? "",
    q: params.get("q") ?? "",
  };
}

function AuditLogView({ tab, params, setParam, users }: ViewProps & { tab: AuditTab }) {
  const category = TAB_CATEGORY[tab as keyof typeof TAB_CATEGORY];
  const common = useCommonFilters(params);
  const action = params.get("accion") ?? ALL;
  const result = params.get("resultado") ?? ALL;
  const [actions, setActions] = useState<string[]>([]);
  const [refresh, setRefresh] = useState(0);
  const page = usePagedLog(
    (offset) => {
      const filters: AuditFilters = {
        category,
        ...rangeBounds(common.range, common.from, common.to),
        user_id: common.user === ALL ? undefined : common.user,
        ip: common.ip || undefined,
        q: common.q || undefined,
        action: action === ALL ? undefined : action,
        failed: result === ALL ? undefined : (result as "true" | "false"),
        limit: PAGE,
        offset,
      };
      return auditApi.list(filters);
    },
    JSON.stringify([category, common, action, result, refresh]),
  );

  useEffect(() => {
    auditApi
      .actions(category)
      .then(setActions)
      .catch(() => setActions([]));
  }, [category]);

  return (
    <div className="grid gap-3">
      <FilterBar
        common={common}
        setParam={setParam}
        users={users}
        allowAnonymous={false}
        searchPlaceholder="Usuario o ruta…"
        onRefresh={() => setRefresh((n) => n + 1)}
      >
        <Select value={action} onValueChange={(v) => setParam("accion", v === ALL ? null : v)}>
          <SelectTrigger className="w-56" aria-label="Acción">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={ALL}>Todas las acciones</SelectItem>
            {actions.map((a) => (
              <SelectItem key={a} value={a}>
                {actionLabel(a)}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Select value={result} onValueChange={(v) => setParam("resultado", v === ALL ? null : v)}>
          <SelectTrigger className="w-48" aria-label="Resultado">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={ALL}>Cualquier resultado</SelectItem>
            <SelectItem value="false">Correctas</SelectItem>
            <SelectItem value="true">Con error o rechazadas</SelectItem>
          </SelectContent>
        </Select>
      </FilterBar>

      <LogResults page={page}>
        {(items: AuditEvent[]) => (
          <ul className="divide-y">
            {items.map((e) => (
              <AuditRow key={e.id} event={e} />
            ))}
          </ul>
        )}
      </LogResults>
    </div>
  );
}

function AccessLogView({ params, setParam, users }: ViewProps) {
  const common = useCommonFilters(params);
  const method = params.get("metodo") ?? ALL;
  const status = params.get("estado") ?? ALL;
  const [raw, setRaw] = useState(false);
  const [refresh, setRefresh] = useState(0);

  const filters: AccessFilters = {
    user_id: common.user === ALL || common.user === ANONYMOUS ? undefined : common.user,
    anonymous: common.user === ANONYMOUS ? "true" : undefined,
    ip: common.ip || undefined,
    q: common.q || undefined,
    method: method === ALL ? undefined : method,
    status: status === ALL ? undefined : status,
  };
  const page = usePagedLog(
    (offset) =>
      auditApi.access({
        ...filters,
        ...rangeBounds(common.range, common.from, common.to),
        limit: PAGE,
        offset,
      }),
    JSON.stringify([common, method, status, refresh]),
  );

  function exportLog() {
    // El rango relativo se calcula ahora, igual que al pedir la lista.
    const url = auditApi.accessExportUrl({
      ...filters,
      ...rangeBounds(common.range, common.from, common.to),
    });
    window.location.assign(url);
  }

  return (
    <div className="grid gap-3">
      <FilterBar
        common={common}
        setParam={setParam}
        users={users}
        allowAnonymous
        searchPlaceholder="Ruta o user-agent…"
        onRefresh={() => setRefresh((n) => n + 1)}
      >
        <Select value={method} onValueChange={(v) => setParam("metodo", v === ALL ? null : v)}>
          <SelectTrigger className="w-40" aria-label="Método">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={ALL}>Todos los métodos</SelectItem>
            {HTTP_METHODS.map((m) => (
              <SelectItem key={m} value={m}>
                {m}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Select value={status} onValueChange={(v) => setParam("estado", v === ALL ? null : v)}>
          <SelectTrigger className="w-40" aria-label="Código de respuesta">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={ALL}>Cualquier código</SelectItem>
            {STATUS_FILTERS.map((s) => (
              <SelectItem key={s} value={s}>
                {s}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </FilterBar>

      <div className="flex flex-wrap items-center gap-2">
        <Button
          type="button"
          size="sm"
          variant={raw ? "secondary" : "outline"}
          onClick={() => setRaw((v) => !v)}
          aria-pressed={raw}
        >
          <FileText />
          Formato Apache
        </Button>
        <Button type="button" size="sm" variant="outline" onClick={exportLog}>
          <Download />
          Descargar .log
        </Button>
        <span className="text-xs text-muted-foreground">
          La descarga lleva las entradas filtradas (hasta 100.000), en formato combined de Apache con
          la duración en ms al final.
        </span>
      </div>

      <LogResults page={page}>
        {(items: AccessLogEntry[]) =>
          raw ? (
            <pre className="overflow-x-auto p-4 font-mono text-xs leading-relaxed">
              {items.map((e) => (
                <span key={e.id} className={cn("block", statusTone(e.status_code))}>
                  {e.line}
                </span>
              ))}
            </pre>
          ) : (
            <ul className="divide-y">
              {items.map((e) => (
                <AccessRow key={e.id} entry={e} />
              ))}
            </ul>
          )
        }
      </LogResults>
    </div>
  );
}

// --- Piezas comunes ----------------------------------------------------------------------

interface Paged<T> {
  items: T[] | null;
  total: number;
  error: string | null;
  loadingMore: boolean;
  loadMore: () => void;
}

/** Primera página al cambiar `depsKey` (los filtros, serializados) y «Cargar más» después. */
function usePagedLog<T>(
  fetchPage: (offset: number) => Promise<{ total: number; items: T[] }>,
  depsKey: string,
): Paged<T> {
  const [items, setItems] = useState<T[] | null>(null);
  const [total, setTotal] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [loadingMore, setLoadingMore] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setItems(null);
    setError(null);
    fetchPage(0)
      .then((res) => {
        if (cancelled) return;
        setItems(res.items);
        setTotal(res.total);
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(err instanceof Error ? err.message : String(err));
      });
    return () => {
      cancelled = true;
    };
    // oxlint-disable-next-line react/exhaustive-deps -- `fetchPage` se rehace en cada render; mandan los filtros
  }, [depsKey]);

  function loadMore() {
    if (!items) return;
    setLoadingMore(true);
    fetchPage(items.length)
      .then((res) => {
        setItems([...items, ...res.items]);
        setTotal(res.total);
      })
      .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)))
      .finally(() => setLoadingMore(false));
  }

  return { items, total, error, loadingMore, loadMore };
}

function LogResults<T>({
  page,
  children,
}: {
  page: Paged<T>;
  children: (items: T[]) => ReactNode;
}) {
  const { items, total, error, loadingMore, loadMore } = page;
  return (
    <>
      {items && (
        <span className="font-mono text-xs text-muted-foreground">
          {total.toLocaleString("es-ES")} {total === 1 ? "entrada" : "entradas"}
          {items.length < total && ` · ${items.length.toLocaleString("es-ES")} cargadas`}
        </span>
      )}
      {error && <p className="text-sm text-destructive">{error}</p>}
      {!items && !error && <Loader2 className="size-5 animate-spin text-muted-foreground" />}
      {items?.length === 0 && (
        <p className="text-sm text-muted-foreground">No hay entradas con estos filtros.</p>
      )}
      {items && items.length > 0 && (
        <Card className="py-0">
          <CardContent className="p-0">{children(items)}</CardContent>
        </Card>
      )}
      {items && items.length < total && (
        <Button variant="outline" className="w-fit" onClick={loadMore} disabled={loadingMore}>
          {loadingMore && <Loader2 className="animate-spin" />}
          Cargar más
        </Button>
      )}
    </>
  );
}

function FilterBar({
  common,
  setParam,
  users,
  allowAnonymous,
  searchPlaceholder,
  onRefresh,
  children,
}: {
  common: ReturnType<typeof useCommonFilters>;
  setParam: (key: string, value: string | null) => void;
  users: UserRead[];
  allowAnonymous: boolean;
  searchPlaceholder: string;
  onRefresh: () => void;
  children: ReactNode;
}) {
  // Los campos de texto escriben en la URL con un pequeño retardo.
  const [q, setQ] = useState(common.q);
  const [ip, setIp] = useState(common.ip);
  const debouncedQ = useDebouncedValue(q, 300);
  const debouncedIp = useDebouncedValue(ip, 300);
  useEffect(() => {
    if (debouncedQ.trim() !== common.q) setParam("q", debouncedQ.trim() || null);
    // oxlint-disable-next-line react/exhaustive-deps -- solo al cambiar lo escrito
  }, [debouncedQ]);
  useEffect(() => {
    if (debouncedIp.trim() !== common.ip) setParam("ip", debouncedIp.trim() || null);
    // oxlint-disable-next-line react/exhaustive-deps -- solo al cambiar lo escrito
  }, [debouncedIp]);

  return (
    <div className="grid gap-2">
      <div className="flex flex-wrap items-center gap-2">
        <Select
          value={common.range}
          onValueChange={(v) => setParam("rango", v === DEFAULT_RANGE ? null : v)}
        >
          <SelectTrigger className="w-44" aria-label="Periodo">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {TIME_RANGES.map((r) => (
              <SelectItem key={r.value} value={r.value}>
                {r.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        {common.range === "custom" && (
          <>
            <Input
              type="datetime-local"
              value={common.from}
              onChange={(e) => setParam("desde", e.target.value || null)}
              aria-label="Desde (UTC)"
              title="Desde (UTC)"
              className="w-52"
            />
            <span className="text-xs text-muted-foreground">→</span>
            <Input
              type="datetime-local"
              value={common.to}
              onChange={(e) => setParam("hasta", e.target.value || null)}
              aria-label="Hasta (UTC)"
              title="Hasta (UTC)"
              className="w-52"
            />
            <span className="text-xs text-muted-foreground">UTC</span>
          </>
        )}
        <Select
          value={common.user}
          onValueChange={(v) => setParam("usuario", v === ALL ? null : v)}
        >
          <SelectTrigger className="w-48" aria-label="Usuario">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={ALL}>Todos los usuarios</SelectItem>
            {allowAnonymous && <SelectItem value={ANONYMOUS}>Sin sesión</SelectItem>}
            {users.map((u) => (
              <SelectItem key={u.id} value={u.id}>
                {u.name}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Button
          type="button"
          size="icon"
          variant="ghost"
          onClick={onRefresh}
          title="Actualizar"
          aria-label="Actualizar"
        >
          <RefreshCw />
        </Button>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative w-full sm:w-64">
          <Search className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            type="search"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder={searchPlaceholder}
            aria-label="Buscar"
            className="pl-8"
          />
        </div>
        <Input
          value={ip}
          onChange={(e) => setIp(e.target.value)}
          placeholder="IP (o su inicio)"
          aria-label="IP"
          className="w-44 font-mono text-xs"
        />
        {children}
      </div>
    </div>
  );
}

function statusTone(code: number): string {
  if (code >= 500) return "text-destructive";
  if (code >= 400) return "text-warning";
  return "";
}

function StatusBadge({ code }: { code: number }) {
  const failed = code >= 400;
  return (
    <span
      className={cn(
        "rounded px-1.5 font-mono text-xs",
        code >= 500
          ? "bg-destructive/15 text-destructive"
          : failed
            ? "bg-warning/15 text-warning"
            : "bg-success/15 text-success",
      )}
      title={failed ? "Rechazada o con error" : "Correcta"}
    >
      {code}
    </span>
  );
}

function AuditRow({ event }: { event: AuditEvent }) {
  const detail = event.detail ? JSON.stringify(event.detail) : null;
  return (
    <li className="grid gap-0.5 px-4 py-2 text-sm">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-0.5">
        <span className="font-mono text-xs text-muted-foreground">{formatUtc(event.at)}</span>
        <span className="font-medium">{event.username ?? "—"}</span>
        <span>{actionLabel(event.action)}</span>
        <StatusBadge code={event.status_code} />
        {event.ip && <span className="font-mono text-xs text-muted-foreground">{event.ip}</span>}
      </div>
      <span className="truncate font-mono text-xs text-muted-foreground" title={detail ?? undefined}>
        {event.method} {event.path}
        {detail && ` · ${detail}`}
      </span>
    </li>
  );
}

function AccessRow({ entry }: { entry: AccessLogEntry }) {
  return (
    <li className="grid gap-0.5 px-4 py-2 text-sm">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-0.5">
        <span className="font-mono text-xs text-muted-foreground">{formatUtc(entry.at)}</span>
        <span className="font-mono text-xs">{entry.ip ?? "-"}</span>
        <span className={cn("font-medium", !entry.username && "text-muted-foreground")}>
          {entry.username ?? "sin sesión"}
        </span>
        <StatusBadge code={entry.status_code} />
        <span className="font-mono text-xs text-muted-foreground">
          {entry.size !== null ? formatBytes(entry.size) : "-"} · {entry.duration_ms} ms
        </span>
      </div>
      <span className="truncate font-mono text-xs" title={entry.path}>
        <span className="font-semibold">{entry.method}</span> {entry.path}
      </span>
      {entry.user_agent && (
        <span className="truncate text-xs text-muted-foreground" title={entry.user_agent}>
          {entry.user_agent}
        </span>
      )}
    </li>
  );
}
