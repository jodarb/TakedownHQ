"""Utilidades de nombres de dominio compartidas por las herramientas y los servicios."""

# Segundos niveles habituales bajo ccTLD (ejemplo.co.uk, ejemplo.com.br…).
_COMMON_SLDS = {"co", "com", "net", "org", "gov", "gob", "edu", "ac", "nom"}


def registrable_domain(host: str) -> str:
    """Aproximación al dominio registrado de un host, sin lista de sufijos públicos."""
    labels = host.lower().rstrip(".").split(".")
    if len(labels) >= 3 and len(labels[-1]) == 2 and labels[-2] in _COMMON_SLDS:
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])
