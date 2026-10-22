// Punto de entrada de la UI: alta rápida de activos y clientes a la izquierda; a la derecha, la
// lista de activos (/), el detalle de uno (/assets/:assetId), el catálogo de proveedores
// (/providers), los IOCs (/iocs), la configuración (/settings: general, herramientas, VPS de
// salida y dominios legítimos) o, para admins, los usuarios y la
// auditoría (/users).
import type { ReactNode } from "react";
import { BookUser, Crosshair, Layers, Settings, Users } from "lucide-react";
import {
  Link,
  Navigate,
  NavLink,
  Route,
  Routes,
  useLocation,
  useNavigate,
  useSearchParams,
} from "react-router";

import { ThemeToggle } from "@/components/common/ThemeToggle";
import { AssetDetailPage } from "@/features/assets/AssetDetailPage";
import { useAuth } from "@/features/auth/authContext";
import { UserMenu } from "@/features/auth/UserMenu";
import { UsersPage } from "@/features/auth/UsersPage";
import { AssetsPanel } from "@/features/assets/AssetsPanel";
import { QuickAssetForm } from "@/features/assets/QuickAssetForm";
import { ClientsSidebar, type ClientFilter } from "@/features/clients/ClientsSidebar";
import { useClients } from "@/features/clients/useClients";
import { IocsPage } from "@/features/iocs/IocsPage";
import { ProvidersPage } from "@/features/providers/ProvidersPage";
import { SettingsPage } from "@/features/settings/SettingsPage";
import { settingsPath } from "@/features/settings/settingsLinks";
import { DirectEgressProvider } from "@/features/tools/DirectEgressProvider";
import { VpsDownBanner } from "@/features/tools/VpsDownBanner";
import { cn } from "@/lib/utils";

