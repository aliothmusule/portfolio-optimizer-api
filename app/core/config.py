"""Configuración por variables de entorno, sin secretos en código."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    app_name: str = "Portfolio Optimizer API"
    version: str = os.getenv("APP_VERSION", "1.1.0")
    # SQLite ligero: en Render free el filesystem es efímero; el historial
    # es auditoría de la sesión, no una fuente de verdad permanente.
    database_path: str = os.getenv("DATABASE_PATH", "data/history.db")
    history_default_limit: int = 20
    history_max_limit: int = 100


settings = Settings()
