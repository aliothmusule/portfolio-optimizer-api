# Arquitectura

Práctica personal gestionada como proyecto de software por etapas.

## Capas

- `app/api/routes.py` — capa HTTP (FastAPI): valida la petición y delega.
- `app/services/optimization_service.py` — caso de uso; try/except en el borde.
- `app/domain/optimizer.py` — motor Markowitz media-varianza puro, sin FastAPI.
- `app/repositories/history_repository.py` — historial en SQLite ligero.
- `app/core/` — configuración por entorno, errores y logging con request-id.

## Decisiones

- Errores con envelope consistente, sin stack traces al cliente.
- Logs JSON por petición con `X-Request-ID`, sin contenido del CSV.
- Estados `/health` (liveness) y `/ready` (dependencias).
- SQLite de la librería estándar: suficiente para auditoría ligera;
  en despliegues gratuitos el archivo es efímero y así se documenta.
