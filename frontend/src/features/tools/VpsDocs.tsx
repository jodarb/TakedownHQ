import { createElement, Fragment, useState, type ReactNode } from "react";
import {
  ArrowDown,
  Ban,
  BookOpen,
  Box,
  DoorOpen,
  Eye,
  Globe,
  KeyRound,
  ListChecks,
  Lock,
  LockOpen,
  Server,
  ShieldAlert,
  Wrench,
  type LucideIcon,
} from "lucide-react";

import { SectionTab } from "@/components/common/SectionTab";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";
import type { VpsProtocol } from "@/types/vps";

/*
 * Documentación de la salida por el VPS: una tarjeta propia debajo de la configuración, con una
 * descripción general (cómo sale una visita y qué pasa si la salida cae), una pestaña por método
 * (diagrama, quién ve qué, cómo prepararlo y qué revisar si falla) y una comparación.
 *
 * Los diagramas son HTML (siguen el tema claro u oscuro) sobre una rejilla: todas las cajas miden
 * lo mismo y las flechas tienen ancho fijo, así el texto no las deforma. Debajo de `md` pasan a
 * una columna.
 */

// --- Diagramas ------------------------------------------------------------------------------------

/** Cómo viaja el tráfico por un tramo: dentro del servidor, cifrado, en claro o sin salida. */
type Tone = "internal" | "encrypted" | "clear" | "blocked";

interface NodeSpec {
  kind: "node";
  icon: LucideIcon;
  title: string;
  detail: string;
  tone?: "target" | "fail";
}
interface LinkSpec {
  kind: "link";
  label: string;
  tone: Tone;
}
type Leaf = NodeSpec | LinkSpec;
/** Un elemento del diagrama: una caja, una flecha o una zona con nombre que agrupa varias. */
type Item = Leaf | { kind: "zone"; label: string; items: Leaf[] };

const node = (
  icon: LucideIcon,
  title: string,
  detail: string,
  tone?: "target" | "fail",
): NodeSpec => ({ kind: "node", icon, title, detail, tone });
const link = (label: string, tone: Tone): LinkSpec => ({ kind: "link", label, tone });
const zone = (label: string, items: Leaf[]): Item => ({ kind: "zone", label, items });

const TONE: Record<Tone, { icon: LucideIcon | null; text: string; line: string; label: string }> =
  {
    internal: {
      icon: null,
      text: "text-muted-foreground",
      line: "border-muted-foreground/60",
      label: "Dentro de tu servidor o por Internet",
    },
    encrypted: { icon: Lock, text: "text-success", line: "border-success", label: "Cifrado" },
    clear: { icon: LockOpen, text: "text-warning", line: "border-warning", label: "En claro" },
    blocked: { icon: Ban, text: "text-destructive", line: "border-destructive", label: "Sin salida" },
  };
// Los tramos sin cifrar o sin salida se dibujan con línea discontinua.
const DASHED: Tone[] = ["clear", "blocked"];

const LINK_WIDTH = "5.75rem";

function DiagramNode({ spec }: { spec: NodeSpec }) {
  return (
    <div
      className={cn(
        "relative z-10 flex h-full flex-col gap-1 rounded-md border bg-card px-3 py-2.5",
        spec.tone === "target" && "border-destructive/50",
        spec.tone === "fail" && "border-destructive bg-destructive/10",
      )}
    >
      <span className="flex items-center gap-1.5 text-xs font-semibold">
        {createElement(spec.icon, {
          className: cn("size-4 shrink-0", spec.tone ? "text-destructive" : "text-primary"),
          "aria-hidden": true,
        })}
        {spec.title}
      </span>
      <span className="text-[11px] leading-snug text-muted-foreground">{spec.detail}</span>
    </div>
  );
}

