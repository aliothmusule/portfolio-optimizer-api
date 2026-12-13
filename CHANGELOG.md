# Changelog

## 1.1.0
- Arquitectura por capas: api, services, domain, repositories, core.
- Errores consistentes con envelope, logs JSON con request-id.
- Estados `/health` y `/ready`; historial SQLite ligero con `/history`.
- 13 tests automatizados en verde.

## 1.0.0
- Motor Markowitz media-varianza con techo de volatilidad anualizada.
- `POST /optimize-portfolio` con CSV de retornos diarios.
