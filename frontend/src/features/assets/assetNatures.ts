// Naturaleza del activo para la UI. Valores de AssetNature en backend/app/models/asset.py.
import type { AssetNature } from "@/types/assets";

export const ASSET_NATURE_META: Record<AssetNature, { label: string; description: string }> = {
  malicious_registration: {
    label: "Registro malicioso",
    description: "Creado para el fraude (typosquatting, suplantación…): prioriza el registrador",
  },
  compromised: {
    label: "Legítimo comprometido",
    description: "Sitio o cuenta legítimos comprometidos: prioriza el hosting",
  },
  platform_abuse: {
    label: "Abuso de un servicio",
    description:
      "Contenido en un servicio de terceros (hosting gratuito, RRSS…): prioriza el servicio",
  },
};

export const ASSET_NATURES = Object.keys(ASSET_NATURE_META) as AssetNature[];
