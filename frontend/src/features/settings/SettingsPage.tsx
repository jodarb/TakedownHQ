import { useEffect, useState, type ReactNode } from "react";
import { History, Lock, Server, ShieldCheck, SlidersHorizontal, Users, Wrench } from "lucide-react";
import { useSearchParams } from "react-router";

import { cn } from "@/lib/utils";
import { legitDomainsApi } from "@/services/legitDomains";
import { toolsApi } from "@/services/tools";
import { vpsApi } from "@/services/vps";
import type { ToolRead } from "@/types/tools";
import type { VpsRead } from "@/types/vps";

import { useAuth } from "../auth/authContext";
import { AuditSection } from "../auth/AuditSection";
import { UsersSection } from "../auth/UsersSection";
import { LegitDomainsSection } from "../tools/LegitDomainsSection";
import { ToolsSection } from "../tools/ToolsSection";
import { VpsSection } from "../tools/VpsSection";
import { GeneralSection } from "./GeneralSection";
import { SETTINGS_SECTIONS, type SettingsSection } from "./settingsLinks";

const NO_VPS: VpsRead = {
  configured: false,
  name: null,
  protocol: null,
  endpoint: null,
  addresses: [],
  public_key: null,
  preshared_key: false,
  updated_at: null,
};

/**
 * Configuración de la aplicación, en subsecciones (en la URL: `?seccion=`, ver
 * `settingsLinks.ts`): General (lo que no es de una herramienta concreta), Herramientas (con su
 * buscador, `?q=`), VPS de salida, Dominios legítimos (lista común a varias herramientas) y, para
 * admins, Usuarios y Auditoría. Sin permiso para cambiar la configuración, todo se ve en solo
 * lectura (el backend lo impide igualmente).
 */
