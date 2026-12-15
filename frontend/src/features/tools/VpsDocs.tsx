import { createElement, type ReactNode } from "react";
import {
  ArrowDown,
  ArrowRight,
  Ban,
  BookOpen,
  Box,
  DoorOpen,
  Eye,
  Globe,
  KeyRound,
  Lock,
  LockOpen,
  Network,
  Server,
  ShieldAlert,
  type LucideIcon,
} from "lucide-react";

import { cn } from "@/lib/utils";

/*
 * Documentación de la salida por el VPS, plegada al final de Configuración → VPS de salida:
 * cómo sale una visita, qué pasa si la salida cae y, para cada método, un diagrama, quién ve qué
 * y cómo prepararlo. Los diagramas son HTML (horizontales en pantallas anchas, verticales en las
 * estrechas) para que sigan el tema claro u oscuro.
 */

// --- Diagramas ------------------------------------------------------------------------------------

/** Cómo viaja el tráfico por un tramo: dentro del servidor, cifrado, en claro o sin salida. */
type Tone = "internal" | "encrypted" | "clear" | "blocked";

type Item =
  | { kind: "node"; icon: LucideIcon; title: string; detail: string; tone?: "target" | "fail" }
  | { kind: "link"; label: string; tone: Tone }
  | { kind: "group"; label: string; items: Item[] };

const node = (
  icon: LucideIcon,
  title: string,
  detail: string,
  tone?: "target" | "fail",
): Item => ({ kind: "node", icon, title, detail, tone });
const link = (label: string, tone: Tone): Item => ({ kind: "link", label, tone });
const group = (label: string, items: Item[]): Item => ({ kind: "group", label, items });

const TONE: Record<Tone, { icon: LucideIcon | null; text: string; line: string }> = {
  internal: { icon: null, text: "text-muted-foreground", line: "border-muted-foreground/50" },
  encrypted: { icon: Lock, text: "text-success", line: "border-success" },
  clear: { icon: LockOpen, text: "text-warning", line: "border-warning border-dashed" },
  blocked: { icon: Ban, text: "text-destructive", line: "border-destructive border-dashed" },
};

function DiagramNode({ item }: { item: Extract<Item, { kind: "node" }> }) {
  return (
    <div
      className={cn(
        "flex min-w-0 flex-1 items-start gap-2 rounded-md border bg-card px-2.5 py-2",
        item.tone === "target" && "border-destructive/50 bg-destructive/5",
        item.tone === "fail" && "border-destructive bg-destructive/10",
      )}
    >
      {createElement(item.icon, {
        className: cn(
          "mt-0.5 size-4 shrink-0",
          item.tone ? "text-destructive" : "text-primary",
        ),
        "aria-hidden": true,
      })}
      <div className="grid min-w-0 gap-0.5">
        <span className="text-xs font-medium">{item.title}</span>
        <span className="text-[11px] leading-snug text-muted-foreground">{item.detail}</span>
      </div>
    </div>
  );
}

function DiagramLink({ item }: { item: Extract<Item, { kind: "link" }> }) {
  const tone = TONE[item.tone];
  return (
    <div
      className={cn(
        "flex shrink-0 items-center justify-center gap-1.5 px-1 py-1 lg:w-24 lg:flex-col",
        tone.text,
      )}
    >
      <span className="flex items-center gap-1 text-center text-[11px] leading-tight font-medium">
        {tone.icon && createElement(tone.icon, { className: "size-3 shrink-0", "aria-hidden": true })}
        {item.label}
      </span>
      <span className="flex items-center" aria-hidden>
        <span className={cn("hidden w-16 border-t-2 lg:block", tone.line)} />
        <span className={cn("h-4 border-l-2 lg:hidden", tone.line)} />
        <ArrowRight className="hidden size-3.5 -ml-1 lg:block" />
        <ArrowDown className="size-3.5 lg:hidden" />
      </span>
    </div>
  );
}

function DiagramItems({ items }: { items: Item[] }) {
  return items.map((item, i) => {
    if (item.kind === "node") return <DiagramNode key={i} item={item} />;
    if (item.kind === "link") return <DiagramLink key={i} item={item} />;
    return (
      <div
        key={i}
        className="relative flex min-w-0 flex-[2] flex-col items-stretch rounded-lg border border-dashed px-2 pt-5 pb-2 lg:flex-row"
      >
        <span className="absolute top-1 left-2 text-[10px] font-semibold tracking-wide text-muted-foreground uppercase">
          {item.label}
        </span>
        <DiagramItems items={item.items} />
      </div>
    );
  });
}

