// Punto de entrada de la UI: alta rápida de activos y clientes a la izquierda; a la derecha, la
// lista de activos (/), el detalle de uno (/assets/:assetId), los casos de takedown (/cases), el
// catálogo de proveedores
// (/providers), los IOCs (/iocs), la configuración (/settings: general, herramientas, VPS de
// salida y dominios legítimos) o, para admins, los usuarios y la
// auditoría (/users).
import type { ReactNode } from "react";
import {
  BookUser,
  Crosshair,
  FolderOpen,
  Layers,
  ScrollText,
  Settings,
  Users,
} from "lucide-react";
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
import { Button } from "@/components/ui/button";
import { AssetDetailPage } from "@/features/assets/AssetDetailPage";
import { useAuth } from "@/features/auth/authContext";
import { DefaultPasswordWarning } from "@/features/auth/DefaultPasswordWarning";
import { UserMenu } from "@/features/auth/UserMenu";
import { AuditPage } from "@/features/audit/AuditPage";
import { UsersPage } from "@/features/auth/UsersPage";
import { AssetsPanel } from "@/features/assets/AssetsPanel";
import { CasesPage } from "@/features/cases/CasesPage";
import { QuickAssetForm } from "@/features/assets/QuickAssetForm";
import { ClientPage } from "@/features/clients/ClientPage";
import { ClientsSidebar, type ClientFilter } from "@/features/clients/ClientsSidebar";
import { useClients } from "@/features/clients/useClients";
import { IocsPage } from "@/features/iocs/IocsPage";
import { ProvidersPage } from "@/features/providers/ProvidersPage";
import { SettingsPage } from "@/features/settings/SettingsPage";
import { settingsPath } from "@/features/settings/settingsLinks";
import { DirectEgressProvider } from "@/features/tools/DirectEgressProvider";
import { VpsDownBanner } from "@/features/tools/VpsDownBanner";
import { companyLogo } from "@/lib/companyLogo";
import { cn } from "@/lib/utils";

