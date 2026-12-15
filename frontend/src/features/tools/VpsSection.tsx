import { useId, useState, type FormEvent } from "react";
import { Check, Globe, Loader2, Minus, Server, ShieldCheck, Trash2 } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { cn, formatUtc } from "@/lib/utils";
import { vpsApi } from "@/services/vps";
import type { VpsProtocol, VpsRead, VpsTest, VpsUpdate } from "@/types/vps";

import { CopyButton } from "../assets/CopyButton";
import { VpsDocs } from "./VpsDocs";
import { VPS_METHODS, vpsMethod } from "./vpsMethods";

const CONFIG_PLACEHOLDER = `[Interface]
PrivateKey = <clave privada del cliente>
Address = 10.0.0.2/32

[Peer]
PublicKey = <clave pública del VPS>
Endpoint = 203.0.113.10:51820
AllowedIPs = 0.0.0.0/0`;

const PRIVATE_KEY_PLACEHOLDER = `-----BEGIN OPENSSH PRIVATE KEY-----
…
-----END OPENSSH PRIVATE KEY-----`;

const HOST_KEY_PLACEHOLDER = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAA… root@vps";

/**
 * VPS de salida (WireGuard, SSH o SOCKS5). Las herramientas con «Salir por el VPS» activado salen
 * por él; si la salida no está disponible, su ejecución falla (nunca por la IP del servidor).
 * Explica cada método, con sus pros y contras, para elegirlo.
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
            rutas, descargas) pueden salir por un VPS tuyo o por un proxy, activando «Salir por el
            VPS» en su configuración. Así el operador del sitio no ve la IP de este servidor. Si la
            salida no está disponible, la ejecución falla: nunca sale por la IP del servidor.
          </CardDescription>
        </div>
      </CardHeader>

      <CardContent className="grid gap-4">
        {vps === null && <Loader2 className="size-5 animate-spin text-muted-foreground" />}

        {vps?.configured && !editing && (
          <>
            <VpsSummary vps={vps} />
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
                Levantando la salida si hace falta (puede tardar hasta un minuto)…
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
            <details className="rounded-md border px-3 py-2 text-sm">
              <summary className="cursor-pointer font-medium select-none">
                Métodos de salida: cuál elegir
              </summary>
              <div className="mt-3">
                <MethodGuide current={vps.protocol} />
              </div>
            </details>
          </>
        )}

        {vps && (!vps.configured || editing) && (
          <VpsForm
            initialName={vps.name ?? ""}
            initialProtocol={vps.protocol ?? "wireguard"}
            onSaved={(saved) => {
              onChange(saved);
              setEditing(false);
              setTest(null);
            }}
            onCancel={vps.configured ? () => setEditing(false) : undefined}
          />
        )}

        <VpsDocs />
      </CardContent>
    </Card>
  );
}

const ROW_LABEL = "text-muted-foreground";

/** Datos públicos del VPS guardado, según el método (nunca los secretos). */
function VpsSummary({ vps }: { vps: VpsRead }) {
  const method = vpsMethod(vps.protocol);
  return (
    <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-sm">
      <dt className={ROW_LABEL}>Nombre</dt>
      <dd>{vps.name}</dd>
      <dt className={ROW_LABEL}>Método</dt>
      <dd>
        {method.label} <span className="text-muted-foreground">· {method.summary}</span>
      </dd>
      <dt className={ROW_LABEL}>{vps.protocol === "socks5" ? "Proxy" : "Endpoint"}</dt>
      <dd className="font-mono text-xs">{vps.endpoint}</dd>
      {vps.protocol === "wireguard" && (
        <>
          <dt className={ROW_LABEL}>Direcciones</dt>
          <dd className="font-mono text-xs">{vps.addresses.join(", ")}</dd>
          <dt className={ROW_LABEL}>Clave pública</dt>
          <dd className="font-mono text-xs break-all">{vps.public_key}</dd>
          <dt className={ROW_LABEL}>Clave precompartida</dt>
          <dd>{vps.preshared_key ? "Sí" : "No"}</dd>
        </>
      )}
      {vps.protocol === "ssh" && (
        <>
          <dt className={ROW_LABEL}>Usuario</dt>
          <dd className="font-mono text-xs">{vps.username}</dd>
          <dt className={ROW_LABEL}>Clave del cliente</dt>
          <dd className="grid gap-1">
            {vps.client_public_key && (
              <span className="flex items-start gap-1">
                <span className="font-mono text-xs break-all">{vps.client_public_key}</span>
                <CopyButton value={vps.client_public_key} />
              </span>
            )}
            <span className="font-mono text-xs text-muted-foreground">
              {vps.client_key_fingerprint}
            </span>
          </dd>
          <dt className={ROW_LABEL}>Claves del servidor</dt>
          <dd className="grid gap-0.5 font-mono text-xs">
            {vps.host_key_fingerprints.map((fp) => (
              <span key={fp}>{fp}</span>
            ))}
          </dd>
        </>
      )}
      {vps.protocol === "socks5" && (
        <>
          <dt className={ROW_LABEL}>Autenticación</dt>
          <dd>
            {vps.auth ? (
              <>
                Usuario <span className="font-mono text-xs">{vps.username}</span> y contraseña
              </>
            ) : (
              "Sin usuario ni contraseña"
            )}
          </dd>
        </>
      )}
      {vps.updated_at && (
        <>
          <dt className={ROW_LABEL}>Actualizado</dt>
          <dd className="font-mono text-xs">{formatUtc(vps.updated_at)}</dd>
        </>
      )}
    </dl>
  );
}