/** Diagrama de flujo: nodos unidos por flechas con el tipo de tramo, en grupos con nombre. */
function FlowDiagram({ items, caption }: { items: Item[]; caption: string }) {
  return (
    <figure className="grid gap-2">
      <div
        className="flex flex-col items-stretch rounded-lg border bg-muted/30 p-3 lg:flex-row lg:items-center"
        role="img"
        aria-label={caption}
      >
        <DiagramItems items={items} />
      </div>
      <figcaption className="text-xs text-muted-foreground">{caption}</figcaption>
    </figure>
  );
}

function Legend() {
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-[11px]">
      {(
        [
          ["internal", "Dentro de tu servidor"],
          ["encrypted", "Cifrado"],
          ["clear", "En claro"],
          ["blocked", "Sin salida"],
        ] as const
      ).map(([tone, label]) => (
        <li key={tone} className={cn("flex items-center gap-1.5", TONE[tone].text)}>
          <span className={cn("w-6 border-t-2", TONE[tone].line)} aria-hidden />
          {label}
        </li>
      ))}
    </ul>
  );
}

// Los dos primeros pasos son iguales en los tres métodos.
const INSIDE = (door: string): Item[] => [
  node(Box, "Contenedor de captura", "Visita el sitio. Red interna, sin Internet"),
  link("proxy HTTP", "internal"),
  node(DoorOpen, "Puerta de salida", door),
];

const OVERVIEW: Item[] = [
  group("Tu servidor (TakedownHQ)", INSIDE("Única salida de esa red")),
  link("túnel o proxy, según el método", "internal"),
  node(Server, "Tu VPS o el proxy", "Hace la petición por ti"),
  link("Internet", "internal"),
  node(ShieldAlert, "Sitio malicioso", "Ve la IP del VPS o del proxy", "target"),
];

const FAIL_CLOSED: Item[] = [
  group("Tu servidor (TakedownHQ)", [
    node(Box, "Contenedor de captura", "Red interna, sin Internet"),
    link("proxy HTTP", "internal"),
    node(DoorOpen, "Puerta de salida", "Caída: el túnel o el proxy no responde", "fail"),
  ]),
  link("sin otra ruta", "blocked"),
  node(Ban, "Ejecución fallida", "Nunca sale por la IP del servidor", "fail"),
];

const DIAGRAMS: Record<"wireguard" | "ssh" | "socks5", Item[]> = {
  wireguard: [
    group("Tu servidor (TakedownHQ)", INSIDE("Cliente WireGuard (gluetun)")),
    link("túnel WireGuard (UDP)", "encrypted"),
    node(Server, "Tu VPS", "Servidor WireGuard con NAT a Internet"),
    link("Internet", "internal"),
    node(ShieldAlert, "Sitio malicioso", "Ve la IP del VPS", "target"),
  ],
  ssh: [
    group("Tu servidor (TakedownHQ)", INSIDE("Pasarela: proxy + «ssh -D»")),
    link("conexión SSH (TCP 22)", "encrypted"),
    node(Server, "Tu VPS", "sshd reenvía cada conexión"),
    link("Internet", "internal"),
    node(ShieldAlert, "Sitio malicioso", "Ve la IP del VPS", "target"),
  ],
  socks5: [
    group("Tu servidor (TakedownHQ)", INSIDE("Pasarela: proxy hacia el SOCKS5")),
    link("SOCKS5", "clear"),
    node(Globe, "Proxy SOCKS5", "Tuyo o de un proveedor"),
    link("Internet", "internal"),
    node(ShieldAlert, "Sitio malicioso", "Ve la IP del proxy", "target"),
  ],
};

// --- Textos por método ---------------------------------------------------------------------------

interface MethodDoc {
  key: "wireguard" | "ssh" | "socks5";
  title: string;
  intro: ReactNode;
  caption: string;
  /** Quién ve qué: [quién, qué ve]. */
  sees: [string, ReactNode][];
  setup: ReactNode[];
}

