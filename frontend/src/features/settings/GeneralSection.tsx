import { useEffect, useId, useState, type FormEvent, type ReactNode } from "react";
import { Check, Loader2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { formatUtc } from "@/lib/utils";
import { settingsApi } from "@/services/settings";
import type { Tlp } from "@/types/iocs";
import type { AppSettingsRead, AppSettingsUpdate, UserAgentEntry } from "@/types/settings";

import { visibleColumns, type AssetColumnKey } from "../assets/assetColumns";
import { TLP_META, TLPS } from "../iocs/iocMeta";
import { AssetColumnsSetting } from "./AssetColumnsSetting";
import { UserAgentsSetting } from "./UserAgentsSetting";

type NumberField = Exclude<
  keyof AppSettingsUpdate,
  "ioc_default_tlp" | "allow_direct_egress" | "asset_list_columns" | "extra_user_agents"
>;

/** Límites de cada valor: los mismos que backend/app/schemas/app_settings.py. */
const LIMITS: Record<NumberField, [number, number]> = {
  schedule_inactivity_days: [1, 365],
  recent_registration_days: [1, 3650],
  evidence_max_mb: [1, 500],
  access_log_days: [1, 365],
};

/**
 * Configuración general de la aplicación (no de una herramienta concreta): salida por la IP del
 * servidor, medida de seguridad de las periódicas, aviso de registro reciente, tamaño máximo de las evidencias, TLP de los IOCs
 * nuevos, retención del registro de acceso, columnas de la lista de activos y user agents de las
 * capturas. Se guarda todo junto.
 */
export function GeneralSection() {
  const [saved, setSaved] = useState<AppSettingsRead | null>(null);
  const [form, setForm] = useState<
    Record<NumberField, string> & {
      ioc_default_tlp: Tlp;
      allow_direct_egress: boolean;
      asset_list_columns: AssetColumnKey[];
      extra_user_agents: UserAgentEntry[];
    }
  >();
  const [loadError, setLoadError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [justSaved, setJustSaved] = useState(false);

  function load(data: AppSettingsRead) {
    setSaved(data);
    setForm({
      schedule_inactivity_days: String(data.schedule_inactivity_days),
      recent_registration_days: String(data.recent_registration_days),
      evidence_max_mb: String(data.evidence_max_mb),
      access_log_days: String(data.access_log_days),
      ioc_default_tlp: data.ioc_default_tlp,
      allow_direct_egress: data.allow_direct_egress,
      asset_list_columns: visibleColumns(data.asset_list_columns),
      extra_user_agents: data.extra_user_agents,
    });
  }

  useEffect(() => {
    settingsApi
      .get()
      .then(load)
      .catch((err: unknown) => setLoadError(err instanceof Error ? err.message : String(err)));
  }, []);

  if (loadError) return <p className="text-sm text-destructive">{loadError}</p>;
  if (!saved || !form) return <Loader2 className="size-5 animate-spin text-muted-foreground" />;

  const invalid = (Object.keys(LIMITS) as NumberField[]).filter((key) => {
    const n = Number(form[key]);
    const [min, max] = LIMITS[key];
    return form[key].trim() === "" || !Number.isInteger(n) || n < min || n > max;
  });
  const dirty =
    form.ioc_default_tlp !== saved.ioc_default_tlp ||
    form.allow_direct_egress !== saved.allow_direct_egress ||
    form.asset_list_columns.join(",") !== visibleColumns(saved.asset_list_columns).join(",") ||
    JSON.stringify(form.extra_user_agents) !== JSON.stringify(saved.extra_user_agents) ||
    (Object.keys(LIMITS) as NumberField[]).some((key) => Number(form[key]) !== saved[key]);

  function set(key: NumberField, value: string) {
    setForm((f) => f && { ...f, [key]: value });
    setJustSaved(false);
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!form || invalid.length > 0) return;
    setSaving(true);
    setError(null);
    try {
      load(
        await settingsApi.save({
          schedule_inactivity_days: Number(form.schedule_inactivity_days),
          recent_registration_days: Number(form.recent_registration_days),
          evidence_max_mb: Number(form.evidence_max_mb),
          access_log_days: Number(form.access_log_days),
          ioc_default_tlp: form.ioc_default_tlp,
          allow_direct_egress: form.allow_direct_egress,
          asset_list_columns: form.asset_list_columns,
          extra_user_agents: form.extra_user_agents,
        }),
      );
      setJustSaved(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSaving(false);
    }
  }

  return (
    <form onSubmit={(e) => void submit(e)} className="grid gap-4">
      <Card>
        <CardHeader>
          <CardTitle className="text-base">Salida hacia el objetivo</CardTitle>
          <CardDescription>
            Las herramientas que se conectan al objetivo (webs y capturas, comprobación de
            actividad, búsqueda de rutas, descargas) pueden salir por el VPS de salida o por la IP
            del servidor.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <label className="flex items-start gap-3 text-sm">
            <Switch
              checked={form.allow_direct_egress}
              onCheckedChange={(v) => {
                setForm((f) => f && { ...f, allow_direct_egress: v });
                setJustSaved(false);
              }}
              aria-label="Permitir salir por la IP del servidor"
            />
            <span className="grid gap-0.5">
              <span className="font-medium">Permitir salir por la IP del servidor</span>
              <span className="text-xs text-muted-foreground">
                Activado, una herramienta sin «Salir por el VPS» se conecta al objetivo desde la IP
                del servidor tras confirmarlo (o sola, si tiene permiso para ejecuciones
                automáticas). Desactivado, esas herramientas no se ejecutan de ninguna forma, ni a
                mano ni solas, aunque tengan permiso: solo pueden salir por el VPS.
              </span>
              {!form.allow_direct_egress && (
                <span className="text-xs text-warning">
                  Las herramientas que no tengan «Salir por el VPS» quedarán bloqueadas, también
                  las ejecuciones que ya estén en cola.
                </span>
              )}
            </span>
          </label>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Herramientas periódicas</CardTitle>
          <CardDescription>
            Medida de seguridad: una periódica olvidada no debe seguir tocando al objetivo para
            siempre.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <NumberSetting
            field="schedule_inactivity_days"
            label="Apagar las periódicas tras"
            unit="días sin cambio de estado"
            help="Cuenta desde el último cambio de estado del activo o desde que arrancó la periódica, lo más reciente. El siguiente cambio de estado las reanuda."
            value={form.schedule_inactivity_days}
            invalid={invalid.includes("schedule_inactivity_days")}
            onChange={set}
          />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Vías de takedown</CardTitle>
        </CardHeader>
        <CardContent>
          <NumberSetting
            field="recent_registration_days"
            label="Avisar de «registro reciente» hasta"
            unit="días desde el alta del dominio (WHOIS)"
            help="Solo es un aviso: no cambia la naturaleza del activo ni el orden de las vías."
            value={form.recent_registration_days}
            invalid={invalid.includes("recent_registration_days")}
            onChange={set}
          />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Evidencias</CardTitle>
        </CardHeader>
        <CardContent>
          <NumberSetting
            field="evidence_max_mb"
            label="Tamaño máximo por fichero"
            unit="MB"
            help="Vale para la subida en el detalle del activo y para «Adjuntar evidencia» en masa."
            value={form.evidence_max_mb}
            invalid={invalid.includes("evidence_max_mb")}
            onChange={set}
          />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">IOCs</CardTitle>
        </CardHeader>
        <CardContent>
          <Setting
            label="TLP de los IOCs nuevos"
            help="Al marcar un valor como IOC o aceptar las propuestas de las herramientas. No cambia los IOCs que ya existen; cada uno se edita en la página IOCs."
          >
            {(id) => (
              <Select
                value={form.ioc_default_tlp}
                onValueChange={(v) => {
                  setForm((f) => f && { ...f, ioc_default_tlp: v as Tlp });
                  setJustSaved(false);
                }}
              >
                <SelectTrigger id={id} className="w-56">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {TLPS.map((tlp) => (
                    <SelectItem key={tlp} value={tlp}>
                      {TLP_META[tlp].label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            )}
          </Setting>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Auditoría</CardTitle>
        </CardHeader>
        <CardContent>
          <NumberSetting
            field="access_log_days"
            label="Guardar el registro de acceso"
            unit="días"
            help="Cada petición a la API queda en Auditoría → Acceso. Lo más antiguo se borra una vez al día. Los registros de actividad, administración y usuarios se guardan siempre."
            value={form.access_log_days}
            invalid={invalid.includes("access_log_days")}
            onChange={set}
          />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Lista de activos</CardTitle>
          <CardDescription>
            Columnas que se ven en la lista de activos y su orden, para todos los usuarios. La
            casilla de selección va siempre la primera.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <AssetColumnsSetting
            value={form.asset_list_columns}
            onChange={(asset_list_columns) => {
              setForm((f) => f && { ...f, asset_list_columns });
              setJustSaved(false);
            }}
          />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">User agents de las capturas</CardTitle>
          <CardDescription>
            «Webs y capturas» y «Capturar» en las rutas descubiertas visitan cada web con todos
            estos user agents. La captura de la web es la del principal; si otro ve un contenido
            distinto (otra URL final, otro código, otro texto, formularios que piden otros datos…),
            se guarda aparte con su captura. Así se ven los kits que solo se enseñan a móviles o se
            esconden a los buscadores. Cada user agent más alarga la visita de cada web.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <UserAgentsSetting
            defaults={saved.default_user_agents}
            value={form.extra_user_agents}
            onChange={(extra_user_agents) => {
              setForm((f) => f && { ...f, extra_user_agents });
              setJustSaved(false);
            }}
          />
        </CardContent>
      </Card>

      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" disabled={!dirty || invalid.length > 0 || saving}>
          {saving && <Loader2 className="animate-spin" />}
          Guardar
        </Button>
        {justSaved && !dirty && (
          <span className="flex items-center gap-1 text-sm text-success">
            <Check className="size-4" /> Guardado
          </span>
        )}
        {saved.updated_at && (
          <span className="text-xs text-muted-foreground">
            Última modificación: {formatUtc(saved.updated_at)}
          </span>
        )}
        {error && <p className="w-full text-sm text-destructive">{error}</p>}
      </div>
    </form>
  );
}

function Setting({
  label,
  help,
  children,
}: {
  label: string;
  help: string;
  children: (id: string) => ReactNode;
}) {
  const id = useId();
  return (
    <div className="grid gap-1.5">
      <Label htmlFor={id}>{label}</Label>
      {children(id)}
      <p className="text-xs text-muted-foreground">{help}</p>
    </div>
  );
}

function NumberSetting({
  field,
  label,
  unit,
  help,
  value,
  invalid,
  onChange,
}: {
  field: NumberField;
  label: string;
  unit: string;
  help: string;
  value: string;
  invalid: boolean;
  onChange: (field: NumberField, value: string) => void;
}) {
  const [min, max] = LIMITS[field];
  return (
    <Setting label={label} help={help}>
      {(id) => (
        <>
          <div className="flex items-center gap-2">
            <Input
              id={id}
              type="number"
              inputMode="numeric"
              min={min}
              max={max}
              step={1}
              value={value}
              onChange={(e) => onChange(field, e.target.value)}
              aria-invalid={invalid}
              className="w-28 font-mono"
            />
            <span className="text-sm text-muted-foreground">{unit}</span>
          </div>
          {invalid && (
            <p className="text-xs text-destructive">
              Un número entero entre {min} y {max}.
            </p>
          )}
        </>
      )}
    </Setting>
  );
}
