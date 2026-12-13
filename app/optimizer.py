"""Compatibilidad: el optimizador vive en app.domain.optimizer."""

from app.domain.optimizer import OptimizationError, optimize_portfolio

__all__ = ["OptimizationError", "optimize_portfolio"]