const METHOD_DOCS: MethodDoc[] = [
  {
    key: "wireguard",
    title: "WireGuard: túnel VPN a tu VPS",
    intro: (
      <>
        La puerta de salida es un cliente WireGuard que abre un túnel VPN con tu VPS. Todo lo que
        sale de las herramientas entra cifrado en el túnel y el VPS lo envía a Internet con su
        propia IP.
      </>
    ),
    caption:
      "WireGuard: el tráfico va cifrado hasta tu VPS, que lo envía al sitio con su IP.",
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
        <code>[Peer]</code>) y pégalo aquí.
      </>,
      <>
        Este servidor necesita <code>/dev/net/tun</code>.
      </>,
    ],
  },
  {
    key: "ssh",
    title: "SSH: túnel SSH a tu VPS",
    intro: (
      <>
        La puerta de salida es una pasarela que entra por SSH en tu VPS con una clave y abre un
        reenvío dinámico, como <code>ssh -D</code>. Cada conexión de las herramientas viaja
        cifrada dentro de esa sesión SSH y es el propio VPS quien la abre hacia el sitio.
      </>
    ),
    caption:
      "SSH: el tráfico va cifrado dentro de la sesión SSH hasta tu VPS, que abre cada conexión con su IP.",
    sees: [
      ["El sitio malicioso", "La IP de tu VPS. Nunca la de tu servidor."],
      [
        "Tu proveedor de hosting y la red intermedia",
        "Una conexión SSH cifrada hacia el VPS. Ni los dominios ni el contenido.",
      ],
      [
        "Tu VPS y su proveedor",
        "Los dominios que se visitan y el contenido de las webs sin HTTPS.",
      ],
    ],
    setup: [
      <>
        En el VPS, crea un usuario dedicado (p. ej. <code>tunnel</code>). No hay que instalar
        nada más.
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
        VPS). La pasarela solo se conecta si el servidor presenta esa clave: así nadie puede
        hacerse pasar por tu VPS.
      </>,
      <>
        El VPS debe permitir el reenvío de puertos (<code>AllowTcpForwarding</code>, activo por
        defecto en OpenSSH).
      </>,
    ],
  },
  {
    key: "socks5",
    title: "SOCKS5: proxy propio o de un proveedor",
    intro: (
      <>
        La puerta de salida es una pasarela que reenvía todo a un servidor proxy SOCKS5, que hace
        las peticiones por ti. Sirve con proveedores de proxies (también residenciales, con IPs de
        conexiones domésticas) sin tener un VPS.
      </>
    ),
    caption:
      "SOCKS5: entre tu servidor y el proxy no hay cifrado; el proxy envía el tráfico al sitio con su IP.",
    sees: [
      ["El sitio malicioso", "La IP del proxy. Nunca la de tu servidor."],
      [
        "Tu proveedor de hosting y la red intermedia",
        "El usuario y la contraseña del proxy, los dominios que se visitan y el contenido de las webs sin HTTPS.",
      ],
      [
        "El proveedor del proxy",
        "Los dominios que se visitan y el contenido de las webs sin HTTPS.",
      ],
    ],
    setup: [
      <>Necesitas el host y el puerto del proxy y, si los pide, usuario y contraseña.</>,
      <>
        Usuario y contraseña, los dos o ninguno, sin espacios ni los caracteres{" "}
        <code>@ : # \</code>.
      </>,
      <>
        Elige un proveedor de confianza: ve todo el tráfico que pasa por él.
      </>,
    ],
  },
];

const COMPARISON: { label: string; values: [ReactNode, ReactNode, ReactNode] }[] = [
  {
    label: "Cifrado hasta el VPS o el proxy",
    values: ["Sí", "Sí", <span key="no" className="text-warning">No</span>],
  },
  {
    label: "Qué hay que instalar en el otro extremo",
    values: ["Servidor WireGuard", "Nada (basta sshd)", "Nada (lo da el proveedor)"],
  },
  {
    label: "Velocidad con mucho tráfico",
    values: ["La mejor", "Menor (una sola conexión)", "Depende del proveedor"],
  },
  {
    label: "Requisito en este servidor",
    values: [<code key="tun">/dev/net/tun</code>, "Ninguno", "Ninguno"],
  },
  {
    label: "Sin tener un VPS",
    values: ["No", "No", "Sí"],
  },
];

const TROUBLESHOOTING: [string, string][] = [
  [
    "No se puede conectar con…",
    "El host o el puerto no son correctos, el VPS o el proxy están caídos, o un cortafuegos lo impide. Si está en una red privada, añade su rango a SANDBOX_FIREWALL_ALLOW.",
  ],
  [
    "¿Usuario o contraseña incorrectos?",
    "El proxy SOCKS5 responde pero rechaza las credenciales.",
  ],
  [
    "Host key verification failed",
    "El servidor SSH presenta una clave distinta de la indicada. Comprueba que es tu VPS antes de cambiarla.",
  ],
  [
    "Permission denied (publickey)",
    "El VPS no acepta la clave: revisa el usuario y el authorized_keys.",
  ],
  [
    "Activa pero no deja salir",
    "La sesión SSH está abierta, pero el VPS no permite el reenvío (AllowTcpForwarding).",
  ],
];

// --- Componente ----------------------------------------------------------------------------------

