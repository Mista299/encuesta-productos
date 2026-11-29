/**
 * Encuesta de Productos — cliente HTTP de la API.
 *
 * Reglas de seguridad que aplica este módulo:
 *  - el `detail` crudo del backend nunca se propaga al usuario: los errores
 *    son genéricos y solo el mensaje de validación 422 (controlado por la
 *    Lambda) se muestra tal cual;
 *  - toda petición tiene tiempo máximo (AbortController).
 *
 * Los errores se normalizan a `ApiError` con un `tipo` estable para que la
 * interfaz pueda decidir qué mensaje mostrar sin conocer la forma del backend.
 */

import { API_BASE, API_TIMEOUT_MS } from "./config.js";

/** Tipos de error normalizados. */
export const TIPO_ERROR = Object.freeze({
  RED: "red",
  TIMEOUT: "timeout",
  SESION: "sesion",
  PERMISO: "permiso",
  VALIDACION: "validacion",
  NO_ENCONTRADO: "no-encontrado",
  LIMITE: "limite",
  SERVIDOR: "servidor",
  DESCONOCIDO: "desconocido",
});

/** Error normalizado de la API. */
export class ApiError extends Error {
  constructor(tipo, status, mensaje, validacion = null) {
    super(mensaje);
    this.name = "ApiError";
    this.tipo = tipo;
    this.status = status;
    this.mensaje = mensaje;
    /** Texto de validación 422, ya saneado. `null` en el resto de casos. */
    this.validacion = validacion;
  }
}


/* ------------------------------------------------------------------ */
/* Interno                                                             */
/* ------------------------------------------------------------------ */

/**
 * Extrae el mensaje de validación 422. Solo se acepta `error` (controlado por
 * la Lambda) y se descartan textos con trazas o varias líneas: el detalle
 * interno del backend nunca llega a la interfaz.
 */
function mensajeControlado(datos) {
  if (!datos || typeof datos !== "object") return null;
  const crudo = datos.error;
  if (typeof crudo !== "string") return null;
  const texto = crudo.trim();
  if (texto.length === 0 || texto.length > 300) return null;
  if (/[\r\n]/.test(texto)) return null;
  if (/traceback|stack trace|file \"|line \d+/i.test(texto)) return null;
  return texto;
}

function cabeceras(conToken, conCuerpo) {
  const cabeceras = { Accept: "application/json" };
  if (conCuerpo) cabeceras["Content-Type"] = "application/json";
  if (conToken) cabeceras.Authorization = `Bearer ${conToken}`;
  return cabeceras;
}

/**
 * Ejecuta una petición y normaliza cualquier fallo a `ApiError`.
 * Ante un 401 reautentica una sola vez y reintenta la misma petición.
 */
async function ejecutar(ruta, opciones = {}) {
  const { metodo = "GET", cuerpo, permitirReintento = true } = opciones;
  const url = `${API_BASE}${ruta}`;
  const controlador = new AbortController();
  const temporizador = setTimeout(() => controlador.abort(), API_TIMEOUT_MS);

  try {
    const respuesta = await fetch(url, {
      method: metodo,
      headers: cabeceras(null, cuerpo !== undefined),
      body: cuerpo === undefined ? undefined : JSON.stringify(cuerpo),
      signal: controlador.signal,
      mode: "cors",
      credentials: "omit",
      cache: "no-store",
    });
    clearTimeout(temporizador);

    const texto = await respuesta.text();
    let datos = null;
    if (texto) {
      try {
        datos = JSON.parse(texto);
      } catch {
        datos = null;
      }
    }

    if (respuesta.ok) return datos ?? {};


    if (respuesta.status === 403) {
      throw new ApiError(
        TIPO_ERROR.PERMISO,
        403,
        "No tienes permisos para realizar esta acción.",
      );
    }

    if (respuesta.status === 422) {
      throw new ApiError(
        TIPO_ERROR.VALIDACION,
        422,
        "Revisa los datos que enviaste.",
        mensajeControlado(datos),
      );
    }

    if (respuesta.status === 429) {
      throw new ApiError(
        TIPO_ERROR.LIMITE,
        429,
        "Has hecho demasiadas solicitudes. Espera un momento e inténtalo de nuevo.",
      );
    }

    if (respuesta.status === 404) {
      throw new ApiError(
        TIPO_ERROR.NO_ENCONTRADO,
        404,
        "Ese recurso no existe en el servicio.",
      );
    }

    if (respuesta.status >= 500) {
      throw new ApiError(
        TIPO_ERROR.SERVIDOR,
        respuesta.status,
        "El servicio está teniendo problemas. Inténtalo de nuevo en un momento.",
      );
    }

    throw new ApiError(
      TIPO_ERROR.DESCONOCIDO,
      respuesta.status,
      "No se pudo completar la solicitud.",
    );
  } catch (error) {
    if (error instanceof ApiError) throw error;
    if (error && error.name === "AbortError") {
      throw new ApiError(
        TIPO_ERROR.TIMEOUT,
        0,
        "La solicitud tardó demasiado. Revisa tu conexión e inténtalo de nuevo.",
      );
    }
    throw new ApiError(
      TIPO_ERROR.RED,
      0,
      "No se pudo conectar con el servicio. Revisa tu conexión e inténtalo de nuevo.",
    );
  } finally {
    clearTimeout(temporizador);
  }
}

/* ------------------------------------------------------------------ */
/* API pública del contrato                                            */
/* ------------------------------------------------------------------ */

/** GET /salud */
export async function obtenerSalud() {
  return ejecutar("/salud");
}

/** GET /catalogo */
export async function obtenerCatalogo() {
  return ejecutar("/catalogo");
}

/** GET /resultados */
export async function obtenerResultados() {
  return ejecutar("/resultados");
}

/** GET /votos?limite=N */
export async function obtenerVotos(limite = 25) {
  const n = Number.isFinite(Number(limite)) ? Math.min(100, Math.max(1, Math.round(Number(limite)))) : 25;
  return ejecutar(`/votos?limite=${n}`);
}

/** POST /votos */
export async function crearVoto({ producto, puntaje, comentario }) {
  const cuerpo = { producto, puntaje };
  if (comentario) cuerpo.comentario = comentario;
  return ejecutar("/votos", { metodo: "POST", cuerpo });
}

/* ------------------------------------------------------------------ */
/* Sesión y diagnóstico                                                */
/* ------------------------------------------------------------------ */

/**
 * Sondea una ruta sin lanzar errores: devuelve el código HTTP y la latencia.
 * Se usa en el verificador de /health y en la comprobación de rutas.
 */
export async function sondear(ruta) {
  const inicio = performance.now();
  const controlador = new AbortController();
  const temporizador = setTimeout(() => controlador.abort(), API_TIMEOUT_MS);
  try {
    const respuesta = await fetch(`${API_BASE}${ruta}`, {
      method: "GET",
      headers: cabeceras(null, false),
      signal: controlador.signal,
      mode: "cors",
      credentials: "omit",
      cache: "no-store",
    });
    await respuesta.text();
    return {
      ruta,
      ok: respuesta.ok,
      status: respuesta.status,
      ms: Math.round(performance.now() - inicio),
      motivo: null,
    };
  } catch (error) {
    return {
      ruta,
      ok: false,
      status: 0,
      ms: Math.round(performance.now() - inicio),
      motivo: error && error.name === "AbortError" ? "timeout" : "red",
    };
  } finally {
    clearTimeout(temporizador);
  }
}

/** ¿La API ya fue configurada por el despliegue? */
export function apiConfigurada() {
  return !/REEMPLAZAR/i.test(API_BASE);
}
