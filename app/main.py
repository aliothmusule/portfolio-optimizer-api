"""API REST de optimización de portafolios.

Arquitectura por capas, mismo estándar del take-home calculadora:
  api/routes            -> HTTP, delega y responde
  services              -> casos de uso, try/except en el borde
  domain/optimizer      -> Markowitz puro, sin FastAPI
  repositories          -> SQLite ligero de auditoría
  core                  -> config, errores {"error": ...}, logs

POST /optimize-portfolio  (multipart/form-data)
  file       : CSV de retornos diarios. Header = tickers. Primera columna
               opcional de fecha. Valores decimales: 0.01 = 1% diario.
  risk_level : volatilidad anualizada máxima permitida (1.0 = 100%).
  max_weight : peso máximo por activo (0.15 = 15%).
Respuesta: {"optimal_portfolio": {"TICKER": peso, ...}}

GET /health   liveness
GET /ready    readiness (SQLite + versión)
GET /history  historial reciente de optimizaciones

Toda petición lleva X-Request-ID (se respeta el entrante o se genera)
y se loguea en JSON sin contenido del CSV.
"""

from __future__ import annotations

import time
import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.routes import router
from app.core.config import settings
from app.core.errors import DomainError, error_body
from app.core.logging import configure_logging, log_request
from app.repositories.history_repository import HistoryRepository
from app.services.optimization_service import OptimizationService


def create_app(database_path: str | None = None) -> FastAPI:
    configure_logging()
    app = FastAPI(title=settings.app_name, version=settings.version)

    history = HistoryRepository(database_path or settings.database_path)
    app.state.history = history
    app.state.optimization_service = OptimizationService(history)

    @app.middleware("http")
    async def request_id_and_logging(request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
        request.state.request_id = request_id
        started = time.perf_counter()
        try:
            response = await call_next(request)
            status = response.status_code
        except Exception:
            status = 500
            response = JSONResponse(
                status_code=500, content=error_body("Error interno del servidor.")
            )
        duration_ms = (time.perf_counter() - started) * 1000
        response.headers["X-Request-ID"] = request_id
        log_request(
            request_id=request_id,
            method=request.method,
            path=request.url.path,
            status=status,
            duration_ms=duration_ms,
        )
        return response

    @app.exception_handler(DomainError)
    async def domain_error_handler(_: Request, exc: DomainError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code, content=error_body(str(exc))
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        _: Request, exc: RequestValidationError
    ) -> JSONResponse:
        # Envelope unificado también para 422: {"error": "..."}.
        first = exc.errors()[0] if exc.errors() else {}
        field = ".".join(str(p) for p in first.get("loc", []) if p != "body")
        message = first.get("msg", "Datos de entrada inválidos.")
        detail = f"{field}: {message}" if field else message
        return JSONResponse(status_code=422, content=error_body(detail))

    @app.exception_handler(StarletteHTTPException)
    async def http_error_handler(
        _: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code, content=error_body(str(exc.detail))
        )

    @app.exception_handler(Exception)
    async def unhandled_error_handler(_: Request, __: Exception) -> JSONResponse:
        return JSONResponse(
            status_code=500, content=error_body("Error interno del servidor.")
        )

    app.include_router(router)
    return app


app = create_app()