export default function App() {
  const { clients, refresh } = useClients();
  const { pathname, search } = useLocation();
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const { can } = useAuth();

  const onList = pathname === "/";
  const showClients = pathname === "/" || pathname.startsWith("/assets/");
  const clientFilter: ClientFilter | null = onList ? (params.get("client") ?? "all") : null;

  function selectClient(filter: ClientFilter) {
    // En la lista se conservan el resto de filtros; desde otra vista se vuelve a la lista.
    const next = new URLSearchParams(onList ? params : undefined);
    if (filter === "all") next.delete("client");
    else next.set("client", filter);
    const query = next.toString();
    navigate({ pathname: "/", search: query ? `?${query}` : "" }, { replace: onList });
  }

  return (
    // Permiso expreso antes de tocar al objetivo por la IP del servidor (acciones manuales, altas y
    // cambios de estado que lanzan herramientas solas).
    <DirectEgressProvider>
    <div className="flex h-dvh flex-col">
      <header className="flex h-32 shrink-0 items-center gap-3 border-b px-4 sm:px-6">
        <Link to="/" className="flex min-w-0 items-center gap-4">
          {/* Logo: frontend/public/logo.png, generado desde docs/LogoTakedownHQ.png (fondo
              transparente, válido en claro y oscuro). */}
          <img src="/logo.png" alt="" className="size-28 shrink-0 object-contain" />
          <div className="min-w-0">
            <h1 className="text-4xl font-bold tracking-tight">TakedownHQ</h1>
            <p className="mt-1 hidden truncate text-lg text-muted-foreground sm:block">
              Plataforma centralizada de gestión de takedowns
            </p>
          </div>
        </Link>
        {/* Menú de secciones centrado en el espacio libre entre el título y los controles de la
            derecha; enmarcado como control segmentado para que se lea como navegación. */}
        <div className="flex min-w-0 flex-1 justify-center px-4">
          <nav
            className="flex items-center gap-1 rounded-xl border bg-muted/40 p-1 shadow-sm"
            aria-label="Secciones"
          >
            <NavItem to="/" icon={<Layers />} active={showClients}>
              Activos
            </NavItem>
            <NavItem to="/providers" icon={<BookUser />} active={pathname === "/providers"}>
              Proveedores
            </NavItem>
            <NavItem to="/iocs" icon={<Crosshair />} active={pathname === "/iocs"}>
              IOCs
            </NavItem>
            <NavItem to="/settings" icon={<Settings />} active={pathname === "/settings"}>
              Configuración
            </NavItem>
            {(can("user.manage") || can("audit.read")) && (
              <NavItem to="/users" icon={<Users />} active={pathname === "/users"}>
                Usuarios
              </NavItem>
            )}
          </nav>
        </div>
        <div className="flex shrink-0 items-center gap-2 sm:gap-3">
          <ThemeToggle />
          <UserMenu />
        </div>
      </header>

      {/* Herramientas que salen por el VPS mientras este no está configurado o disponible. */}
      <VpsDownBanner />

      <div className="flex min-h-0 flex-1 flex-col md:flex-row">
        {showClients && (
          <aside className="flex max-h-[35dvh] shrink-0 flex-col overflow-y-auto border-b md:max-h-none md:w-72 md:overflow-visible md:border-r md:border-b-0">
            {/* Alta rápida: al crear el activo se abre su detalle (y se refrescan los contadores). */}
            {can("asset.write") && (
              <QuickAssetForm
                clients={clients}
                clientId={
                  clientFilter && clientFilter !== "all" && clientFilter !== "unassigned"
                    ? clientFilter
                    : null
                }
                onCreated={(asset) => {
                  void refresh();
                  navigate(`/assets/${asset.id}`, { state: { back: onList ? search : "" } });
                }}
              />
            )}
            <ClientsSidebar
              clients={clients}
              selected={clientFilter}
              onSelect={selectClient}
              onChange={refresh}
            />
          </aside>
        )}
        <Routes>
          <Route
            index
            element={<AssetsPanel clients={clients ?? []} onChange={() => void refresh()} />}
          />
          <Route
            path="assets/:assetId"
            element={<AssetDetailPage clients={clients ?? []} onChange={() => void refresh()} />}
          />
          <Route path="providers" element={<ProvidersPage />} />
          <Route path="iocs" element={<IocsPage clients={clients ?? []} />} />
          <Route path="settings" element={<SettingsPage />} />
          <Route path="users" element={<UsersPage />} />
          {/* Antigua página de herramientas (enlaces guardados): a su subsección. */}
          <Route path="tools" element={<LegacyToolsRedirect />} />
          <Route
            path="*"
            element={
              <section className="flex flex-1 items-center justify-center text-sm text-muted-foreground">
                Página no encontrada.
              </section>
            }
          />
        </Routes>
      </div>
    </div>
    </DirectEgressProvider>
  );
}

/** /tools?seccion=vps|legitimos&q=… → la subsección equivalente de /settings. */
function LegacyToolsRedirect() {
  const [params] = useSearchParams();
  const old = params.get("seccion");
  const section = old === "vps" || old === "legitimos" ? old : "herramientas";
  return <Navigate to={settingsPath(section, params.get("q") ?? undefined)} replace />;
}

interface NavItemProps {
  to: string;
  icon: ReactNode;
  /** Activo calculado fuera: «Activos» también cubre el detalle de un activo. */
  active: boolean;
  children: ReactNode;
}

function NavItem({ to, icon, active, children }: NavItemProps) {
  return (
    <NavLink
      to={to}
      aria-current={active ? "page" : undefined}
      className={cn(
        "flex items-center gap-2 rounded-lg border border-transparent px-3 py-2 text-base text-muted-foreground transition-colors hover:bg-background/60 hover:text-foreground sm:px-4 [&>svg]:size-5",
        active && "border-border bg-background font-medium text-foreground shadow-sm",
      )}
    >
      {icon}
      <span className="hidden sm:inline">{children}</span>
    </NavLink>
  );
}