/**
 * Los tres métodos con su explicación, pros y contras. Con `onSelect`, son el selector del
 * formulario; sin él, solo informan (y marcan el que está en uso).
 */
function MethodGuide({
  current,
  onSelect,
}: {
  current: VpsProtocol | null;
  onSelect?: (protocol: VpsProtocol) => void;
}) {
  return (
    <div className="grid gap-3">
      <div
        className="grid gap-3 lg:grid-cols-3"
        role={onSelect ? "radiogroup" : undefined}
        aria-label={onSelect ? "Método de salida" : undefined}
      >
        {VPS_METHODS.map((m) => {
          const active = m.protocol === current;
          const content = (
            <>
              <span className="flex flex-wrap items-center gap-2">
                <span className="font-medium">{m.label}</span>
                <span className="text-xs text-muted-foreground">{m.summary}</span>
                {active && !onSelect && (
                  <Badge className="bg-primary/15 text-primary">En uso</Badge>
                )}
              </span>
              <span className="text-xs text-muted-foreground">{m.how}</span>
              <ul className="grid gap-1 text-xs">
                {m.pros.map((p) => (
                  <li key={p} className="flex gap-1.5">
                    <Check className="mt-0.5 size-3.5 shrink-0 text-success" aria-label="A favor" />
                    <span>{p}</span>
                  </li>
                ))}
                {m.cons.map((c) => (
                  <li key={c} className="flex gap-1.5">
                    <Minus
                      className="mt-0.5 size-3.5 shrink-0 text-warning"
                      aria-label="En contra"
                    />
                    <span>{c}</span>
                  </li>
                ))}
              </ul>
            </>
          );
          const box = cn(
            "grid content-start gap-2 rounded-lg border p-3 text-left text-sm",
            active && "border-primary bg-primary/5",
          );
          return onSelect ? (
            <button
              key={m.protocol}
              type="button"
              role="radio"
              aria-checked={active}
              className={cn(
                box,
                "transition-colors hover:border-primary/60",
                "focus-visible:outline-2 focus-visible:outline-primary",
              )}
              onClick={() => onSelect(m.protocol)}
            >
              {content}
            </button>
          ) : (
            <div key={m.protocol} className={box}>
              {content}
            </div>
          );
        })}
      </div>
      <p className="text-xs text-muted-foreground">
        Con los tres, los nombres de dominio se resuelven en el otro extremo (no en este
        servidor) y, si la salida cae, las ejecuciones fallan en lugar de salir por la IP del
        servidor.
      </p>
    </div>
  );
}