function DiagramLink({ spec }: { spec: LinkSpec }) {
  const tone = TONE[spec.tone];
  return (
    <div
      className={cn(
        "flex h-full items-center justify-center gap-2 py-1.5 md:flex-col md:gap-1 md:px-2 md:py-0",
        tone.text,
      )}
    >
      <span className="flex items-center justify-center gap-1 text-center text-[11px] leading-tight font-medium">
        {tone.icon &&
          createElement(tone.icon, { className: "size-3 shrink-0", "aria-hidden": true })}
        {spec.label}
      </span>
      {/* Horizontal: línea a todo el ancho con punta; vertical: flecha hacia abajo. */}
      <span className="relative hidden h-2.5 w-full items-center md:flex" aria-hidden>
        <span
          className={cn(
            "w-full border-t-2",
            tone.line,
            DASHED.includes(spec.tone) && "border-dashed",
          )}
        />
        <span
          className={cn("absolute right-0.5 size-2.5 rotate-45 border-t-2 border-r-2", tone.line)}
        />
      </span>
      <ArrowDown className="size-4 md:hidden" aria-hidden />
    </div>
  );
}

/**
 * Diagrama de flujo. En `md` y más, una rejilla de dos filas: arriba el nombre de cada zona (con
 * una llave) y abajo las cajas y las flechas, con una franja de fondo bajo las de cada zona. Las
 * cajas comparten el ancho y las flechas tienen uno fijo. En pantallas estrechas, una columna.
 */
function FlowDiagram({ items, caption }: { items: Item[]; caption: string }) {
  const columns: string[] = [];
  const cells: ReactNode[] = [];
  let col = 1;
  items.forEach((item, i) => {
    const leaves = item.kind === "zone" ? item.items : [item];
    if (item.kind === "zone") {
      const span = `${col} / span ${leaves.length}`;
      cells.push(
        <div
          key={`zl${i}`}
          className="flex flex-col items-center gap-1 pb-2 text-[10px] font-semibold tracking-wide text-muted-foreground uppercase md:row-start-1"
          style={{ gridColumn: span }}
        >
          {item.label}
          <span
            className="hidden h-1.5 w-full rounded-t-md border-x-2 border-t-2 border-muted-foreground/40 md:block"
            aria-hidden
          />
        </div>,
        <div
          key={`zb${i}`}
          className="-m-2 hidden rounded-lg border border-dashed border-primary/30 bg-primary/5 md:row-start-2 md:block"
          style={{ gridColumn: span }}
          aria-hidden
        />,
      );
    }
    leaves.forEach((leaf, j) => {
      columns.push(leaf.kind === "node" ? "minmax(0, 1fr)" : LINK_WIDTH);
      cells.push(
        <div key={`l${i}-${j}`} className="md:row-start-2" style={{ gridColumn: col }}>
          {leaf.kind === "node" ? <DiagramNode spec={leaf} /> : <DiagramLink spec={leaf} />}
        </div>,
      );
      col += 1;
    });
  });

  return (
    <figure className="grid gap-2">
      <div className="rounded-lg border bg-muted/20 p-4 md:px-5 md:pt-4 md:pb-6">
        <div
          className="flex flex-col md:grid"
          style={{ gridTemplateColumns: columns.join(" ") }}
          role="img"
          aria-label={caption}
        >
          {cells}
        </div>
      </div>
      <figcaption className="text-xs text-muted-foreground">{caption}</figcaption>
    </figure>
  );
}

function Legend() {
  return (
    <ul className="flex flex-wrap gap-x-5 gap-y-1 text-[11px]">
      {(Object.keys(TONE) as Tone[]).map((tone) => (
        <li key={tone} className={cn("flex items-center gap-1.5", TONE[tone].text)}>
          <span
            className={cn(
              "w-6 border-t-2",
              TONE[tone].line,
              DASHED.includes(tone) && "border-dashed",
            )}
            aria-hidden
          />
          {TONE[tone].label}
        </li>
      ))}
    </ul>
  );
}

const SERVER = "Tu servidor (TakedownHQ)";
const CONTAINER = node(Box, "Contenedor de captura", "Visita el sitio, en una red sin Internet");
const TO_DOOR = link("proxy HTTP", "internal");
const TO_SITE = link("Internet", "internal");
const door = (detail: string, tone?: "fail") => node(DoorOpen, "Puerta de salida", detail, tone);

const OVERVIEW: Item[] = [
  zone(SERVER, [CONTAINER, TO_DOOR, door("La única salida de esa red")]),
  link("según el método", "internal"),
  node(Server, "VPS o proxy", "Hace la petición por ti"),
  TO_SITE,
  node(ShieldAlert, "Sitio malicioso", "Ve la IP del VPS o del proxy", "target"),
];

