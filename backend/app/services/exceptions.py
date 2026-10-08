class ConflictError(Exception):
    """Operación que choca con el estado actual (duplicado, dependencias…). Se traduce a 409."""
