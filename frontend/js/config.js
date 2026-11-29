/**
 * Encuesta de Productos — configuración única del frontend.
 *
 * Este archivo es el ÚNICO lugar donde vive la URL de la API.
 * El script de despliegue (infra/scripts/deploy) sustituye la cadena
 * REEMPLAZAR por el apiId real de API Gateway:
 *
 *   export const API_BASE = "https://xhkf9qyfo7.execute-api.us-east-1.amazonaws.com";
 *   -> export const API_BASE = "https://abc123xyz.execute-api.us-east-1.amazonaws.com";
 *
 * Ningún otro archivo del frontend debe contener una URL de la API.
 */

/** Origen de la API. Sustituido en el despliegue. */
export const API_BASE = "https://xhkf9qyfo7.execute-api.us-east-1.amazonaws.com";

/** Milisegundos máximos de espera por petición antes de abortar con AbortController. */
export const API_TIMEOUT_MS = 10000;

/** Cuántos votos recientes se piden en GET /votos. */
export const LIMITE_VOTOS = 25;

/** Límites que replica el contrato de validación del backend (lambda_api/lib/validacion.py). */
export const PUNTAJE_MIN = 1;
export const PUNTAJE_MAX = 5;
export const COMENTARIO_MAX = 300;
export const PRODUCTO_MIN = 2;
export const PRODUCTO_MAX = 80;

/**
 * Catálogo de respaldo: se usa cuando GET /catalogo devuelve una lista vacía
 * o no responde, para que el formulario siga siendo utilizable.
 */
export const PRODUCTOS_EJEMPLO = [
  "Café de origen",
  "Auriculares inalámbricos",
  "Botella térmica",
  "Lámpara de escritorio",
  "Mochila urbana",
];

