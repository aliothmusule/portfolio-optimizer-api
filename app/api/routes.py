"""Rutas HTTP. Solo adaptan entrada/salida; la lógica vive en services."""

from __future__ import annotations

from fastapi import APIRouter, File, Form, Query, Request, UploadFile
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.core.errors import error_body

router = APIRouter()


@router.get("/health")
def health() -> dict:
    """Liveness: el proceso está vivo."""
    return {"status": "ok"}


@router.get("/ready")
def ready(request: Request):
    """Readiness: dependencias listas (SQLite) + versión."""
    history = request.app.state.history
    db_ok = history.ping()
    body = {
        "status": "ready" if db_ok else "degraded",
        "version": settings.version,
        "dependencies": {"sqlite": "ok" if db_ok else "error"},
    }
    return JSONResponse(status_code=200 if db_ok else 503, content=body)


@router.get("/history")
def history(
    request: Request,
    limit: int = Query(
        default=settings.history_default_limit,
        ge=1,
        le=settings.history_max_limit,
    ),
) -> dict:
    """Historial reciente de optimizaciones (sin CSV crudo)."""
    items = request.app.state.history.recent(limit)
    return {"items": items, "count": len(items)}


@router.post("/optimize-portfolio")
async def optimize(
    request: Request,
    file: UploadFile = File(...),
    risk_level: float = Form(...),
    max_weight: float = Form(...),
) -> dict:
    service = request.app.state.optimization_service
    return service.optimize(
        raw_csv=await file.read(),
        risk_level=risk_level,
        max_weight=max_weight,
        request_id=request.state.request_id,
    )
