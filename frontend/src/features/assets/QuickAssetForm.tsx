import { useContext, useId, useState, type FormEvent } from "react";
import { Loader2, Plus } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import type { AssetRead, AssetType } from "@/types/assets";
import type { ClientRead } from "@/types/clients";

import { useAuth } from "../auth/authContext";
import { DirectEgressContext } from "../tools/directEgress";

import { ASSET_TYPES, ASSET_TYPE_META } from "./assetTypes";

interface QuickAssetFormProps {
  clients: ClientRead[] | null;
  /** Cliente seleccionado en la barra lateral: el activo se le asigna. `null` = sin cliente. */
  clientId: string | null;
  onCreated: (asset: AssetRead) => void;
}

/**
 * Alta rápida de un activo desde la barra lateral: solo tipo y valor. El resto (estado inicial
 * «Detectado», naturaleza, notas…) se completa en el detalle o con el alta completa de la lista.
 */
export function QuickAssetForm({ clients, clientId, onCreated }: QuickAssetFormProps) {
  const id = useId();
  const [type, setType] = useState<AssetType>("domain");
  const [value, setValue] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const egress = useContext(DirectEgressContext);
  const client = clientId ? clients?.find((c) => c.id === clientId) : undefined;
  // Sin acceso a los activos sin cliente, hay que elegir uno antes.
  const { seesUnassigned } = useAuth();
  const blocked = !client && !seesUnassigned;

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const trimmed = value.trim();
    if (!trimmed) return;
    setSubmitting(true);
    setError(null);
    try {
      const asset = await egress.createAsset({
        type,
        value: trimmed,
        platform: null,
        client_id: client?.id ?? null,
        notes: null,
        status: "detected",
        detected_at: null,
        whois_created_at: null,
        registrar: null,
        nature: null,
      });
      if (!asset) return;
      setValue("");
      onCreated(asset);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <form onSubmit={onSubmit} className="grid gap-2 border-b p-3">
      <h2 className="text-sm font-medium">Añadir activo</h2>
      <Select value={type} onValueChange={(v) => setType(v as AssetType)}>
        <SelectTrigger id={`${id}-type`} className="w-full" aria-label="Tipo de activo">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {ASSET_TYPES.map((t) => {
            const Icon = ASSET_TYPE_META[t].icon;
            return (
              <SelectItem key={t} value={t}>
                <Icon /> {ASSET_TYPE_META[t].label}
              </SelectItem>
            );
          })}
        </SelectContent>
      </Select>
      <div className="flex gap-2">
        <Input
          value={value}
          onChange={(e) => setValue(e.target.value)}
          placeholder={ASSET_TYPE_META[type].placeholder}
          aria-label="Valor del activo"
          className="font-mono text-xs"
          autoComplete="off"
          spellCheck={false}
        />
        <Button
          type="submit"
          size="icon"
          disabled={submitting || !value.trim() || blocked}
          aria-label="Añadir activo"
        >
          {submitting ? <Loader2 className="animate-spin" /> : <Plus />}
        </Button>
      </div>
      <p className="text-xs text-muted-foreground">
        {client ? (
          <>
            Se asignará a <span className="font-medium text-foreground">{client.name}</span>.
            {/* Sin créditos solo se avisa: el activo se registra igual. */}
            {client.credits && client.credits.remaining <= 0 && (
              <span className="block text-destructive">
                No le quedan créditos: el activo se registrará igual.
              </span>
            )}
          </>
        ) : blocked ? (
          "Selecciona abajo el cliente al que se asignará."
        ) : (
          "Sin cliente: selecciona uno abajo para asignárselo."
        )}
      </p>
      {error && <p className="text-xs text-destructive">{error}</p>}
    </form>
  );
}