function Heading({ icon, children }: { icon: LucideIcon; children: ReactNode }) {
  return (
    <h4 className="flex items-center gap-2 text-sm font-semibold">
      {createElement(icon, { className: "size-4 text-primary", "aria-hidden": true })}
      {children}
    </h4>
  );
}

/** Documentación de los tres métodos de salida, con diagramas. Plegada por defecto. */
export function VpsDocs() {
  return (
    <details className="rounded-md border px-3 py-2 text-sm">
      <summary className="flex cursor-pointer items-center gap-2 font-medium select-none">
        <BookOpen className="size-4 text-primary" aria-hidden />
        Documentación: cómo funciona la salida por el VPS
      </summary>

      <div className="mt-4 grid gap-6 pb-2">
        <section className="grid gap-3">
          <Heading icon={Network}>Por qué y cómo sale una visita</Heading>
          <p className="text-muted-foreground">
            Las herramientas que tocan al objetivo (webs y capturas, «¿Sigue en línea?»,
            descubrimiento de rutas y contenido descargable) visitan sitios maliciosos. Si lo
            hicieran desde este servidor, su operador vería tu IP: sabría que lo están
            investigando y podría bloquearte o atacar tu infraestructura. Con «Salir por el VPS»
            activado, la visita sale por otra máquina.
          </p>
          <FlowDiagram
            items={OVERVIEW}
            caption="Lo común a los tres métodos: la visita solo puede salir por la puerta de salida, y el sitio ve la IP del otro extremo."
          />
          <Legend />
          <ul className="grid list-disc gap-1.5 pl-5 text-muted-foreground">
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

        <section className="grid gap-3">
          <Heading icon={Ban}>Si la salida cae</Heading>
          <FlowDiagram
            items={FAIL_CLOSED}
            caption="Si el túnel o el proxy no responden, la visita no tiene por dónde salir y la ejecución falla."
          />
          <ul className="grid list-disc gap-1.5 pl-5 text-muted-foreground">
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

        {METHOD_DOCS.map((doc) => (
          <section key={doc.key} className="grid gap-3 border-t pt-5">
            <Heading icon={doc.key === "socks5" ? Globe : doc.key === "ssh" ? KeyRound : Lock}>
              {doc.title}
            </Heading>
            <p className="text-muted-foreground">{doc.intro}</p>
            <FlowDiagram items={DIAGRAMS[doc.key]} caption={doc.caption} />
            <div className="grid gap-4 md:grid-cols-2">
              <div className="grid content-start gap-2">
                <span className="flex items-center gap-1.5 text-xs font-semibold">
                  <Eye className="size-3.5" aria-hidden /> Quién ve qué
                </span>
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
                <span className="text-xs font-semibold">Cómo prepararlo</span>
                <ol className="grid list-decimal gap-1.5 pl-5 text-xs text-muted-foreground">
                  {doc.setup.map((step, i) => (
                    <li key={i}>{step}</li>
                  ))}
                </ol>
              </div>
            </div>
          </section>
        ))}

        <section className="grid gap-3 border-t pt-5">
          <Heading icon={Server}>Comparación</Heading>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[36rem] text-left text-xs">
              <thead>
                <tr className="border-b text-muted-foreground">
                  <th className="py-1.5 pr-3 font-medium" />
                  <th className="py-1.5 pr-3 font-medium">WireGuard</th>
                  <th className="py-1.5 pr-3 font-medium">SSH</th>
                  <th className="py-1.5 font-medium">SOCKS5</th>
                </tr>
              </thead>
              <tbody>
                {COMPARISON.map((row) => (
                  <tr key={row.label} className="border-b last:border-0">
                    <th className="py-1.5 pr-3 font-medium">{row.label}</th>
                    {row.values.map((v, i) => (
                      <td key={i} className="py-1.5 pr-3">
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
            <code>169.254.0.0/16</code> (metadatos del proveedor).
          </p>
        </section>

        <section className="grid gap-3 border-t pt-5">
          <Heading icon={ShieldAlert}>Si «Probar conexión» falla</Heading>
          <p className="text-xs text-muted-foreground">
            El mensaje dice la causa. Los más habituales:
          </p>
          <dl className="grid gap-2 text-xs">
            {TROUBLESHOOTING.map(([msg, fix]) => (
              <div key={msg} className="grid gap-0.5 sm:grid-cols-[14rem_1fr] sm:gap-3">
                <dt className="font-mono">{msg}</dt>
                <dd className="text-muted-foreground">{fix}</dd>
              </div>
            ))}
          </dl>
        </section>
      </div>
    </details>
  );
}
