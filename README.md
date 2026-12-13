# Portfolio Optimizer API

Práctica personal: un servicio REST en Python que, a partir de retornos
diarios históricos de varios activos, calcula los pesos de un portafolio
que maximiza el retorno esperado sin pasar un nivel de riesgo definido y
sin concentrar más de un peso máximo por activo. Proyecto gestionado por
etapas (análisis, diseño, desarrollo, pruebas, despliegue) con issues y
pull requests.

## Endpoint

`POST /optimize-portfolio` con `multipart/form-data`:

| Campo | Tipo | Descripción |
|---|---|---|
| `file` | archivo CSV | Retornos diarios. Header = tickers. Primera columna opcional de fecha. Valores en decimales (`0.01` = 1% diario). |
| `risk_level` | float | Volatilidad anualizada máxima permitida (`1.0` = 100% anual, restricción holgada; `0.15` = 15% anual). |
| `max_weight` | float | Peso máximo por activo (`0.15` = 15%). |

Respuesta JSON:

```json
{"optimal_portfolio": {"AAPL": 0.15, "MSFT": 0.10, "...": 0.0}}
```

### Estados de la API

| Endpoint | Qué responde |
|---|---|
| `GET /health` | Liveness: `{"status": "ok"}` |
| `GET /ready` | Readiness: estado, versión y dependencias (`sqlite`) |
| `GET /history?limit=20` | Historial reciente de optimizaciones (auditoría, sin CSV crudo) |

### Errores, logs y request-id

Mismo estándar de diseño en toda la API: cualquier error sale con el
envelope `{"error": "..."}` — `400` para errores de negocio/validación
(CSV vacío o inválido, `risk_level`/`max_weight` fuera de rango, tope
infactible) y `422` unificado para campos faltantes o tipos inválidos.
Nunca se filtran stack traces; el try/except vive en el borde del
servicio y en los handlers globales.

Toda petición lleva header `X-Request-ID`: si el cliente lo manda se
respeta, si no se genera uno, y siempre vuelve en la respuesta. Cada
petición se loguea en JSON (request-id, método, ruta, status, duración)
sin loguear el contenido del CSV ni datos del cliente.

### Historial en SQLite ligero

Cada optimización (éxito o error) se audita en SQLite con la stdlib
`sqlite3`: timestamp UTC, request-id, tickers, `risk_level`,
`max_weight`, pesos resultado, duración y estado. No se guarda el CSV
crudo. La ruta se configura con `DATABASE_PATH` (default
`data/history.db`) y la base se crea sola. En Render free el filesystem
es efímero: el historial vive mientras viva la instancia, es auditoría
de sesión y no fuente de verdad permanente; en producción se cambiaría
el repositorio por Postgres sin tocar servicio ni dominio.

### Ejemplo

```bash
curl http://localhost:8000/health
curl http://localhost:8000/ready
curl -X POST http://localhost:8000/optimize-portfolio \
  -H "X-Request-ID: demo-1" \
  -F file=@examples/returns_example.csv \
  -F risk_level=1.0 \
  -F max_weight=0.15
curl "http://localhost:8000/history?limit=5"
# Error controlado:
curl -X POST http://localhost:8000/optimize-portfolio \
  -F file=@examples/returns_example.csv \
  -F risk_level=1.0 \
  -F max_weight=0.10
# -> 400 {"error": "max_weight=0.1 con 8 activos no alcanza ..."}
```

### Formato del CSV

```csv
date,AAPL,MSFT,GOOGL
2026-01-01,-0.024498,-0.013024,0.024430
2026-01-02,-0.010998,-0.003051,-0.002110
```

La columna de fecha es opcional (también se acepta header vacío o `fecha`).
Las filas con valores faltantes se descartan. En `examples/returns_example.csv`
hay un ejemplo con 8 activos y 60 días.

## Método: Markowitz media-varianza con restricción de volatilidad

1. **Retorno esperado** de cada activo: media de retornos diarios × 252 días.
2. **Riesgo**: matriz de covarianza muestral anualizada (× 252) con
   *shrinkage* del 10% hacia la diagonal. La covarianza muestral pura es
   inestable con pocos datos o activos correlacionados; el shrinkage reduce
   ese ruido sin cambiar la estructura general de correlaciones.
3. **Optimización** (SciPy SLSQP, con gradientes analíticos y varios puntos
   de partida): maximizar el retorno esperado anualizado sujeto a
   - volatilidad anualizada del portafolio ≤ `risk_level`,
   - suma de pesos = 1,
   - `0 ≤ peso_i ≤ max_weight` (sin ventas en corto; el tope fuerza
     diversificación).
4. **Caso infactible por riesgo**: si ni el portafolio de mínima varianza
   respeta `risk_level`, se devuelve ese portafolio de mínima varianza, que
   es lo más cercano posible al riesgo pedido, en lugar de un error.
5. **Caso infactible por tope**: si `max_weight × n_activos < 1` es
   imposible invertir el 100%, y la API responde `400` explicándolo.

### Por qué este método

Es el modelo clásico y defendible para este problema: usa exactamente la
información del CSV (retorno y co-movimiento), las restricciones pedidas se
expresan de forma natural (riesgo como techo de volatilidad, diversificación
como tope por activo) y el problema es convexo en la práctica, así que el
óptimo encontrado es confiable y reproducible. Definí `risk_level` como
volatilidad anualizada máxima porque es interpretable para un cliente
(15% anual ≈ perfil moderado) y porque un valor como 1.0
(`risk_level=1.0`) calza como techo holgado de 100%.

### Limitaciones honestas

- La media histórica es un estimador ruidoso del retorno futuro; en
  producción convendría shrinkage también sobre medias o vistas
  (Black-Litterman), y validación fuera de muestra.
- No considera costos de transacción, impuestos, liquidez ni rebalanceo.
- Asume retornos aproximadamente normales para resumir riesgo en volatilidad.
- Con muy pocas filas la covarianza es poco confiable; se recomienda ≥ 60 días.

## Correr localmente

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Con Docker:

```bash
docker build -t portfolio-optimizer .
docker run -p 8000:8000 portfolio-optimizer
```

## Tests

```bash
pip install -r requirements-dev.txt
pytest -q
```

Cubren: formato exacto de respuesta, suma de pesos = 1, respeto de
`max_weight`, volatilidad ≤ `risk_level` cuando es factible, CSV con y
sin fecha, envelope de error 400/422, health/ready, historial SQLite
(éxito y error), eco de `X-Request-ID` y el caso de riesgo inalcanzable
(mínima varianza).

## Estructura

```
app/main.py                          Factory, middleware request-id/logs, handlers de error
app/api/routes.py                    Rutas HTTP (health, ready, history, optimize)
app/services/optimization_service.py Caso de uso: parseo CSV, optimización, auditoría
app/domain/optimizer.py              Markowitz puro, sin FastAPI
app/repositories/history_repository.py SQLite ligero de historial
app/core/                            Config por env, errores, logging JSON
tests/test_api.py                    Tests automatizados
examples/                            CSV de ejemplo
Dockerfile                           Imagen lista para desplegar (respeta $PORT)
```

La arquitectura es por capas sin sobreingeniería: la ruta delega, el
servicio orquesta con try/except en el borde, el dominio calcula y el
repositorio persiste. Cambiar SQLite por Postgres o FastAPI por otro
framework no toca las fórmulas.