export function SettingsPage() {
  const [params, setParams] = useSearchParams();
  const { can } = useAuth();
  const canManage = can("settings.manage");
  const allowed = SETTINGS_SECTIONS.filter(
    (s) =>
      (s !== "usuarios" || can("user.manage")) && (s !== "auditoria" || can("audit.read")),
  );
  const requested = params.get("seccion") as SettingsSection | null;
  const section: SettingsSection =
    requested && allowed.includes(requested) ? requested : "general";
  const query = params.get("q") ?? "";

  const [tools, setTools] = useState<ToolRead[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [vps, setVps] = useState<VpsRead | null>(null);
  const [legitCount, setLegitCount] = useState<number | null>(null);

  useEffect(() => {
    toolsApi
      .list()
      .then(setTools)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)));
    vpsApi
      .get()
      .then(setVps)
      .catch(() => setVps(NO_VPS));
    legitDomainsApi
      .list()
      .then((list) => setLegitCount(list.length))
      .catch(() => setLegitCount(null));
  }, []);

  function show(next: SettingsSection) {
    // Al cambiar de subsección se quita el buscador de herramientas.
    setParams(next === "general" ? {} : { seccion: next }, { replace: true });
  }

  function setQuery(value: string) {
    const next = new URLSearchParams(params);
    if (value) next.set("q", value);
    else next.delete("q");
    setParams(next, { replace: true });
  }

  const usingVps = tools?.filter((t) => t.supports_vps && t.config.use_vps) ?? [];

  return (
    <section className="relative min-h-0 min-w-0 flex-1 overflow-y-auto">
      <div className="mx-auto grid max-w-4xl gap-4 p-4 sm:p-6">
        <div>
          <h2 className="text-lg font-semibold tracking-tight">Configuración</h2>
          <p className="text-sm text-muted-foreground">
            Ajustes generales de la aplicación, de cada herramienta, del VPS de salida y de la
            lista de dominios legítimos.
          </p>
        </div>

        {!canManage && (
          <p className="flex items-center gap-2 rounded-md border bg-muted/40 px-3 py-2 text-sm text-muted-foreground">
            <Lock className="size-4 shrink-0" />
            Solo lectura: cambiar la configuración requiere el rol admin.
          </p>
        )}

        <div
          role="tablist"
          aria-label="Subsecciones de configuración"
          className="flex w-fit flex-wrap gap-1 rounded-lg bg-muted p-1"
        >
          <SectionTab
            active={section === "general"}
            onClick={() => show("general")}
            icon={<SlidersHorizontal className="size-4" />}
          >
            General
          </SectionTab>
          <SectionTab
            active={section === "herramientas"}
            onClick={() => show("herramientas")}
            icon={<Wrench className="size-4" />}
          >
            Herramientas
            {tools && <span className="text-xs text-muted-foreground">{tools.length}</span>}
          </SectionTab>
          <SectionTab
            active={section === "vps"}
            onClick={() => show("vps")}
            icon={<Server className="size-4" />}
          >
            VPS de salida
            {vps && (
              <span
                className={cn(
                  "size-2 rounded-full",
                  vps.configured ? "bg-success" : "bg-muted-foreground/40",
                )}
                title={vps.configured ? "Configurado" : "Sin configurar"}
              />
            )}
          </SectionTab>
          <SectionTab
            active={section === "legitimos"}
            onClick={() => show("legitimos")}
            icon={<ShieldCheck className="size-4" />}
          >
            Dominios legítimos
            {legitCount !== null && (
              <span className="text-xs text-muted-foreground">{legitCount}</span>
            )}
          </SectionTab>
          {allowed.includes("usuarios") && (
            <SectionTab
              active={section === "usuarios"}
              onClick={() => show("usuarios")}
              icon={<Users className="size-4" />}
            >
              Usuarios
            </SectionTab>
          )}
          {allowed.includes("auditoria") && (
            <SectionTab
              active={section === "auditoria"}
              onClick={() => show("auditoria")}
              icon={<History className="size-4" />}
            >
              Auditoría
            </SectionTab>
          )}
        </div>

        {section === "usuarios" ? (
          <UsersSection />
        ) : section === "auditoria" ? (
          <AuditSection />
        ) : section === "general" ? (
          // Un fieldset desactivado desactiva todos los controles que contiene.
          <fieldset disabled={!canManage} className="contents">
            <GeneralSection />
          </fieldset>
        ) : section === "legitimos" ? (
          <fieldset disabled={!canManage} className="contents">
            <LegitDomainsSection tools={tools} onCountChange={setLegitCount} />
          </fieldset>
        ) : section === "vps" ? (
          <>
            <fieldset disabled={!canManage} className="contents">
              <VpsSection vps={vps} onChange={setVps} />
            </fieldset>
            {tools && (
              <p className="text-sm text-muted-foreground">
                {usingVps.length === 0
                  ? "Ninguna herramienta sale por el VPS. Se activa en la configuración de cada una (subsección Herramientas)."
                  : `${usingVps.length} ${usingVps.length === 1 ? "herramienta sale" : "herramientas salen"} por el VPS: ${usingVps
                      .map((t) => t.name)
                      .join(", ")}.`}
              </p>
            )}
          </>
        ) : (
          <ToolsSection
            tools={tools}
            error={error}
            vps={vps}
            query={query}
            onQuery={setQuery}
            onShowVps={() => show("vps")}
            onShowLegit={() => show("legitimos")}
            onSaved={(updated) =>
              setTools((ts) => ts?.map((t) => (t.key === updated.key ? updated : t)) ?? null)
            }
            readOnly={!canManage}
          />
        )}
      </div>
    </section>
  );
}

function SectionTab({
  active,
  onClick,
  icon,
  children,
}: {
  active: boolean;
  onClick: () => void;
  icon: ReactNode;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      role="tab"
      aria-selected={active}
      onClick={onClick}
      className={cn(
        "flex items-center gap-2 rounded-md px-3 py-1.5 text-sm font-medium transition-colors",
        active
          ? "bg-background text-foreground shadow-sm"
          : "text-muted-foreground hover:text-foreground",
      )}
    >
      {icon}
      {children}
    </button>
  );
}
