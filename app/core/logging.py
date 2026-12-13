"""Logs estructurados JSON, una línea por petición.

Nunca se loguea el contenido del CSV ni datos del cliente: solo
request-id, método, ruta, status y duración.
"""

from __future__ import annotations

import json
import logging
import sys

logger = logging.getLogger("portfolio_optimizer")


def configure_logging() -> None:
    if logger.handlers:
        return
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False


def log_request(
    *, request_id: str, method: str, path: str, status: int, duration_ms: float
) -> None:
    logger.info(
        json.dumps(
            {
                "event": "http_request",
                "request_id": request_id,
                "method": method,
                "path": path,
                "status": status,
                "duration_ms": round(duration_ms, 2),
            }
        )
    )
