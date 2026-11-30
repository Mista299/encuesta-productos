# Documentación del proyecto

Índice de toda la documentación, agrupada por tema. Las carpetas van numeradas
para que se entienda de un vistazo qué es qué.

| Carpeta | Qué hay dentro |
|---|---|
| [`02-arquitectura/`](02-arquitectura/) | Los dos diagramas (`.drawio` editables + PNG/SVG) y el índice de los diagramas |
| [`04-implementacion/`](04-implementacion/) | Referencia de la API, variables de entorno y guía de pruebas |
| [`07-aws/`](07-aws/) | Instalación, despliegue, configuración y monitoreo en AWS |
| [`09-seguridad/`](09-seguridad/) | Modelo de amenazas, controles y limitaciones honestas |
| [`10-costos/`](10-costos/) | Estimación del presupuesto mensual y pasos para el screenshot de la calculadora |
| [`11-academico/`](11-academico/) | Matriz de cumplimiento del PDF y guion del video |
| [`12-documento-tecnico/`](12-documento-tecnico/) | **El documento técnico** (entregable 1 del PDF) |

## Los documentos sueltos, en una línea

| Documento | Para qué |
|---|---|
| [Documento técnico](12-documento-tecnico/documento-tecnico.md) | El entregable 1 del PDF: qué hace la app, cómo está montada, qué servicios se eligieron y por qué, buenas prácticas, limitaciones y conclusiones |
| [Matriz de cumplimiento](11-academico/matriz-cumplimiento.md) | Requisito por requisito del PDF, con la evidencia y lo que falta |
| [**Guion del video (PDF)**](11-academico/guion-video.pdf) | El libreto: solo lo que se dice, primero Persona A y después Persona B |
| [Guion del video](11-academico/guion-video.md) | La guía completa de producción: preparación, planos, tiempos, plan B y verificación |
| [Referencia de la API](04-implementacion/endpoints.md) | Cada ruta, con ejemplos de petición y respuesta reales |
| [Variables de entorno](04-implementacion/variables-entorno.md) | Qué variable existe, para qué y cómo se fija |
| [Guía de pruebas](04-implementacion/pruebas.md) | Cómo ejecutar la suite y checklist de pruebas manuales |
| [Instalación](07-aws/instalacion.md) | Cómo levantar el proyecto en local |
| [Despliegue](07-aws/despliegue.md) | Cómo desplegar en AWS, paso a paso, y cómo deshacerlo |
| [Configuración](07-aws/configuracion.md) | Qué se puede cambiar del proyecto y cómo |
| [Monitoreo](07-aws/monitoreo.md) | Logs, métricas, alarmas y tablero: qué mirar y dónde |
| [Seguridad](09-seguridad/seguridad.md) | Qué está protegido, cómo, y qué queda fuera |
| [Estimación de costos](10-costos/estimacion-costos.md) | El presupuesto mensual, con los valores para la calculadora de AWS |
| [Diagramas](02-arquitectura/diagrama-arquitectura.md) | Los dos diagramas y su explicación |

## Dos cosas más, fuera de `docs/`

| Archivo | Qué es |
|---|---|
| [`../README.md`](../README.md) | El punto de entrada: resumen, arranque rápido y la tabla de requisitos del PDF |
| [`../ARQUITECTURA.md`](../ARQUITECTURA.md) | La especificación con los nombres reales de cada recurso de AWS y el contrato de la API |
