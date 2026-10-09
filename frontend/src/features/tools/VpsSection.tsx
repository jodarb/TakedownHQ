import { useId, useState, type FormEvent } from "react";
import { Globe, Loader2, Server, ShieldCheck, Trash2 } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { formatUtc } from "@/lib/utils";
import { vpsApi } from "@/services/vps";
import type { VpsRead, VpsTest } from "@/types/vps";

const CONFIG_PLACEHOLDER = `[Interface]
PrivateKey = <clave privada del cliente>
Address = 10.0.0.2/32

[Peer]
PublicKey = <clave pública del VPS>
Endpoint = 203.0.113.10:51820
AllowedIPs = 0.0.0.0/0`;

/**
 * VPS de salida (WireGuard genérico). Las herramientas con «Salir por el VPS» activado salen por
 * él; si el túnel no está disponible, su ejecución falla (nunca salen por la IP del servidor).
 */
export function VpsSection({
  vps,
  onChange,
}: {
  vps: VpsRead | null;
  onChange: (vps: VpsRead) => void;
}) {
  const [editing, setEditing] = useState(false);
  const [test, setTest] = useState<VpsTest | null>(null);
  const [testing, setTesting] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function runTest() {
    setTesting(true);
    setTest(null);
    try {
      setTest(await vpsApi.test());
    } catch (err) {
      setTest({ ok: false, ip: null, detail: err instanceof Error ? err.message : String(err) });
    } finally {
      setTesting(false);
    }
  }

  async function remove() {
    setDeleting(true);
    setError(null);
    try {
      await vpsApi.remove();
      setTest(null);
      setConfirmDelete(false);
      onChange(await vpsApi.get());
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setDeleting(false);
    }
  }

  return (
    <Card>
      <CardHeader className="flex flex-row items-start gap-3">
        <div className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-primary/15 text-primary">
          <Server className="size-5" />
        </div>
        <div className="grid min-w-0 flex-1 gap-1.5">
          <CardTitle className="flex flex-wrap items-center gap-2">
            VPS de salida
            {vps?.configured ? (
              <Badge className="gap-1 bg-success/15 text-success">
                <ShieldCheck className="size-3.5" /> Configurado
              </Badge>
            ) : (
              <Badge variant="outline" className="text-muted-foreground">
                Sin configurar
              </Badge>
            )}
          </CardTitle>
          <CardDescription>
            Las herramientas que tocan al objetivo (webs, comprobación de vida, descubrimiento de
            rutas) pueden salir por un VPS tuyo con WireGuard, activando «Salir por el VPS» en su
            configuración. Si el túnel no está disponible, la ejecución falla: nunca sale por la IP
            del servidor.
          </CardDescription>
        </div>
      </CardHeader>

      <CardContent className="grid gap-4">
        {vps === null && <Loader2 className="size-5 animate-spin text-muted-foreground" />}

        {vps?.configured && !editing && (
          <>
            <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-sm">
              <dt className="text-muted-foreground">Nombre</dt>
              <dd>{vps.name}</dd>
              <dt className="text-muted-foreground">Endpoint</dt>
              <dd className="font-mono text-xs">{vps.endpoint}</dd>
              <dt className="text-muted-foreground">Direcciones</dt>
              <dd className="font-mono text-xs">{vps.addresses.join(", ")}</dd>
              <dt className="text-muted-foreground">Clave pública</dt>
              <dd className="font-mono text-xs break-all">{vps.public_key}</dd>
              <dt className="text-muted-foreground">Clave precompartida</dt>
              <dd>{vps.preshared_key ? "Sí" : "No"}</dd>
              {vps.updated_at && (
                <>
                  <dt className="text-muted-foreground">Actualizado</dt>
                  <dd className="font-mono text-xs">{formatUtc(vps.updated_at)}</dd>
                </>
              )}
            </dl>
            <div className="flex flex-wrap items-center gap-2">
              <Button
                type="button"
                size="sm"
                variant="outline"
                disabled={testing}
                onClick={() => void runTest()}
              >
                {testing ? <Loader2 className="animate-spin" /> : <Globe />}
                Probar conexión
              </Button>
              <Button type="button" size="sm" variant="outline" onClick={() => setEditing(true)}>
                Reemplazar configuración
              </Button>
              {confirmDelete ? (
                <>
                  <Button
                    type="button"
                    size="sm"
                    variant="destructive"
                    disabled={deleting}
                    onClick={() => void remove()}
                  >
                    {deleting && <Loader2 className="animate-spin" />}
                    Confirmar eliminación
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="ghost"
                    onClick={() => setConfirmDelete(false)}
                  >
                    Cancelar
                  </Button>
                </>
              ) : (
                <Button
                  type="button"
                  size="sm"
                  variant="ghost"
                  className="text-destructive"
                  onClick={() => setConfirmDelete(true)}
                >
                  <Trash2 /> Eliminar
                </Button>
              )}
            </div>
            {testing && (
              <p className="text-xs text-muted-foreground">
                Levantando el túnel si hace falta (puede tardar hasta un minuto)…
              </p>
            )}
            {test && (
              <p className={test.ok ? "text-sm text-success" : "text-sm text-destructive"}>
                {test.ok ? (
                  <>
                    Sale con la IP <span className="font-mono">{test.ip}</span>
                  </>
                ) : (
                  test.detail ?? "No se pudo comprobar la salida"
                )}
              </p>
            )}
            {error && <p className="text-sm text-destructive">{error}</p>}
          </>
        )}

        {vps && (!vps.configured || editing) && (
          <VpsForm
            initialName={vps.name ?? ""}
            onSaved={(saved) => {
              onChange(saved);
              setEditing(false);
              setTest(null);
            }}
            onCancel={vps.configured ? () => setEditing(false) : undefined}
          />
        )}
      </CardContent>
    </Card>
  );
}

