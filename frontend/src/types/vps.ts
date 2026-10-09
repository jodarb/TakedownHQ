// Contratos del VPS de salida. Mantener sincronizado con backend/app/schemas/vps.py.

/** schemas/vps.py → VpsRead. Nunca lleva la clave privada ni la precompartida. */
export interface VpsRead {
  configured: boolean;
  name: string | null;
  /** Hoy solo "wireguard". */
  protocol: string | null;
  /** host:puerto del VPS. */
  endpoint: string | null;
  addresses: string[];
  /** Clave pública del servidor (no es secreta). */
  public_key: string | null;
  preshared_key: boolean;
  updated_at: string | null;
}

/** schemas/vps.py → VpsUpdate */
export interface VpsUpdate {
  name: string;
  /** Fichero de wg-quick completo ([Interface] + [Peer]). */
  config: string;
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
