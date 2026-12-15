import type { VpsProtocol } from "@/types/vps";

/** Explicación de cada método de salida, para elegirlo en Configuración → VPS de salida. */
export interface VpsMethod {
  protocol: VpsProtocol;
  label: string;
  /** Qué es, en una línea. */
  summary: string;
  /** Cómo funciona. */
  how: string;
  pros: string[];
  cons: string[];
}

export const VPS_METHODS: [VpsMethod, ...VpsMethod[]] = [
  {
    protocol: "wireguard",
    label: "WireGuard",
    summary: "Túnel VPN a tu VPS",
    how: "Un túnel VPN cifrado entre este servidor y tu VPS. Se configura pegando el fichero de cliente de WireGuard.",
    pros: [
      "Todo el tráfico va cifrado hasta el VPS.",
      "El más rápido y estable cuando hay mucho tráfico.",
    ],
    cons: [
      "Hay que instalar y configurar WireGuard en el VPS.",
      "Este servidor necesita /dev/net/tun.",
    ],
  },
  {
    protocol: "ssh",
    label: "SSH",
    summary: "Túnel SSH a tu VPS",
    how: "La app entra por SSH en tu VPS con una clave y reenvía el tráfico por esa conexión, como hace «ssh -D».",
    pros: [
      "No hay que instalar nada en el VPS: basta con un usuario que entre con clave.",
      "Todo el tráfico va cifrado hasta el VPS.",
      "Solo se conecta si el servidor presenta la clave que indicas.",
    ],
    cons: [
      "Más lento con mucho tráfico: todo va por una sola conexión.",
      "El VPS debe permitir el reenvío de puertos (AllowTcpForwarding, activo por defecto).",
      "Conviene un usuario dedicado que no pueda hacer nada más.",
    ],
  },
  {
    protocol: "socks5",
    label: "SOCKS5",
    summary: "Proxy SOCKS5, tuyo o de un proveedor",
    how: "La app reenvía el tráfico a un servidor proxy SOCKS5: uno tuyo o el de un proveedor de proxies.",
    pros: [
      "Sirve con proveedores de proxies, también residenciales, sin tener un VPS.",
      "Lo más fácil de configurar: host, puerto y, si hace falta, usuario y contraseña.",
    ],
    cons: [
      "Sin cifrado entre este servidor y el proxy: el usuario y la contraseña viajan en claro, y quien esté en medio (p. ej. tu proveedor de hosting) ve qué dominios visitas y el contenido de las webs sin HTTPS.",
      "El proveedor del proxy ve todo el tráfico.",
    ],
  },
];

export function vpsMethod(protocol: VpsProtocol | null): VpsMethod {
  return VPS_METHODS.find((m) => m.protocol === protocol) ?? VPS_METHODS[0];
}