const FAIL_CLOSED: Item[] = [
  zone(SERVER, [CONTAINER, TO_DOOR, door("Caída: el túnel o el proxy no responde", "fail")]),
  link("sin otra ruta", "blocked"),
  node(Ban, "Ejecución fallida", "Nunca sale por la IP del servidor", "fail"),
];

// --- Pestañas por método -------------------------------------------------------------------------

interface MethodDoc {
  key: VpsProtocol;
  tab: string;
  icon: LucideIcon;
  title: string;
  intro: ReactNode;
  diagram: Item[];
  caption: string;
  /** Quién ve qué: [quién, qué ve]. */
  sees: [string, string][];
  setup: ReactNode[];
  /** Si «Probar conexión» falla: [mensaje, qué revisar]. */
  failures: [string, string][];
}

const METHOD_DOCS: [MethodDoc, ...MethodDoc[]] = [
  {
    key: "wireguard",
    tab: "WireGuard",
    icon: Lock,
    title: "Túnel VPN a tu VPS",
    intro: (
      <>
        La puerta de salida es un cliente WireGuard que abre un túnel VPN con tu VPS. Todo lo que
        sale de las herramientas entra cifrado en el túnel y el VPS lo envía a Internet con su
        propia IP. Es el método más rápido y estable cuando hay mucho tráfico.
      </>
    ),
    diagram: [
      zone(SERVER, [CONTAINER, TO_DOOR, door("Cliente WireGuard")]),
      link("WireGuard (UDP)", "encrypted"),
      node(Server, "Tu VPS", "Servidor WireGuard con NAT"),
      TO_SITE,
      node(ShieldAlert, "Sitio malicioso", "Ve la IP del VPS", "target"),
    ],
    caption: "El tráfico va cifrado por el túnel hasta tu VPS, que lo envía al sitio con su IP.",
    sees: [
      ["El sitio malicioso", "La IP de tu VPS. Nunca la de tu servidor."],
      [
        "Tu proveedor de hosting y la red intermedia",
        "Tráfico cifrado hacia la IP del VPS. Ni los dominios ni el contenido.",
      ],
      [
        "Tu VPS y su proveedor",
        "Los dominios que se visitan y el contenido de las webs sin HTTPS (el de HTTPS va cifrado de extremo a extremo).",
      ],
    ],
    setup: [
      <>Instala en el VPS un servidor WireGuard con reenvío y NAT hacia Internet.</>,
      <>
        Genera el fichero de cliente (formato wg-quick: una sección <code>[Interface]</code> y un{" "}
        <code>[Peer]</code>) y pégalo en la configuración.
      </>,
      <>
        Este servidor necesita <code>/dev/net/tun</code>.
      </>,
    ],
    failures: [
      [
        "El túnel no está sano",
        "El mensaje incluye las últimas líneas del cliente WireGuard. Comprueba que el endpoint (host y puerto UDP) es accesible, que la clave pública del VPS es la correcta y que este servidor tiene /dev/net/tun.",
      ],
    ],
  },
  {
    key: "ssh",
    tab: "SSH",
    icon: KeyRound,
    title: "Túnel SSH a tu VPS",
    intro: (
      <>
        La puerta de salida entra por SSH en tu VPS con una clave y abre un reenvío dinámico, como{" "}
        <code>ssh -D</code>. Cada conexión de las herramientas viaja cifrada dentro de esa sesión y
        es el propio VPS quien la abre hacia el sitio. No hay que instalar nada en el VPS; a
        cambio, con mucho tráfico es más lento, porque todo va por una sola conexión.
      </>
    ),
    diagram: [
      zone(SERVER, [CONTAINER, TO_DOOR, door("Pasarela con «ssh -D»")]),
      link("SSH (TCP 22)", "encrypted"),
      node(Server, "Tu VPS", "sshd abre cada conexión"),
      TO_SITE,
      node(ShieldAlert, "Sitio malicioso", "Ve la IP del VPS", "target"),
    ],
    caption:
      "El tráfico va cifrado dentro de la sesión SSH hasta tu VPS, que abre cada conexión con su IP.",
    sees: [
      ["El sitio malicioso", "La IP de tu VPS. Nunca la de tu servidor."],
      [
        "Tu proveedor de hosting y la red intermedia",
        "Una conexión SSH cifrada hacia el VPS. Ni los dominios ni el contenido.",
      ],
      ["Tu VPS y su proveedor", "Los dominios que se visitan y el contenido de las webs sin HTTPS."],
    ],
    setup: [
      <>
        En el VPS, crea un usuario dedicado (p. ej. <code>tunnel</code>).
      </>,
      <>
        En tu equipo, genera una clave solo para esto:{" "}
        <code>ssh-keygen -t ed25519 -N &quot;&quot; -f takedownhq</code>.
      </>,
      <>
        Añade <code>takedownhq.pub</code> al <code>~/.ssh/authorized_keys</code> de ese usuario,
        con <code>restrict,port-forwarding</code> delante de la línea: la clave solo servirá para
        reenviar tráfico (sin terminal ni comandos).
      </>,
      <>
        Copia la clave pública del servidor (<code>/etc/ssh/ssh_host_ed25519_key.pub</code> en el
        VPS). Solo se conecta si el servidor presenta esa clave: así nadie puede hacerse pasar por
        tu VPS.
      </>,
      <>
        El VPS debe permitir el reenvío de puertos (<code>AllowTcpForwarding</code>, activo por
        defecto en OpenSSH).
      </>,
    ],
    failures: [
      [
        "No se puede conectar con…",
        "El host o el puerto no son correctos, el VPS está caído o un cortafuegos lo impide.",
      ],
      [
        "Host key verification failed",
        "El servidor presenta una clave distinta de la indicada. Comprueba que es tu VPS antes de cambiarla.",
      ],
      [
        "Permission denied (publickey)",
        "El VPS no acepta la clave: revisa el usuario y su authorized_keys.",
      ],
      [
        "Activa pero no deja salir",
        "La sesión SSH está abierta, pero el VPS no permite el reenvío (AllowTcpForwarding).",
      ],
    ],
  },
  {
    key: "socks5",
    tab: "SOCKS5",
    icon: Globe,
    title: "Proxy SOCKS5, propio o de un proveedor",
    intro: (
      <>
        La puerta de salida reenvía todo a un servidor proxy SOCKS5, que hace las peticiones por
        ti. Sirve con proveedores de proxies (también residenciales, con IPs de conexiones
        domésticas) sin tener un VPS. Es lo más fácil de configurar, pero{" "}
        <strong>no cifra</strong> entre tu servidor y el proxy.
      </>
    ),
    diagram: [
      zone(SERVER, [CONTAINER, TO_DOOR, door("Pasarela hacia el SOCKS5")]),
      link("SOCKS5", "clear"),
      node(Globe, "Proxy SOCKS5", "Tuyo o de un proveedor"),
      TO_SITE,
      node(ShieldAlert, "Sitio malicioso", "Ve la IP del proxy", "target"),
    ],
    caption:
      "Entre tu servidor y el proxy no hay cifrado; el proxy envía el tráfico al sitio con su IP.",
    sees: [
      ["El sitio malicioso", "La IP del proxy. Nunca la de tu servidor."],
      [
        "Tu proveedor de hosting y la red intermedia",
        "El usuario y la contraseña del proxy, los dominios que se visitan y el contenido de las webs sin HTTPS.",
      ],
      ["El proveedor del proxy", "Los dominios que se visitan y el contenido de las webs sin HTTPS."],
    ],
    setup: [
      <>Necesitas el host y el puerto del proxy y, si los pide, usuario y contraseña.</>,
      <>
        Usuario y contraseña, los dos o ninguno, sin espacios ni los caracteres{" "}
        <code>@ : # \</code>.
      </>,
      <>Si el proveedor solo admite IPs autorizadas, autoriza la IP de este servidor.</>,
      <>Elige un proveedor de confianza: ve todo el tráfico que pasa por él.</>,
    ],
    failures: [
      [
        "No se puede conectar con el proxy",
        "El host o el puerto no son correctos, el proxy está caído o un cortafuegos lo impide.",
      ],
      ["¿Usuario o contraseña incorrectos?", "El proxy responde pero rechaza las credenciales."],
      [
        "Responde pero no deja salir",
        "El proveedor puede exigir que la IP de este servidor esté autorizada o limitar los destinos.",
      ],
    ],
  },
];

