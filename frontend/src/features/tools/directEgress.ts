import { createContext } from "react";

import { assetsApi } from "@/services/assets";
import type { AssetCreate, AssetRead, AssetStatus, AssetStatusUpdate, AssetType } from "@/types/assets";
import type { ToolRead } from "@/types/tools";

/** Acción manual que va a tocar al objetivo saliendo por la IP del servidor. */
export interface DirectEgressRequest {
  /** Herramienta que hace la acción (p. ej. «Webs y capturas»). */
  toolName: string;
  /** A qué se va a conectar (host o URL), para el aviso. */
  target: string;
}

/**
 * Nada que toque al objetivo sale por la IP del servidor sin permiso expreso del usuario (ver
 * DirectEgressProvider):
 * - `confirm`: acción manual («Ejecutar», «Buscar rutas», «Capturar»); `true` si acepta.
 * - `createAsset` / `changeStatus`: si la acción va a lanzar herramientas automáticas que tocan al
 *   objetivo sin VPS, pregunta si lanzarlas por la IP del servidor, hacer la acción sin ellas o
 *   cancelar. Devuelven `null` si se cancela.
 * - `confirmAuto`: la misma pregunta para una acción sobre varios activos (p. ej. cambio de estado
 *   en masa); `"allow"` = con permiso, `"skip"` = sin esas herramientas (o no hacía falta).
 */
export type AutoChoice = "cancel" | "skip" | "allow";

/** Estados de cierre (schedule_service.CLOSURE_STATUSES): al pasar a ellos se pregunta si apagar
 * las periódicas en marcha del activo. */
export const CLOSURE_STATUSES: readonly AssetStatus[] = ["taken_down", "discarded"];

export interface DirectEgressApi {
  confirm: (request: DirectEgressRequest) => Promise<boolean>;
  /** Al cerrar (`status` de cierre) activos con periódicas en marcha: `true` = apagarlas. */
  confirmClosure: (target: string, status: AssetStatus, tools: string[]) => Promise<boolean>;
  confirmAuto: (types: AssetType[], trigger: AutoTrigger, target: string) => Promise<AutoChoice>;
  createAsset: (data: AssetCreate) => Promise<AssetRead | null>;
  changeStatus: (asset: AssetRead, data: AssetStatusUpdate) => Promise<AssetRead | null>;
}

/** Fuera de un proveedor no pregunta ni da permiso: el backend no lanza las herramientas que
 * saldrían por la IP del servidor. */
export const DirectEgressContext = createContext<DirectEgressApi>({
  confirm: () => Promise.resolve(true),
  confirmClosure: () => Promise.resolve(false),
  confirmAuto: () => Promise.resolve("skip"),
  createAsset: (data) => assetsApi.create(data),
  changeStatus: (asset, data) => assetsApi.changeStatus(asset.id, data),
});

/** Lo que dispara una acción: el alta de un activo o el cambio a un estado. */
export type AutoTrigger = { kind: "create" } | { kind: "status"; status: AssetStatus };

/**
 * Herramientas que la acción lanzaría solas y que tocan al objetivo saliendo por la IP del servidor
 * sin permiso propio (`config.allow_direct`): las mismas que el backend no lanza sin `allow_direct`
 * (`tool_service.auto_allowed`).
 */
export function autoDirectTools(
  tools: ToolRead[],
  assetType: AssetType,
  trigger: AutoTrigger,
): ToolRead[] {
  return tools.filter(
    (t) =>
      t.config.enabled &&
      t.supports_vps &&
      !t.config.use_vps &&
      !t.config.allow_direct &&
      t.asset_types.includes(assetType) &&
      !t.manual_only &&
      !t.manual_only_types.includes(assetType) &&
      (trigger.kind === "create"
        ? t.config.trigger_on_create
        : t.config.trigger_statuses.includes(trigger.status)),
  );
}
