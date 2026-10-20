import { useContext, useState } from "react";
import { ChevronDown } from "lucide-react";

import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuLabel,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import type { AssetRead, AssetStatus } from "@/types/assets";

import { useCan } from "../auth/authContext";
import { DirectEgressContext } from "../tools/directEgress";

import { AssetStatusBadge } from "./AssetStatusBadge";
import { ASSET_STATUSES, ASSET_STATUS_META } from "./assetStatuses";

interface AssetStatusMenuProps {
  asset: AssetRead;
  onChanged: () => void;
}

/** Badge de estado que abre un menú para cambiarlo rápido (sin nota). Sin permiso para editar
 *  activos, solo el badge. */
export function AssetStatusMenu({ asset, onChanged }: AssetStatusMenuProps) {
  const [busy, setBusy] = useState(false);
  const egress = useContext(DirectEgressContext);
  const canWrite = useCan("asset.write");

  async function onSelect(status: AssetStatus) {
    if (status === asset.status) return;
    setBusy(true);
    try {
      if (await egress.changeStatus(asset, { status, note: null })) onChanged();
    } catch (err) {
      window.alert(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  if (!canWrite) return <AssetStatusBadge status={asset.status} />;

  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        disabled={busy}
        className="flex w-fit items-center gap-0.5 rounded-full outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-50"
        aria-label={`Estado: ${ASSET_STATUS_META[asset.status].label}. Cambiar estado`}
      >
        <AssetStatusBadge status={asset.status} />
        <ChevronDown className="size-3 text-muted-foreground opacity-0 group-hover:opacity-100" />
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="w-64">
        <DropdownMenuLabel className="text-xs text-muted-foreground">Cambiar estado</DropdownMenuLabel>
        <DropdownMenuSeparator />
        <DropdownMenuRadioGroup
          value={asset.status}
          onValueChange={(v) => void onSelect(v as AssetStatus)}
        >
          {ASSET_STATUSES.map((s) => (
            <DropdownMenuRadioItem key={s} value={s} className="flex-col items-start gap-0">
              <span>{ASSET_STATUS_META[s].label}</span>
              <span className="text-xs text-muted-foreground">
                {ASSET_STATUS_META[s].description}
              </span>
            </DropdownMenuRadioItem>
          ))}
        </DropdownMenuRadioGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
