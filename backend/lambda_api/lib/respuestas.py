"""Constructores de respuestas HTTP para el evento de API Gateway (payload 2.0)."""

from __future__ import annotations

import json
from typing import Any

# Cabeceras minimas. El CORS lo configura la API HTTP (allowedOrigins), de modo
# que API Gateway anade las cabeceras CORS tambien a las respuestas de error;
# por eso aqui NO se repiten (evita cabeceras duplicadas).
_HEADERS = {"Content-Type": "application/json; charset=utf-8"}


def _cuerpo(datos: Any, status: int) -> dict[str, Any]:
    return {
        "statusCode": status,
        "headers": _HEADERS,
        "body": json.dumps(datos, ensure_ascii=False, default=str),
    }


def ok(datos: Any, status: int = 200) -> dict[str, Any]:
    """Respuesta exitosa."""
    return _cuerpo(datos, status)


def error(status: int, detalle: str) -> dict[str, Any]:
    """Respuesta de error con mensaje controlado (sin filtrar internals)."""
    return _cuerpo({"error": detalle, "status": status}, status)
