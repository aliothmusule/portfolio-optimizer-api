"""Errores de dominio con envelope consistente {"error": "..."}.

Mismo criterio que un take-home bien cerrado: el cliente siempre recibe
la misma forma de error, sin stack traces ni detalles internos.
"""

from __future__ import annotations


class DomainError(ValueError):
    """Error de negocio/validación que la API traduce a HTTP 400."""

    status_code = 400


def error_body(message: str) -> dict:
    return {"error": message}
