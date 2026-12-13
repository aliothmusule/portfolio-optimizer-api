"""Servicio de aplicación: parsea el CSV, optimiza y audita.

La ruta HTTP solo delega aquí; el dominio (Markowitz) no conoce
FastAPI y el repositorio no conoce HTTP. Try/except en el borde:
todo error de negocio sale como DomainError y queda en el historial.
"""

from __future__ import annotations

import io
import time

import numpy as np
import pandas as pd

from app.core.errors import DomainError
from app.domain.optimizer import OptimizationError, optimize_portfolio
from app.repositories.history_repository import HistoryRepository

DATE_HEADERS = {"", "date", "fecha", "unnamed: 0", "index"}


def parse_returns_csv(raw: bytes) -> tuple[list[str], np.ndarray]:
    if not raw.strip():
        raise DomainError("El archivo CSV está vacío.")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")
    try:
        frame = pd.read_csv(io.StringIO(text))
    except Exception as exc:  # CSV malformado: error controlado, sin stack
        raise DomainError("CSV inválido: no se pudo leer el archivo.") from exc

    if frame.shape[1] == 0 or frame.shape[0] == 0:
        raise DomainError("El CSV no tiene datos.")

    # Primera columna de fecha opcional: por header o porque no es numérica.
    first = str(frame.columns[0]).strip().lower()
    first_numeric = pd.to_numeric(frame.iloc[:, 0], errors="coerce")
    if first in DATE_HEADERS or first_numeric.isna().all():
        frame = frame.iloc[:, 1:]

    if frame.shape[1] == 0:
        raise DomainError("El CSV no contiene columnas de activos.")

    tickers = [str(c).strip() for c in frame.columns]
    if any(not t for t in tickers) or len(set(tickers)) != len(tickers):
        raise DomainError("Los tickers del header deben ser no vacíos y únicos.")

    numeric = frame.apply(pd.to_numeric, errors="coerce")
    # Filas con cualquier NaN se descartan (días incompletos entre activos).
    numeric = numeric.dropna(axis=0, how="any")
    if numeric.shape[0] < 2:
        raise DomainError(
            "Se necesitan al menos 2 filas completas de retornos numéricos."
        )
    return tickers, numeric.to_numpy(dtype=float)


class OptimizationService:
    def __init__(self, history: HistoryRepository) -> None:
        self._history = history

    def optimize(
        self,
        *,
        raw_csv: bytes,
        risk_level: float,
        max_weight: float,
        request_id: str,
    ) -> dict:
        started = time.perf_counter()
        tickers: list[str] = []
        try:
            tickers, returns = parse_returns_csv(raw_csv)
            weights = optimize_portfolio(returns, risk_level, max_weight)
            portfolio = {
                ticker: round(float(weight), 10)
                for ticker, weight in zip(tickers, weights)
            }
        except (DomainError, OptimizationError) as exc:
            self._record(
                request_id, tickers, risk_level, max_weight,
                None, started, "error", str(exc),
            )
            raise DomainError(str(exc)) from exc
        except Exception as exc:  # borde: nunca filtrar stack traces
            self._record(
                request_id, tickers, risk_level, max_weight,
                None, started, "error", "Error interno de optimización.",
            )
            raise DomainError("Error interno de optimización.") from exc

        self._record(
            request_id, tickers, risk_level, max_weight,
            portfolio, started, "success", None,
        )
        # Formato de éxito exacto.
        return {"optimal_portfolio": portfolio}

    def _record(self, request_id, tickers, risk_level, max_weight,
                weights, started, status, error) -> None:
        try:
            self._history.record(
                request_id=request_id,
                tickers=tickers,
                risk_level=risk_level,
                max_weight=max_weight,
                weights=weights,
                duration_ms=(time.perf_counter() - started) * 1000,
                status=status,
                error=error,
            )
        except Exception:
            # La auditoría nunca debe tumbar la respuesta al cliente.
            pass
