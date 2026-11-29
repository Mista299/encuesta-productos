"""
Encuesta de productos — API serverless (AWS Lambda + API Gateway HTTP API).

Expone el flujo funcional exigido por el PDF:
    formulario (frontend en S3) -> API Gateway -> Lambda -> DynamoDB -> respuesta

Stack minimo: Python 3.12 + boto3 (incluido en el runtime de Lambda).
No hay dependencias externas, por lo que el artefacto de despliegue es un ZIP
de unos pocos KB: sin capas, sin `pip install`, sin build step.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any

from .lib.dynamo import listar_catalogo, listar_votos, guardar_voto, obtener_resultados
from .lib.metricas import voto_fallido, voto_registrado
from .lib.respuestas import error, ok
from .lib.validacion import ErrorValidacion, validar_voto

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("encuesta.api")

VERSION = "1.0.0"
SERVICIO = "encuesta-productos-api"

# Tablas se leen del entorno para poder cambiar de stack sin tocar el codigo.
TABLA_VOTOS = os.getenv("TABLA_VOTOS", "academia-olimpo-votos")
TABLA_CATALOGO = os.getenv("TABLA_CATALOGO", "academia-olimpo-catalogo")


def _datos(event: dict[str, Any]) -> dict[str, Any]:
    """Extrae el cuerpo JSON de un evento de API Gateway (payload format 2.0)."""
    crudo = event.get("body") or "{}"
    if isinstance(crudo, str):
        try:
            return json.loads(crudo)
        except json.JSONDecodeError:
            raise ErrorValidacion("El cuerpo de la peticion no es JSON valido.")
    return crudo


def lambda_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """Punto de entrada invocado por API Gateway (HTTP API, payload 2.0)."""
    ctx = event.get("requestContext", {}).get("http", {})
    metodo = (ctx.get("method") or "GET").upper()
    ruta = ctx.get("path") or "/"

    # El log NO contiene datos personales: solo metodo, ruta y correlacion.
    log.info("request method=%s path=%s requestId=%s", metodo, ruta, ctx.get("requestId", "-"))

    try:
        if metodo == "POST" and ruta == "/votos":
            return _crear_voto(_datos(event))

        if metodo == "GET" and ruta == "/votos":
            # API Gateway puede enviar queryStringParameters: null.
            params = event.get("queryStringParameters") or {}
            try:
                limite = int(params.get("limite", 50) or 50)
            except (TypeError, ValueError):
                raise ErrorValidacion("El parametro 'limite' debe ser un numero entero.") from None
            return ok({"votos": listar_votos(TABLA_VOTOS, min(max(limite, 1), 100))})

        if metodo == "GET" and ruta == "/resultados":
            return ok({"resultados": obtener_resultados(TABLA_VOTOS)})

        if metodo == "GET" and ruta == "/catalogo":
            return ok({"catalogo": listar_catalogo(TABLA_CATALOGO)})

        if metodo == "GET" and ruta == "/salud":
            return ok({"status": "ok", "servicio": SERVICIO, "version": VERSION})

        return error(404, f"Ruta no encontrada: {metodo} {ruta}")

    except ErrorValidacion as exc:
        log.warning("validacion fallida path=%s motivo=%s", ruta, exc.motivo)
        voto_fallido(exc.motivo)
        return error(422, exc.motivo)
    except Exception as exc:  # pragma: no cover - red de seguridad
        # No se filtra el detalle interno al cliente: solo al log (V-05).
        log.exception("error no controlado path=%s", ruta)
        return error(500, "Error interno. Intente nuevamente.")


def _crear_voto(datos: dict[str, Any]) -> dict[str, Any]:
    """Valida y persiste un voto; devuelve el identificador del voto creado."""
    voto = validar_voto(datos)
    guardar_voto(TABLA_VOTOS, voto)
    voto_registrado(voto["puntaje"])
    log.info("voto registrado votoId=%s producto=%s", voto["votoId"], voto["producto"])
    return ok(
        {
            "votoId": voto["votoId"],
            "producto": voto["producto"],
            "puntaje": voto["puntaje"],
            "mensaje": "Voto registrado correctamente.",
        },
        status=201,
    )
