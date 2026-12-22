import { useEffect, useState } from "react";
import { Coins, Lock, Server, ShieldCheck, SlidersHorizontal, Workflow, Wrench } from "lucide-react";
import { Navigate, useSearchParams } from "react-router";

import { HealthIndicator } from "@/components/common/HealthIndicator";
import { SectionTab } from "@/components/common/SectionTab";
import { cn } from "@/lib/utils";
import { legitDomainsApi } from "@/services/legitDomains";
import { toolsApi } from "@/services/tools";
import { vpsApi } from "@/services/vps";
import type { ToolRead } from "@/types/tools";
import type { VpsRead } from "@/types/vps";

import { useAuth } from "../auth/authContext";
import { CreditsSection } from "../credits/CreditsSection";
import { LifecycleSection } from "../lifecycle/LifecycleSection";
import { LegitDomainsSection } from "../tools/LegitDomainsSection";
import { ToolsSection } from "../tools/ToolsSection";
import { VpsDocs } from "../tools/VpsDocs";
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
  username: null,
  client_public_key: null,
  client_key_fingerprint: null,
  host_key_fingerprints: [],
  auth: false,
  updated_at: null,
};

/**
 * Configuración de la aplicación, en subsecciones (en la URL: `?seccion=`, ver
 * `settingsLinks.ts`): General (lo que no es de una herramienta concreta), Herramientas (con su
 * buscador, `?q=`), Ciclo de vida (reglas de cambio de estado), VPS de salida, Dominios legítimos
 * (lista común a varias herramientas) y Créditos (clientes con créditos). Sin permiso para cambiar
 * la configuración, todo se ve en solo lectura (el backend lo impide igualmente), salvo Créditos,
 * que ni se muestra (solo admins). `onClientsChange`: los créditos cambiaron (recargar los clientes
 * de la barra lateral). Usuarios y Auditoría tienen su propia página (/users); los antiguos
 * `?seccion=usuarios|auditoria` redirigen a ella.
 */
export function SettingsPage({ onClientsChange }: { onClientsChange?: () => void }) {
  const [params, setParams] = useSearchParams();
  const { can } = useAuth();
  const canManage = can("settings.manage");
  const requested = params.get("seccion") as SettingsSection | null;
  // Créditos solo existe para quien gestiona la configuración (admins y masters).
  const section: SettingsSection =
    requested && SETTINGS_SECTIONS.includes(requested) && (requested !== "creditos" || canManage)
      ? requested
      : "general";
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

  const legacy = params.get("seccion");
  if (legacy === "usuarios") return <Navigate to="/users" replace />;
  if (legacy === "auditoria") return <Navigate to="/audit" replace />;

  const usingVps = tools?.filter((t) => t.supports_vps && t.config.use_vps) ?? [];

  return (
    <section className="relative min-h-0 min-w-0 flex-1 overflow-y-auto">
      <div className="mx-auto grid max-w-4xl gap-4 p-4 sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold tracking-tight">Configuración</h2>
            <p className="text-sm text-muted-foreground">
              Ajustes generales de la aplicación, de cada herramienta, de las reglas del ciclo de
              vida, del VPS de salida y de la lista de dominios legítimos
              {canManage && ", y créditos de los clientes"}.
            </p>
          </div>
          {/* Estado de la API, PostgreSQL y Redis: solo aquí, no en la cabecera de la app. */}
          <HealthIndicator />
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
          className="flex w-fit flex-wrap gap-1 rounded-lg border bg-muted/30 p-1"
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
            active={section === "ciclo"}
            onClick={() => show("ciclo")}
            icon={<Workflow className="size-4" />}
          >
            Ciclo de vida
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
          {canManage && (
            <SectionTab
              active={section === "creditos"}
              onClick={() => show("creditos")}
              icon={<Coins className="size-4" />}
            >
              Créditos
            </SectionTab>
          )}
        </div>

        {section === "creditos" ? (
          <CreditsSection onChange={onClientsChange} />
        ) : section === "general" ? (
          // Un fieldset desactivado desactiva todos los controles que contiene.
          <fieldset disabled={!canManage} className="contents">
            <GeneralSection />
          </fieldset>
        ) : section === "ciclo" ? (
          <LifecycleSection tools={tools} readOnly={!canManage} />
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
            {/* Fuera del fieldset: las pestañas tienen que funcionar también en solo lectura. */}
            <VpsDocs current={vps?.configured ? vps.protocol : null} />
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
