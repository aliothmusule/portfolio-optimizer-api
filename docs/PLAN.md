# Plan del proyecto

Práctica personal gestionada como proyecto de software, por etapas.

## 1. Análisis
- Necesidad: repartir un portafolio entre activos según riesgo y tope por activo.
- Entrada: CSV de retornos diarios (header = tickers, fecha opcional),
  `risk_level` (volatilidad anualizada máxima) y `max_weight`.
- Salida: JSON `{"optimal_portfolio": {ticker: peso}}`, pesos suman 1.
- Criterios: errores claros, sin ventas en corto, diversificación forzada por tope.

## 2. Diseño
- Arquitectura por capas: rutas HTTP, servicio (caso de uso), dominio
  (fórmulas puras), repositorio (persistencia), core (config/errores/logs).
- FastAPI + SciPy SLSQP; SQLite ligero para historial; Docker para despliegue.

## 3. Desarrollo
- Motor Markowitz media-varianza con shrinkage de covarianza.
- API con envelope de error consistente, logs JSON con request-id,
  estados `/health` y `/ready`, historial `/history`.

## 4. Pruebas
- Tests de fórmulas (suma, tope, volatilidad), contrato HTTP, errores,
  estados e historial.

## 5. Despliegue
- Dockerfile que respeta `$PORT`; servicio público en plataforma gratuita.