const COMPARISON: { label: string; values: [ReactNode, ReactNode, ReactNode] }[] = [
  {
    label: "Cifrado hasta el VPS o el proxy",
    values: [
      "Sí",
      "Sí",
      <span key="no" className="font-medium text-warning">
        No
      </span>,
    ],
  },
  {
    label: "Qué hay que instalar en el otro extremo",
    values: ["Servidor WireGuard", "Nada (basta sshd)", "Nada (lo da el proveedor)"],
  },
  { label: "Velocidad con mucho tráfico", values: ["La mejor", "Menor", "Depende del proveedor"] },
  {
    label: "Requisito en este servidor",
    values: [<code key="tun">/dev/net/tun</code>, "Ninguno", "Ninguno"],
  },
  { label: "Sirve sin tener un VPS", values: ["No", "No", "Sí"] },
];

// --- Componente ----------------------------------------------------------------------------------

function Heading({ icon, children }: { icon: LucideIcon; children: ReactNode }) {
  return (
    <h3 className="flex items-center gap-2 text-sm font-semibold">
      {createElement(icon, { className: "size-4 text-primary", "aria-hidden": true })}
      {children}
    </h3>
  );
}

function MethodPanel({ doc }: { doc: MethodDoc }) {
  return (
    <div className="grid gap-5">
      <p className="text-sm text-muted-foreground">{doc.intro}</p>
      <FlowDiagram items={doc.diagram} caption={doc.caption} />
      <div className="grid gap-5 md:grid-cols-2">
        <div className="grid content-start gap-2">
          <Heading icon={Eye}>Quién ve qué</Heading>
          <dl className="grid gap-2 text-xs">
            {doc.sees.map(([who, what]) => (
              <div key={who} className="grid gap-0.5">
                <dt className="font-medium">{who}</dt>
                <dd className="text-muted-foreground">{what}</dd>
              </div>
            ))}
          </dl>
        </div>
        <div className="grid content-start gap-2">
          <Heading icon={ListChecks}>Cómo prepararlo</Heading>
          <ol className="grid list-decimal gap-1.5 pl-5 text-xs text-muted-foreground">
            {doc.setup.map((step, i) => (
              <li key={i}>{step}</li>
            ))}
          </ol>
        </div>
      </div>
      <div className="grid gap-2">
        <Heading icon={Wrench}>Si «Probar conexión» falla</Heading>
        <dl className="grid gap-x-4 gap-y-2 text-xs sm:grid-cols-[15rem_1fr]">
          {doc.failures.map(([msg, fix]) => (
            <Fragment key={msg}>
              <dt className="font-mono">{msg}</dt>
              <dd className="text-muted-foreground">{fix}</dd>
            </Fragment>
          ))}
        </dl>
      </div>
    </div>
  );
}