/** Alta o reemplazo de la config: el fichero de WireGuard completo (es secreto: no se muestra). */
function VpsForm({
  initialName,
  onSaved,
  onCancel,
}: {
  initialName: string;
  onSaved: (vps: VpsRead) => void;
  onCancel?: () => void;
}) {
  const id = useId();
  const [name, setName] = useState(initialName);
  const [config, setConfig] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      onSaved(await vpsApi.save({ name: name.trim(), config }));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSaving(false);
    }
  }

  return (
    <form onSubmit={onSubmit} className="grid gap-3">
      <div className="grid gap-1.5 sm:max-w-64">
        <Label htmlFor={`${id}-name`}>Nombre</Label>
        <Input
          id={`${id}-name`}
          value={name}
          maxLength={100}
          placeholder="p. ej. VPS Hetzner Ámsterdam"
          onChange={(e) => setName(e.target.value)}
          required
        />
      </div>
      <div className="grid gap-1.5">
        <Label htmlFor={`${id}-config`}>Configuración WireGuard</Label>
        <Textarea
          id={`${id}-config`}
          value={config}
          onChange={(e) => setConfig(e.target.value)}
          placeholder={CONFIG_PLACEHOLDER}
          spellCheck={false}
          autoComplete="off"
          rows={10}
          className="font-mono text-xs"
          required
        />
        <p className="text-xs text-muted-foreground">
          Pega el fichero del cliente (formato wg-quick) tal cual: una sección{" "}
          <code>[Interface]</code> y un <code>[Peer]</code> (el VPS). DNS y AllowedIPs se ignoran:
          todo el tráfico de las herramientas va por el túnel. Se guarda como secreto y no se
          vuelve a mostrar.
        </p>
      </div>
      {error && <p className="text-sm text-destructive">{error}</p>}
      <div className="flex items-center gap-2">
        <Button type="submit" disabled={saving || !name.trim() || !config.trim()}>
          {saving && <Loader2 className="animate-spin" />}
          Guardar
        </Button>
        {onCancel && (
          <Button type="button" variant="ghost" onClick={onCancel}>
            Cancelar
          </Button>
        )}
      </div>
    </form>
  );
}
