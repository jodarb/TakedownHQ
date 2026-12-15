// Contratos del VPS de salida. Mantener sincronizado con backend/app/schemas/vps.py.

/** Método de salida: túnel WireGuard, túnel SSH o proxy SOCKS5. */
export type VpsProtocol = "wireguard" | "ssh" | "socks5";

/** schemas/vps.py → VpsRead. Nunca lleva claves privadas, la precompartida ni contraseñas. */
export interface VpsRead {
  configured: boolean;
  name: string | null;
  protocol: VpsProtocol | null;
  /** host:puerto del VPS (WireGuard, SSH) o del proxy (SOCKS5). */
  endpoint: string | null;
  /** WireGuard: direcciones del túnel. */
  addresses: string[];
  /** WireGuard: clave pública del servidor (no es secreta). */
  public_key: string | null;
  preshared_key: boolean;
  /** SSH y SOCKS5: usuario (en SOCKS5, nulo si no hay autenticación). */
  username: string | null;
  /** SSH: clave pública del cliente, la que va en authorized_keys del VPS. */
  client_public_key: string | null;
  client_key_fingerprint: string | null;
  /** SSH: huellas de las claves del servidor aceptadas. */
  host_key_fingerprints: string[];
  /** SOCKS5: si lleva usuario y contraseña. */
  auth: boolean;
  updated_at: string | null;
}

/** schemas/vps.py → VpsUpdate. Cada método usa sus campos. */
export interface VpsUpdate {
  name: string;
  protocol: VpsProtocol;
  /** WireGuard: fichero de wg-quick completo ([Interface] + [Peer]). */
  config?: string;
  /** SSH y SOCKS5. */
  host?: string;
  port?: number | null;
  username?: string | null;
  /** SOCKS5. */
  password?: string | null;
  /** SSH: clave privada del cliente (sin frase de paso). */
  private_key?: string;
  /** SSH: claves públicas del servidor (ssh-keyscan o /etc/ssh/ssh_host_*_key.pub). */
  host_key?: string;
}

/** schemas/vps.py → VpsCheckRead: ¿saldrían ahora por el VPS las herramientas que lo usan? */
export interface VpsCheck {
  configured: boolean;
  available: boolean;
  detail: string | null;
}

/** schemas/vps.py → VpsTestRead */
export interface VpsTest {
  ok: boolean;
  ip: string | null;
  detail: string | null;
}