/**
 * Cómo funciona la salida por el VPS: descripción general y una pestaña por método. Abre en la
 * pestaña del método configurado (`current`), o en WireGuard si no hay ninguno.
 */
export function VpsDocs({ current }: { current: VpsProtocol | null }) {
  const [chosen, setChosen] = useState<VpsProtocol | null>(null);
  const selected = chosen ?? current ?? "wireguard";
  const doc = METHOD_DOCS.find((d) => d.key === selected) ?? METHOD_DOCS[0];

  return (
    <Card>
      <CardHeader className="flex flex-row items-start gap-3">
        <div className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-primary/15 text-primary">
          <BookOpen className="size-5" />
        </div>
        <div className="grid min-w-0 flex-1 gap-1.5">
          <CardTitle>Cómo funciona la salida por el VPS</CardTitle>
          <CardDescription>
            Por dónde sale una visita, qué pasa si la salida cae y en qué se diferencian los tres
            métodos.
          </CardDescription>
        </div>
      </CardHeader>

      <CardContent className="grid gap-8">
        <section className="grid gap-4">
          <p className="text-sm text-muted-foreground">
            Las herramientas que tocan al objetivo (webs y capturas, «¿Sigue en línea?»,
            descubrimiento de rutas y contenido descargable) visitan sitios maliciosos. Si lo
            hicieran desde este servidor, su operador vería tu IP: sabría que lo están
            investigando y podría bloquearte o atacar tu infraestructura. Con «Salir por el VPS»
            activado, la visita sale por otra máquina.
          </p>
          <FlowDiagram
            items={OVERVIEW}
            caption="La visita solo puede salir por la puerta de salida, y el sitio ve la IP del otro extremo."
          />
          <Legend />
          <ul className="grid list-disc gap-1.5 pl-5 text-sm text-muted-foreground">
            <li>
              Cada visita se hace en un <strong>contenedor de captura</strong> desechable, en una
              red interna <strong>sin acceso a Internet</strong>. Su única salida es la{" "}
              <strong>puerta de salida</strong>, un proxy dentro de tu servidor.
            </li>
            <li>
              Lo que cambia entre métodos es cómo lleva esa puerta el tráfico hasta el otro
              extremo: un túnel WireGuard, una sesión SSH o un proxy SOCKS5.
            </li>
            <li>
              Los <strong>nombres de dominio se resuelven en el otro extremo</strong>, nunca en
              este servidor: el DNS de tu servidor no llega a ver qué dominios se visitan.
            </li>
            <li>
              La puerta se levanta sola cuando una herramienta la necesita y se comprueba antes y
              después de cada ejecución.
            </li>
          </ul>
        </section>

        <section className="grid gap-4">
          <Heading icon={Ban}>Si la salida cae</Heading>
          <FlowDiagram
            items={FAIL_CLOSED}
            caption="Si el túnel o el proxy no responden, la visita no tiene por dónde salir y la ejecución falla."
          />
          <ul className="grid list-disc gap-1.5 pl-5 text-sm text-muted-foreground">
            <li>
              <strong>Nunca sale por la IP del servidor</strong>: la red del contenedor no tiene
              otra ruta. No depende de que algo lo compruebe a tiempo.
            </li>
            <li>
              Si la salida cae a mitad de una ejecución, sus resultados se descartan: un «no
              responde» sería un fallo nuestro, no del sitio.
            </li>
            <li>
              En el detalle de cada activo, la marca «VPS · no disponible» bloquea los botones de
              esas herramientas, y un aviso en la cabecera permite desactivarlas hasta que se
              arregle.
            </li>
          </ul>
        </section>

        <section className="grid gap-4 border-t pt-6">
          <Heading icon={Server}>Particularidades de cada método</Heading>
          <div
            role="tablist"
            aria-label="Método de salida"
            className="flex w-fit flex-wrap gap-1 rounded-lg border bg-muted/30 p-1"
          >
            {METHOD_DOCS.map((d) => (
              <SectionTab
                key={d.key}
                active={d.key === selected}
                onClick={() => setChosen(d.key)}
                icon={createElement(d.icon, { className: "size-4", "aria-hidden": true })}
              >
                {d.tab}
                {d.key === current && (
                  <span className="text-xs font-normal text-success">en uso</span>
                )}
              </SectionTab>
            ))}
          </div>
          <div role="tabpanel" aria-label={doc.tab} className="grid gap-3">
            <h3 className="text-base font-semibold">{doc.title}</h3>
            <MethodPanel doc={doc} />
          </div>
        </section>

        <section className="grid gap-3 border-t pt-6">
          <Heading icon={ListChecks}>Comparación</Heading>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[34rem] text-left text-xs">
              <thead>
                <tr className="border-b text-muted-foreground">
                  <th className="py-2 pr-3 font-medium" />
                  {METHOD_DOCS.map((d) => (
                    <th key={d.key} className="py-2 pr-3 font-medium">
                      {d.tab}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {COMPARISON.map((row) => (
                  <tr key={row.label} className="border-b last:border-0">
                    <th className="py-2 pr-3 font-medium">{row.label}</th>
                    {row.values.map((v, i) => (
                      <td key={i} className="py-2 pr-3">
                        {v}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="text-xs text-muted-foreground">
            En los tres, el sitio ve la IP del otro extremo, los dominios se resuelven allí y, si
            la salida cae, las ejecuciones fallan. Con un VPS propio (WireGuard o SSH), conviene un
            cortafuegos en el VPS que impida reenviar su tráfico a redes privadas y a{" "}
            <code>169.254.0.0/16</code> (metadatos del proveedor). Si el VPS o el proxy está en
            una red privada, añade su rango a <code>SANDBOX_FIREWALL_ALLOW</code>.
          </p>
        </section>
      </CardContent>
    </Card>
  );
}
