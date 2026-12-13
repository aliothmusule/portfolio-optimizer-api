"""Optimización media-varianza (Markowitz) con restricciones simples y defendibles.

Definiciones:
- El CSV contiene retornos diarios en decimales (0.01 = 1%).
- risk_level es la volatilidad anualizada máxima permitida
  (1.0 = 100% anual, una restricción holgada; 0.15 = 15% anual).
- Se maximiza el retorno esperado anualizado sujeto a:
    volatilidad anualizada <= risk_level
    suma de pesos = 1
    0 <= peso_i <= max_weight   (sin ventas en corto)
- Si ningún portafolio factible respeta risk_level, se devuelve el
  portafolio factible de mínima varianza (el más cercano posible al
  nivel de riesgo pedido) en lugar de fallar.
"""

from __future__ import annotations

import numpy as np
from scipy.optimize import minimize

from app.core.errors import DomainError

TRADING_DAYS = 252
SHRINKAGE = 0.10  # hacia la diagonal, para estabilizar la covarianza muestral


class OptimizationError(DomainError):
    """Error de entrada/factibilidad que la API traduce a HTTP 400."""


def _shrink_covariance(cov: np.ndarray) -> np.ndarray:
    """Shrinkage simple hacia la diagonal + regularización numérica."""
    diag = np.diag(np.diag(cov))
    shrunk = (1.0 - SHRINKAGE) * cov + SHRINKAGE * diag
    # Garantiza semidefinida positiva aun con activos casi colineales.
    shrunk = shrunk + np.eye(len(cov)) * 1e-10
    return (shrunk + shrunk.T) / 2.0


def _equal_weight_start(n: int, max_weight: float) -> np.ndarray:
    """Punto inicial factible: lo más parejo posible respetando el tope."""
    w = np.full(n, 1.0 / n)
    return _project_capped_simplex(w, max_weight)


def _project_capped_simplex(w: np.ndarray, max_weight: float) -> np.ndarray:
    """Proyecta/clipa pesos a [0, max_weight] renormalizando a suma 1."""
    w = np.clip(np.asarray(w, dtype=float), 0.0, max_weight)
    for _ in range(100):
        total = w.sum()
        if total <= 0:
            w = np.full(len(w), 1.0 / len(w))
            total = 1.0
        w = w / total
        over = w > max_weight + 1e-12
        if not over.any():
            break
        excess = (w[over] - max_weight).sum()
        w[over] = max_weight
        under = ~over
        if not under.any() or excess <= 0:
            break
        room = max_weight - w[under]
        if room.sum() <= 0:
            break
        w[under] += excess * room / room.sum()
    # Ajuste final de redondeo sobre el peso con más margen.
    diff = 1.0 - w.sum()
    if abs(diff) > 1e-12:
        idx = int(np.argmax(max_weight - w)) if diff > 0 else int(np.argmax(w))
        w[idx] = min(max_weight, max(0.0, w[idx] + diff))
    return w


def _solve(objective, jac, starts, bounds, constraints) -> np.ndarray:
    best = None
    for start in starts:
        result = minimize(
            objective,
            start,
            jac=jac,
            method="SLSQP",
            bounds=bounds,
            constraints=constraints,
            options={"maxiter": 1000, "ftol": 1e-12},
        )
        if result.success or result.fun is not None:
            if best is None or result.fun < best.fun:
                best = result
    if best is None:
        raise OptimizationError("No se pudo resolver la optimización.")
    return best.x


def optimize_portfolio(
    returns: np.ndarray, risk_level: float, max_weight: float
) -> np.ndarray:
    """Devuelve pesos óptimos para retornos diarios (filas=días, columnas=activos)."""
    returns = np.asarray(returns, dtype=float)
    if returns.ndim != 2:
        raise OptimizationError("Los retornos deben ser una matriz 2D.")
    n_obs, n_assets = returns.shape
    if n_assets < 1:
        raise OptimizationError("El CSV debe contener al menos un activo.")
    if n_obs < 2:
        raise OptimizationError("El CSV debe contener al menos 2 filas de retornos.")
    if not np.isfinite(returns).all():
        raise OptimizationError("El CSV contiene valores no numéricos o infinitos.")
    if not (0 < max_weight <= 1):
        raise OptimizationError("max_weight debe estar en el intervalo (0, 1].")
    if risk_level <= 0:
        raise OptimizationError("risk_level debe ser mayor que 0.")
    if max_weight * n_assets < 1.0 - 1e-12:
        raise OptimizationError(
            f"max_weight={max_weight} con {n_assets} activos no alcanza para "
            f"invertir el 100% (máximo alcanzable: {max_weight * n_assets:.4f}). "
            "Sube max_weight o agrega activos."
        )
    if n_assets == 1:
        return np.array([1.0])

    mu = returns.mean(axis=0) * TRADING_DAYS
    cov = np.cov(returns, rowvar=False, ddof=1) * TRADING_DAYS
    cov = _shrink_covariance(np.atleast_2d(cov))

    bounds = [(0.0, max_weight)] * n_assets
    sum_constraint = {
        "type": "eq",
        "fun": lambda w: np.sum(w) - 1.0,
        "jac": lambda w: np.ones_like(w),
    }
    equal = _equal_weight_start(n_assets, max_weight)

    # 1) Portafolio de mínima varianza factible.
    min_var_w = _solve(
        objective=lambda w: float(w @ cov @ w),
        jac=lambda w: 2.0 * cov @ w,
        starts=[equal],
        bounds=bounds,
        constraints=[sum_constraint],
    )
    min_var_w = _project_capped_simplex(min_var_w, max_weight)
    min_vol = float(np.sqrt(max(min_var_w @ cov @ min_var_w, 0.0)))

    # 2) Si el riesgo pedido es inalcanzable, el de mínima varianza es la
    #    respuesta más cercana y honesta.
    if min_vol > risk_level + 1e-10:
        return min_var_w

    # 3) Maximizar retorno esperado sujeto a volatilidad <= risk_level.
    #    Penalización cuadrática diminuta solo como desempate numérico.
    greedy = np.zeros(n_assets)
    remaining = 1.0
    for idx in np.argsort(-mu):
        take = min(max_weight, remaining)
        greedy[idx] = take
        remaining -= take
        if remaining <= 1e-12:
            break

    vol_constraint = {
        "type": "ineq",
        "fun": lambda w: risk_level**2 - float(w @ cov @ w),
        "jac": lambda w: -2.0 * cov @ w,
    }
    starts = [min_var_w, equal]
    if float(np.sqrt(max(greedy @ cov @ greedy, 0.0))) <= risk_level:
        starts.append(greedy)

    w = _solve(
        objective=lambda w: float(-mu @ w + 1e-8 * (w @ cov @ w)),
        jac=lambda w: -mu + 2e-8 * cov @ w,
        starts=starts,
        bounds=bounds,
        constraints=[sum_constraint, vol_constraint],
    )
    w = _project_capped_simplex(w, max_weight)

    # Si la proyección final violara el riesgo, se prefiere mínima varianza.
    if float(np.sqrt(max(w @ cov @ w, 0.0))) > risk_level + 1e-6:
        return min_var_w
    return w
