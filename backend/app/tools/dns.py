"""Registros DNS del dominio (A, AAAA, CNAME, MX, NS, TXT, SOA, CAA) mediante dnspython.

Las consultas van a los resolvers públicos de `settings.dns_resolvers`, no al de la red local.
Que el dominio no resuelva (NXDOMAIN) no es un fallo: se guarda sin registros, que en un
takedown es precisamente la señal de que ha caído.
"""

from typing import Any

import dns.exception
import dns.rdatatype
import dns.resolver

from app.core.config import settings as app_settings
from app.models.asset import AssetType
from app.tools.base import AssetSnapshot, DefaultConfig, Tool, ToolError, ToolResult
from app.tools.domains import is_ip, target_host

RECORD_TYPES = ("A", "AAAA", "CNAME", "MX", "NS", "TXT", "SOA", "CAA")
LIFETIME = 10.0


def _text(rdata: Any) -> str:
    """Valor legible de un registro, sin el punto final de los nombres."""
    match rdata.rdtype:
        case dns.rdatatype.MX:
            return f"{rdata.preference} {rdata.exchange.to_text().rstrip('.')}"
        case dns.rdatatype.TXT:
            return b"".join(rdata.strings).decode("utf-8", "replace")
        case dns.rdatatype.SOA:
            return (
                f"{rdata.mname.to_text().rstrip('.')} {rdata.rname.to_text().rstrip('.')} "
                f"serial {rdata.serial}"
            )
        case dns.rdatatype.CAA:
            return f'{rdata.flags} {rdata.tag.decode()} "{rdata.value.decode()}"'
        case _:
            return rdata.to_text().rstrip(".")


class DnsTool(Tool):
    key = "dns"
    name = "Registros DNS"
    description = (
        "Consulta los registros A, AAAA, CNAME, MX, NS, TXT, SOA y CAA del dominio en resolvers "
        "públicos. Si el dominio deja de resolver, lo refleja como sin registros. En URLs, "
        "consulta el host de la URL."
    )
    asset_types = frozenset({AssetType.DOMAIN, AssetType.URL})
    writes = ("dns_records",)
    default_config = DefaultConfig(enabled=True, trigger_on_create=True)

    def run(
        self, asset: AssetSnapshot, settings: dict[str, Any], params: dict[str, Any]
    ) -> ToolResult:
        name = target_host(asset.type, asset.value)
        if not name or is_ip(name):
            return ToolResult(output={"note": "El host de la URL es una IP: DNS no aplica"})
        resolver = dns.resolver.Resolver(configure=False)
        resolver.nameservers = app_settings.dns_resolvers
        resolver.lifetime = LIFETIME

        records: dict[str, list[str]] = {}
        errors: dict[str, str] = {}
        for rtype in RECORD_TYPES:
            try:
                answer = resolver.resolve(name, rtype, raise_on_no_answer=False)
            except dns.resolver.NXDOMAIN:
                return ToolResult(
                    changes={"dns_records": {}},
                    output={
                        "status": "NXDOMAIN: el dominio no existe",
                        "resolvers": resolver.nameservers,
                    },
                )
            except dns.resolver.NoNameservers as e:
                errors[rtype] = f"SERVFAIL ({e.kwargs.get('qname', name)})"
                continue
            except dns.exception.Timeout:
                errors[rtype] = "Tiempo de espera agotado"
                continue
            # Solo registros del tipo pedido (en A/AAAA la respuesta puede incluir la cadena CNAME).
            wanted = dns.rdatatype.from_text(rtype)
            values = sorted(
                {_text(r) for rrset in answer.response.answer for r in rrset if r.rdtype == wanted}
            )
            if values:
                records[rtype] = values

        if errors and len(errors) == len(RECORD_TYPES):
            raise ToolError(f"No se pudo consultar ningún registro: {errors}")

        output: dict[str, Any] = {
            "status": "Resuelve" if records else "Sin registros",
            "resolvers": resolver.nameservers,
            **{rtype.lower(): values for rtype, values in records.items()},
        }
        if errors:
            # Tipos no consultados: se conservan sus valores anteriores en lugar de borrarlos.
            output["errors"] = [f"{t}: {msg}" for t, msg in errors.items()]
            for rtype in errors:
                if asset.dns_records and rtype in asset.dns_records:
                    records[rtype] = asset.dns_records[rtype]
        return ToolResult(changes={"dns_records": records}, output=output)