export default function App() {
  const { clients, refresh } = useClients();
  const { pathname, search } = useLocation();
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const { can } = useAuth();

  const onList = pathname === "/";
  const showClients =
    pathname === "/" || pathname.startsWith("/assets/") || pathname.startsWith("/clients/");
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
      {/* Cabecera común a todos los proyectos (como IntelChecker): logo y nombre a dos tonos con
          el lema; a la derecha, Configuración, Usuarios, Auditoría, tema y sesión. Las áreas de trabajo van
          como pestañas debajo. */}
      <header className="flex shrink-0 flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b px-4 py-3 sm:px-6">
        {/* Marca, con el aviso de contraseña por defecto justo debajo del logo */}
        <div className="flex min-w-0 flex-col items-start gap-1.5">
        <div className="flex flex-col items-start gap-x-5 gap-y-2 md:flex-row md:items-center">
        <Link
          to="/"
          aria-label="TakedownHQ: inicio"
          className="flex min-w-0 items-center gap-3 transition-opacity hover:opacity-85"
        >
          {/* Logo: frontend/public/logo.png, generado desde docs/LogoTakedownHQ.png (fondo
              transparente, válido en claro y oscuro). */}
          <img src="/logo.png" alt="" className="h-14 w-auto shrink-0 sm:h-20" />
          <span className="brand-wordmark flex flex-col">
            <span className="text-[2rem] sm:text-[2.75rem]">
              <span className="brand-ink">TAKEDOWN</span>
              <span className="brand-steel">HQ</span>
            </span>
            <span className="brand-tagline mt-1 hidden pl-0.5 text-[0.6rem] font-semibold text-muted-foreground uppercase sm:block">
              Gestión de takedowns
            </span>
          </span>
        </Link>
        {companyLogo && <CompanyLogo logo={companyLogo} />}
        </div>
        <DefaultPasswordWarning />
        </div>
        <div className="flex items-center gap-1">
          <HeaderLink to={settingsPath("general")} icon={<Settings />} label="Configuración" />
          {can("user.manage") && <HeaderLink to="/users" icon={<Users />} label="Usuarios" />}
          {can("audit.read") && (
            <HeaderLink to="/audit" icon={<ScrollText />} label="Auditoría" />
          )}
          <ThemeToggle />
          <div className="ml-2 flex items-center border-l pl-2">
            <UserMenu />
          </div>
        </div>
      </header>

      <nav
        aria-label="Áreas de trabajo"
        className="flex shrink-0 gap-1 overflow-x-auto border-b bg-muted/10 px-2 sm:px-6"
      >
        <WorkspaceTab to="/" icon={<Layers />} active={showClients}>
          Activos
        </WorkspaceTab>
        <WorkspaceTab to="/cases" icon={<FolderOpen />} active={pathname === "/cases"}>
          Casos
        </WorkspaceTab>
        <WorkspaceTab to="/providers" icon={<BookUser />} active={pathname === "/providers"}>
          Proveedores
        </WorkspaceTab>
        <WorkspaceTab to="/iocs" icon={<Crosshair />} active={pathname === "/iocs"}>
          IOCs
        </WorkspaceTab>
      </nav>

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
          <Route
            path="clients/:clientId"
            element={<ClientPage onChange={() => void refresh()} />}
          />
          <Route path="cases" element={<CasesPage clients={clients ?? []} />} />
          <Route path="providers" element={<ProvidersPage />} />
          <Route path="iocs" element={<IocsPage clients={clients ?? []} />} />
          <Route
            path="settings"
            element={<SettingsPage onClientsChange={() => void refresh()} />}
          />
          <Route path="users" element={<UsersPage />} />
          <Route path="audit" element={<AuditPage />} />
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

interface WorkspaceTabProps {
  to: string;
  icon: ReactNode;
  /** Activo calculado fuera: «Activos» también cubre el detalle de un activo. */
  active: boolean;
  children: ReactNode;
}

/** Pestaña de un área de trabajo bajo la cabecera (estilo `.workspace-tab` de globals.css). */
function WorkspaceTab({ to, icon, active, children }: WorkspaceTabProps) {
  return (
    <NavLink
      to={to}
      aria-current={active ? "page" : undefined}
      className={cn(
        "workspace-tab -mb-px inline-flex shrink-0 items-center gap-2 rounded-t-md border-b-[3px] px-3 py-3 text-base whitespace-nowrap transition-colors sm:px-5 [&>svg]:size-5",
        active
          ? "font-semibold text-foreground"
          : "border-transparent font-medium text-muted-foreground hover:border-border hover:bg-muted/40 hover:text-foreground",
      )}
    >
      {icon}
      {children}
    </NavLink>
  );
}

/** Entrada del menú de la cabecera: solo icono hasta `xl` (la etiqueta queda de tooltip). */
/**
 * Logo de la empresa que usa la app (opcional, ver lib/companyLogo.ts): junto a la marca, tras una
 * línea fina y más pequeño; en móvil, debajo. El CSS elige el fichero del tema activo.
 */
function CompanyLogo({ logo }: { logo: NonNullable<typeof companyLogo> }) {
  const size = "h-6 w-auto max-w-48 object-contain object-left md:h-9";
  return (
    <div className="shrink-0 md:border-l md:py-2 md:pl-5">
      <img src={logo.light} alt="Logo de la empresa" className={`${size} dark:hidden`} />
      <img src={logo.dark} alt="Logo de la empresa" className={`${size} hidden dark:block`} />
    </div>
  );
}

function HeaderLink({ to, icon, label }: { to: string; icon: ReactNode; label: string }) {
  return (
    <Button variant="ghost" size="sm" asChild title={label}>
      <Link to={to} aria-label={label}>
        {icon}
        <span className="hidden xl:inline">{label}</span>
      </Link>
    </Button>
  );
}
