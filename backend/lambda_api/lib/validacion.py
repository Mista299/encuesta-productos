"""Validacion de la entrada del formulario de votacion.

Reglas:
    - producto: texto obligatorio, 2..80 caracteres
    - puntaje: entero entre 1 y 5
    - comentario: opcional, hasta 300 caracteres

Los mensajes de error van pensados para mostrarse al usuario final.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

PRODUCTO_MIN = 2
PRODUCTO_MAX = 80
COMENTARIO_MAX = 300
PUNTAJE_MIN = 1
PUNTAJE_MAX = 5


class ErrorValidacion(Exception):
    """Error de negocio recuperable: se responde 422 sin stack trace."""

    def __init__(self, motivo: str) -> None:
        super().__init__(motivo)
        self.motivo = motivo


def validar_voto(datos: dict[str, Any]) -> dict[str, Any]:
    """Valida el payload de un voto y devuelve el item listo para DynamoDB."""
    if not isinstance(datos, dict):
        raise ErrorValidacion("El cuerpo de la peticion debe ser un objeto JSON.")

    producto = str(datos.get("producto", "") or "").strip()
    if not producto:
        raise ErrorValidacion("El campo 'producto' es obligatorio.")
    if len(producto) < PRODUCTO_MIN or len(producto) > PRODUCTO_MAX:
        raise ErrorValidacion(
            f"El campo 'producto' debe tener entre {PRODUCTO_MIN} y {PRODUCTO_MAX} caracteres."
        )

    puntaje_raw = datos.get("puntaje")
    # Se rechaza cualquier valor que no sea un entero exacto: 5.5 no es un
    # puntaje valido (se truncan a 5 y el dato guardado no seria el pedido).
    if isinstance(puntaje_raw, bool) or not isinstance(puntaje_raw, (int, float, str)):
        raise ErrorValidacion("El campo 'puntaje' debe ser un numero entero entre 1 y 5.")
    if isinstance(puntaje_raw, str):
        try:
            puntaje = int(puntaje_raw)
        except ValueError:
            raise ErrorValidacion("El campo 'puntaje' debe ser un numero entero entre 1 y 5.") from None
    elif isinstance(puntaje_raw, float):
        if not puntaje_raw.is_integer():
            raise ErrorValidacion("El campo 'puntaje' debe ser un numero entero entre 1 y 5.")
        puntaje = int(puntaje_raw)
    else:
        puntaje = puntaje_raw
    if puntaje < PUNTAJE_MIN or puntaje > PUNTAJE_MAX:
        raise ErrorValidacion(f"El campo 'puntaje' debe estar entre {PUNTAJE_MIN} y {PUNTAJE_MAX}.")

    comentario = str(datos.get("comentario", "") or "").strip()
    if len(comentario) > COMENTARIO_MAX:
        raise ErrorValidacion(f"El campo 'comentario' no puede superar {COMENTARIO_MAX} caracteres.")

    return {
        "votoId": uuid.uuid4().hex,
        "producto": producto,
        "puntaje": puntaje,
        "comentario": comentario,
        "fecha": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
