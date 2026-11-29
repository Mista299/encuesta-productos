"""Acceso a DynamoDB (boto3 incluido en el runtime de Lambda, sin dependencias).

Dos tablas, ambas en modo PAY_PER_REQUEST (cobro por peticion, sin capacidad
provisionada): coste ~0 para el volumen del proyecto.
    - tabla de votos     : PK votoId (S)
    - tabla de catalogo  : PK productoId (S)
"""

from __future__ import annotations

import logging
from typing import Any

import boto3

log = logging.getLogger("encuesta.dynamo")

_dynamo = boto3.resource("dynamodb")
_votos = None
_catalogo = None


def _tabla(nombre: str):
    """Devuelve el Table resource, cacheado por nombre."""
    global _votos, _catalogo
    cache = {"academia-olimpo-votos": "votos", "academia-olimpo-catalogo": "catalogo"}
    if nombre not in cache:
        raise ValueError(f"Tabla no soportada por este handler: {nombre}")
    if cache[nombre] == "votos":
        if _votos is None:
            _votos = _dynamo.Table(nombre)
        return _votos
    if _catalogo is None:
        _catalogo = _dynamo.Table(nombre)
    return _catalogo


def guardar_voto(tabla: str, voto: dict[str, Any]) -> None:
    """Inserta un voto (item) en la tabla."""
    _tabla(tabla).put_item(Item=voto)
    log.info("voto almacenado votoId=%s", voto["votoId"])


def listar_votos(tabla: str, limite: int = 50) -> list[dict[str, Any]]:
    """Devuelve los votos mas recientes (ordenados por fecha descendente)."""
    respuesta = _tabla(tabla).scan(Limit=limite * 4)
    votos = respuesta.get("Items", [])
    # DynamoDB devuelve los numeros como Decimal: se normalizan a int para que
    # la respuesta JSON sea homogenea con el resto de la API.
    for v in votos:
        if "puntaje" in v:
            v["puntaje"] = int(v["puntaje"])
    votos.sort(key=lambda v: v.get("fecha", ""), reverse=True)
    return votos[:limite]


def obtener_resultados(tabla: str) -> list[dict[str, Any]]:
    """Agrega los votos por producto: total, promedio y distribucion 1..5."""
    respuesta = _tabla(tabla).scan()
    agregados: dict[str, dict[str, Any]] = {}

    for voto in respuesta.get("Items", []):
        producto = voto.get("producto", "(sin producto)")
        # Se ignoran los items con un puntaje fuera de 1..5 (por ejemplo, si
        # alguien escribe directo en la tabla): antes de lanza un KeyError y
        # tumbaba todo el ranking.
        try:
            puntaje = int(voto.get("puntaje", 0))
        except (TypeError, ValueError):
            continue
        if puntaje < 1 or puntaje > 5:
            continue
        acc = agregados.setdefault(producto, {
            "producto": producto,
            "totalVotos": 0,
            "suma": 0,
            "dist": {str(n): 0 for n in range(1, 6)},
        })
        acc["totalVotos"] += 1
        acc["suma"] += puntaje
        acc["dist"][str(puntaje)] += 1

    resultados = []
    for acc in agregados.values():
        promedio = round(acc["suma"] / acc["totalVotos"], 2) if acc["totalVotos"] else 0.0
        resultados.append({
            "producto": acc["producto"],
            "totalVotos": acc["totalVotos"],
            "promedio": promedio,
            "distribucion": acc["dist"],
        })
    # Orden: mejor promedio primero; a igualdad, mas votos.
    resultados.sort(key=lambda r: (-r["promedio"], -r["totalVotos"]))
    return resultados


def listar_catalogo(tabla: str) -> list[dict[str, Any]]:
    """Devuelve el catalogo de productos cargados desde S3."""
    respuesta = _tabla(tabla).scan()
    items = respuesta.get("Items", [])
    items.sort(key=lambda i: i.get("nombre", i.get("productoId", "")))
    return items
