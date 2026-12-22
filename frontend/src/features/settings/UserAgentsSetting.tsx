import { useId, useState } from "react";
import { Plus, Smartphone, Trash2 } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { UserAgentEntry } from "@/types/settings";

/** Límites: los mismos que backend/app/tools/user_agents.py. */
const MAX_EXTRA = 10;
const LABEL_MAX = 60;
const UA_MIN = 10;
const UA_MAX = 512;
// El user agent va en una cabecera HTTP: solo ASCII imprimible. La etiqueta, sin controles.
const UA_RE = /^[\x20-\x7e]+$/;
// oxlint-disable-next-line no-control-regex -- rechaza precisamente los caracteres de control.
const LABEL_RE = /^[^\x00-\x1f\x7f]+$/;

interface UserAgentsSettingProps {
  /** Los de por defecto (no se editan); el primero es el principal. */
  defaults: UserAgentEntry[];
  /** Los añadidos. */
  value: UserAgentEntry[];
  onChange: (value: UserAgentEntry[]) => void;
}

/**
 * User agents con los que «Webs y capturas» visita cada web: los de por defecto, que no se
 * pueden quitar, y los añadidos, con alta (etiqueta, user agent y si es un móvil) y baja.
 */
export function UserAgentsSetting({ defaults, value, onChange }: UserAgentsSettingProps) {
  const labelId = useId();
  const uaId = useId();
  const [label, setLabel] = useState("");
  const [ua, setUa] = useState("");
  const [mobile, setMobile] = useState(false);
  const [touched, setTouched] = useState(false);

  const all = [...defaults, ...value];
  const trimmedLabel = label.trim();
  const trimmedUa = ua.trim();
  const error = (() => {
    if (!trimmedLabel || trimmedLabel.length > LABEL_MAX || !LABEL_RE.test(trimmedLabel)) {
      return `La etiqueta es obligatoria (hasta ${LABEL_MAX} caracteres, en una línea).`;
    }
    if (trimmedUa.length < UA_MIN || trimmedUa.length > UA_MAX) {
      return `El user agent debe tener entre ${UA_MIN} y ${UA_MAX} caracteres.`;
    }
    if (!UA_RE.test(trimmedUa)) {
      return "El user agent solo admite caracteres ASCII imprimibles (sin tildes ni saltos de línea).";
    }
    if (all.some((e) => e.label.toLowerCase() === trimmedLabel.toLowerCase())) {
      return "Ya hay un user agent con esa etiqueta.";
    }
    if (all.some((e) => e.user_agent === trimmedUa)) return "Ese user agent ya está en la lista.";
    return null;
  })();
  const full = value.length >= MAX_EXTRA;

  function add() {
    setTouched(true);
    if (error || full) return;
    onChange([...value, { label: trimmedLabel, user_agent: trimmedUa, mobile }]);
    setLabel("");
    setUa("");
    setMobile(false);
    setTouched(false);
  }

  return (
    <div className="grid gap-3">
      <ul className="divide-y rounded-md border">
        {all.map((entry, i) => {
          const isDefault = i < defaults.length;
          return (
            <li key={entry.label} className="flex items-start gap-3 px-3 py-2 text-sm">
              <div className="grid min-w-0 flex-1 gap-0.5">
                <span className="flex flex-wrap items-center gap-2">
                  <span className="font-medium">{entry.label}</span>
                  {entry.mobile && (
                    <span className="inline-flex items-center gap-1 text-xs text-muted-foreground">
                      <Smartphone className="size-3.5" /> Móvil
                    </span>
                  )}
                  {i === 0 && (
                    <Badge variant="outline" className="border-transparent bg-primary/10 text-primary">
                      Principal
                    </Badge>
                  )}
                  {isDefault && (
                    <Badge variant="outline" className="text-muted-foreground">
                      Por defecto
                    </Badge>
                  )}
                </span>
                <span
                  className="truncate font-mono text-xs text-muted-foreground"
                  title={entry.user_agent}
                >
                  {entry.user_agent}
                </span>
              </div>
              {!isDefault && (
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  className="size-7 shrink-0"
                  onClick={() => onChange(value.filter((e) => e.label !== entry.label))}
                  aria-label={`Quitar ${entry.label}`}
                  title="Quitar"
                >
                  <Trash2 />
                </Button>
              )}
            </li>
          );
        })}
      </ul>

      {full ? (
        <p className="text-xs text-muted-foreground">
          Máximo de {MAX_EXTRA} user agents añadidos: quita alguno para añadir otro.
        </p>
      ) : (
        <div className="grid gap-2 rounded-md border border-dashed p-3">
          <div className="grid gap-2 sm:grid-cols-[minmax(0,14rem)_minmax(0,1fr)]">
            <div className="grid gap-1">
              <Label htmlFor={labelId} className="text-xs">
                Etiqueta
              </Label>
              <Input
                id={labelId}
                value={label}
                maxLength={LABEL_MAX}
                placeholder="Edge · Windows"
                onChange={(e) => setLabel(e.target.value)}
              />
            </div>
            <div className="grid gap-1">
              <Label htmlFor={uaId} className="text-xs">
                User agent
              </Label>
              <Input
                id={uaId}
                value={ua}
                maxLength={UA_MAX}
                placeholder="Mozilla/5.0 (…)"
                className="font-mono text-xs"
                onChange={(e) => setUa(e.target.value)}
              />
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <label className="flex items-center gap-2 text-sm">
              <Checkbox checked={mobile} onCheckedChange={(v) => setMobile(v === true)} />
              Visitar como un móvil
              <span className="text-xs text-muted-foreground">(pantalla estrecha y táctil)</span>
            </label>
            <Button type="button" size="sm" variant="outline" className="ml-auto" onClick={add}>
              <Plus /> Añadir
            </Button>
          </div>
          {touched && error && <p className="text-xs text-destructive">{error}</p>}
        </div>
      )}
    </div>
  );
}