/**
 * Alta o reemplazo de la config con el método elegido. Los secretos (fichero de WireGuard, clave
 * privada, contraseña) no se vuelven a mostrar: al reemplazar hay que darlos otra vez.
 */
function VpsForm({
  initialName,
  initialProtocol,
  onSaved,
  onCancel,
}: {
  initialName: string;
  initialProtocol: VpsProtocol;
  onSaved: (vps: VpsRead) => void;
  onCancel?: () => void;
}) {
  const id = useId();
  const [protocol, setProtocol] = useState<VpsProtocol>(initialProtocol);
  const [name, setName] = useState(initialName);
  const [config, setConfig] = useState("");
  const [host, setHost] = useState("");
  const [port, setPort] = useState("");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [privateKey, setPrivateKey] = useState("");
  const [hostKey, setHostKey] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const complete =
    name.trim() !== "" &&
    (protocol === "wireguard"
      ? config.trim() !== ""
      : host.trim() !== "" &&
        (protocol === "socks5"
          ? (username.trim() === "") === (password === "")
          : username.trim() !== "" && privateKey.trim() !== "" && hostKey.trim() !== ""));

  function payload(): VpsUpdate {
    const base = { name: name.trim(), protocol };
    if (protocol === "wireguard") return { ...base, config };
    const remote = { host: host.trim(), port: port.trim() ? Number(port) : null };
    if (protocol === "ssh") {
      return {
        ...base,
        ...remote,
        username: username.trim(),
        private_key: privateKey,
        host_key: hostKey,
      };
    }
    return { ...base, ...remote, username: username.trim() || null, password: password || null };
  }

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      onSaved(await vpsApi.save(payload()));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSaving(false);
    }
  }

  return (
    <form onSubmit={onSubmit} className="grid gap-4">
      <MethodGuide current={protocol} onSelect={setProtocol} />

      <div className="grid gap-1.5 sm:max-w-64">
        <Label htmlFor={`${id}-name`}>Nombre</Label>
        <Input
          id={`${id}-name`}
          value={name}
          maxLength={100}
          placeholder={
            protocol === "socks5" ? "p. ej. Proxy residencial ES" : "p. ej. VPS Hetzner Ámsterdam"
          }
          onChange={(e) => setName(e.target.value)}
          required
        />
      </div>

      {protocol === "wireguard" && (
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
            <code>[Interface]</code> y un <code>[Peer]</code> (el VPS). DNS y AllowedIPs se
            ignoran: todo el tráfico de las herramientas va por el túnel. Se guarda como secreto y
            no se vuelve a mostrar.
          </p>
        </div>
      )}

      {protocol !== "wireguard" && (
        <div className="grid gap-3 sm:grid-cols-[minmax(0,1fr)_7rem] sm:max-w-xl">
          <div className="grid gap-1.5">
            <Label htmlFor={`${id}-host`}>
              {protocol === "ssh" ? "Host del VPS" : "Host del proxy"}
            </Label>
            <Input
              id={`${id}-host`}
              value={host}
              maxLength={255}
              placeholder={
                protocol === "ssh" ? "vps.ejemplo.com o 203.0.113.10" : "proxy.ejemplo.com"
              }
              spellCheck={false}
              autoComplete="off"
              className="font-mono text-sm"
              onChange={(e) => setHost(e.target.value)}
              required
            />
          </div>
          <div className="grid gap-1.5">
            <Label htmlFor={`${id}-port`}>Puerto</Label>
            <Input
              id={`${id}-port`}
              type="number"
              min={1}
              max={65535}
              value={port}
              placeholder={protocol === "ssh" ? "22" : "1080"}
              className="font-mono text-sm"
              onChange={(e) => setPort(e.target.value)}
            />
          </div>
        </div>
      )}

      {protocol === "ssh" && (
        <>
          <div className="grid gap-1.5 sm:max-w-64">
            <Label htmlFor={`${id}-user`}>Usuario</Label>
            <Input
              id={`${id}-user`}
              value={username}
              maxLength={64}
              placeholder="tunnel"
              spellCheck={false}
              autoComplete="off"
              className="font-mono text-sm"
              onChange={(e) => setUsername(e.target.value)}
              required
            />
          </div>
          <div className="grid gap-1.5">
            <Label htmlFor={`${id}-key`}>Clave privada</Label>
            <Textarea
              id={`${id}-key`}
              value={privateKey}
              onChange={(e) => setPrivateKey(e.target.value)}
              placeholder={PRIVATE_KEY_PLACEHOLDER}
              spellCheck={false}
              autoComplete="off"
              rows={6}
              className="font-mono text-xs"
              required
            />
            <p className="text-xs text-muted-foreground">
              Sin frase de paso. Créala solo para esto con{" "}
              <code>ssh-keygen -t ed25519 -N &quot;&quot; -f takedownhq</code> y añade el contenido
              de <code>takedownhq.pub</code> al <code>~/.ssh/authorized_keys</code> del usuario en
              el VPS. Recomendado: un usuario dedicado y la línea con{" "}
              <code>restrict,port-forwarding</code> delante, para que la clave solo sirva para
              reenviar tráfico (sin terminal ni comandos). Se guarda como secreto y no se vuelve a
              mostrar.
            </p>
          </div>
          <div className="grid gap-1.5">
            <Label htmlFor={`${id}-hostkey`}>Clave pública del servidor</Label>
            <Textarea
              id={`${id}-hostkey`}
              value={hostKey}
              onChange={(e) => setHostKey(e.target.value)}
              placeholder={HOST_KEY_PLACEHOLDER}
              spellCheck={false}
              autoComplete="off"
              rows={3}
              className="font-mono text-xs"
              required
            />
            <p className="text-xs text-muted-foreground">
              Para comprobar que se conecta a tu VPS y no a otro: el contenido de{" "}
              <code>/etc/ssh/ssh_host_ed25519_key.pub</code> en el VPS (o la salida de{" "}
              <code>ssh-keyscan</code>, si te fías de la red desde la que lo ejecutas). Si el
              servidor presenta otra clave, no se conecta.
            </p>
          </div>
        </>
      )}

      {protocol === "socks5" && (
        <>
          <div className="grid gap-3 sm:grid-cols-2 sm:max-w-xl">
            <div className="grid gap-1.5">
              <Label htmlFor={`${id}-user`}>Usuario (opcional)</Label>
              <Input
                id={`${id}-user`}
                value={username}
                maxLength={255}
                spellCheck={false}
                autoComplete="off"
                className="font-mono text-sm"
                onChange={(e) => setUsername(e.target.value)}
              />
            </div>
            <div className="grid gap-1.5">
              <Label htmlFor={`${id}-pass`}>Contraseña (opcional)</Label>
              <Input
                id={`${id}-pass`}
                type="password"
                value={password}
                maxLength={255}
                autoComplete="new-password"
                className="font-mono text-sm"
                onChange={(e) => setPassword(e.target.value)}
              />
            </div>
          </div>
          <p className="text-xs text-muted-foreground">
            Usuario y contraseña, los dos o ninguno: sin espacios ni los caracteres{" "}
            <code>@ : # \</code>. La contraseña se guarda como secreto y no se vuelve a mostrar.
          </p>
          <p className="rounded-md border border-warning/40 bg-warning/10 px-3 py-2 text-xs">
            SOCKS5 no cifra: entre este servidor y el proxy, el usuario, la contraseña y los
            dominios que se visitan viajan en claro. El operador del sitio sigue sin ver la IP de
            este servidor, pero quien esté en medio sí ve el tráfico.
          </p>
        </>
      )}

      {error && <p className="text-sm text-destructive">{error}</p>}
      <div className="flex items-center gap-2">
        <Button type="submit" disabled={saving || !complete}>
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
