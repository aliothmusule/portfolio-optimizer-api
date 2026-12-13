# Portfolio Optimizer API

Práctica personal: un servicio REST en Python que, a partir de retornos
diarios históricos de varios activos, calcula los pesos de un portafolio
que maximiza el retorno esperado sin pasar un nivel de riesgo definido y
sin concentrar más de un peso máximo por activo.

## La necesidad

Quería una herramienta propia y reutilizable para responder, con datos y
no a ojo: "si tengo estos activos y este apetito de riesgo, ¿cómo reparto
el 100% entre ellos?". El proyecto se gestiona como un proyecto de
software completo, por etapas, con issues y pull requests.

## Alcance

- `POST /optimize-portfolio`: recibe CSV de retornos diarios,
  `risk_level` y `max_weight`; devuelve pesos óptimos por activo.
- Método Markowitz media-varianza con techo de volatilidad anualizada.
- Errores consistentes, logs con request-id y estados de salud.
- Historial de optimizaciones en SQLite ligero.
- Tests automatizados y despliegue con Docker.

## Etapas de gestión

1. **Análisis**: requisitos, formato de entrada/salida y criterios de aceptación.
2. **Diseño**: arquitectura por capas y decisiones técnicas.
3. **Desarrollo**: motor de optimización, API, errores, logs e historial.
4. **Pruebas**: tests automatizados de fórmulas y contrato HTTP.
5. **Despliegue**: imagen Docker y servicio público.

El detalle de cada etapa vive en los issues del repositorio y el plan en
[docs/PLAN.md](docs/PLAN.md).
