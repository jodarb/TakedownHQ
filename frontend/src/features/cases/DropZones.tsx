import { useRef, useState, type DragEvent, type ReactNode } from "react";
import { Loader2, MailOpen, Paperclip } from "lucide-react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { casesApi } from "@/services/cases";
import type { ParsedEmail } from "@/types/cases";

/**
 * «Correo enviado»: arrastrar o elegir el correo ya enviado (.eml) para rellenar el caso
 * (destinatarios, asunto, texto y fecha de envío). El servidor lo lee y no lo guarda; quien lo usa
 * decide guardarlo como el correo del caso. Es distinto de anexar una evidencia: este fichero se
 * interpreta.
 */
export function EmailDropZone({
  assetId,
  text = "Arrastra aquí el correo ya enviado (.eml): rellena Para, Asunto, Texto y fecha",
  onParsed,
}: {
  assetId: string;
  text?: string;
  onParsed: (parsed: ParsedEmail, file: File) => void | Promise<void>;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [read, setRead] = useState<{ name: string; parsed: ParsedEmail } | null>(null);

  async function load(file: File | undefined) {
    if (!file) return;
    if (/\.msg$/i.test(file.name)) {
      setError(
        "Los .msg de Outlook no se leen: guarda el correo como .eml o arrástralo desde otro cliente de correo.",
      );
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const parsed = await casesApi.parseEmail(assetId, file);
      await onParsed(parsed, file);
      setRead({ name: file.name, parsed });
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid gap-1.5">
      <FileDropZone
        icon={<MailOpen className="size-4 shrink-0 text-primary" />}
        text={text}
        accept=".eml,message/rfc822"
        busy={busy}
        onFiles={(files) => void load(files[0])}
        className="border-primary/40 bg-primary/5"
      />
      {error && <p className="text-xs text-destructive">{error}</p>}
      {read && !error && <ParsedSummary name={read.name} parsed={read.parsed} />}
    </div>
  );
}

/** Zona para arrastrar ficheros, con botón «Adjuntar» para elegirlos. */
export function FileDropZone({
  icon,
  text,
  accept,
  multiple = false,
  busy = false,
  onFiles,
  className,
}: {
  icon: ReactNode;
  text: string;
  accept?: string;
  multiple?: boolean;
  busy?: boolean;
  onFiles: (files: File[]) => void;
  className?: string;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);

  function onDrop(e: DragEvent<HTMLDivElement>) {
    e.preventDefault();
    setDragging(false);
    const files = [...e.dataTransfer.files];
    if (files.length > 0) onFiles(multiple ? files : files.slice(0, 1));
  }

  return (
    <div
      onDragOver={(e) => {
        e.preventDefault();
        setDragging(true);
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={onDrop}
      className={cn(
        "relative flex flex-wrap items-center gap-2 rounded-md border border-dashed px-3 py-3 text-sm text-muted-foreground transition-colors",
        className,
        dragging && "border-primary bg-primary/10 text-foreground",
      )}
    >
      {busy ? <Loader2 className="size-4 shrink-0 animate-spin" /> : icon}
      <span className="flex-1">{text}</span>
      <Button
        type="button"
        size="sm"
        variant="outline"
        onClick={() => inputRef.current?.click()}
        disabled={busy}
      >
        <Paperclip />
        Elegir
      </Button>
      <input
        ref={inputRef}
        type="file"
        accept={accept}
        multiple={multiple}
        className="sr-only"
        tabIndex={-1}
        onChange={(e) => {
          const files = [...(e.target.files ?? [])];
          if (files.length > 0) onFiles(files);
          e.target.value = "";
        }}
      />
    </div>
  );
}

function ParsedSummary({ name, parsed }: { name: string; parsed: ParsedEmail }) {
  const filled = [
    parsed.to.length > 0 && "destinatarios",
    parsed.subject && "asunto",
    parsed.body && "texto",
    parsed.date && "fecha de envío",
  ].filter(Boolean);
  return (
    <div className="grid gap-0.5 rounded-md bg-muted/50 px-3 py-2 text-xs text-muted-foreground">
      <span>
        <span className="font-medium text-foreground">{name}</span>
        {parsed.from_address && <> · de {parsed.from_address}</>}
        {parsed.cc.length > 0 && <> · CC {parsed.cc.join(", ")}</>}
      </span>
      <span>
        {filled.length > 0
          ? `Rellenado: ${filled.join(", ")}.`
          : "El correo no tenía datos que rellenar."}{" "}
        El correo se guarda en el caso.
      </span>
    </div>
  );
}
