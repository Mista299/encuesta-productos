"""Pruebas unitarias de la validacion del payload de voto.

Codigo bajo prueba: `backend/lambda_api/lib/validacion.py` (NO se modifica).
Reglas esperadas (ARQUITECTURA.md, seccion 3):
    producto: texto obligatorio de 2 a 80 caracteres
    puntaje: entero entre 1 y 5
    comentario: opcional, hasta 300 caracteres
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timedelta

import pytest

from backend.lambda_api.lib.validacion import (
    COMENTARIO_MAX,
    PRODUCTO_MAX,
    PRODUCTO_MIN,
    ErrorValidacion,
    validar_voto,
)


def _motivo(excepcion: ErrorValidacion) -> str:
    """Extrae el mensaje de negocio de la excepcion de validacion."""
    return str(excepcion)


# ---------------------------------------------------------------------------
# Campo 'producto'
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("producto", ["", "   ", "\t\n"])
def test_producto_vacio_es_rechazado(producto: str) -> None:
    """Un producto vacio (o solo espacios) no es valido."""
    with pytest.raises(ErrorValidacion) as exc:
        validar_voto({"producto": producto, "puntaje": 3})
    assert "producto" in _motivo(exc.value)


def test_producto_ausente_es_rechazado() -> None:
    """Si no viene el campo 'producto', el error lo dice explicitamente."""
    with pytest.raises(ErrorValidacion, match="obligatorio"):
        validar_voto({"puntaje": 3})


def test_producto_demasiado_corto_es_rechazado() -> None:
    """Un producto de 1 caracter esta por debajo del minimo (2)."""
    with pytest.raises(ErrorValidacion) as exc:
        validar_voto({"producto": "a", "puntaje": 3})
    assert str(PRODUCTO_MIN) in _motivo(exc.value)
    assert str(PRODUCTO_MAX) in _motivo(exc.value)


def test_producto_demasiado_largo_es_rechazado() -> None:
    """Un producto de 81 caracteres esta por encima del maximo (80)."""
    with pytest.raises(ErrorValidacion) as exc:
        validar_voto({"producto": "x" * (PRODUCTO_MAX + 1), "puntaje": 3})
    assert str(PRODUCTO_MIN) in _motivo(exc.value)
    assert str(PRODUCTO_MAX) in _motivo(exc.value)


@pytest.mark.parametrize("largo", [PRODUCTO_MIN, PRODUCTO_MAX])
def test_producto_en_los_limites_es_aceptado(largo: int) -> None:
    """Los extremos del rango (2 y 80 caracteres) son validos."""
    voto = validar_voto({"producto": "x" * largo, "puntaje": 3})
    assert voto["producto"] == "x" * largo


def test_producto_con_espacios_sobrantes_se_recorta() -> None:
    """Los espacios que rodean al producto no cuentan ni se guardan."""
    voto = validar_voto({"producto": "   Laptop Pro   ", "puntaje": 3})
    assert voto["producto"] == "Laptop Pro"


# ---------------------------------------------------------------------------
# Campo 'puntaje'
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("puntaje", ["no-numero", "cinco", "", None, []])
def test_puntaje_no_numerico_es_rechazado(puntaje: object) -> None:
    """Un puntaje que no es numero se rechaza con 422."""
    with pytest.raises(ErrorValidacion) as exc:
        validar_voto({"producto": "Laptop", "puntaje": puntaje})
    assert "puntaje" in _motivo(exc.value)


def test_puntaje_cero_es_rechazado() -> None:
    """El 0 esta fuera del rango 1..5."""
    with pytest.raises(ErrorValidacion) as exc:
        validar_voto({"producto": "Laptop", "puntaje": 0})
    assert "1" in _motivo(exc.value) and "5" in _motivo(exc.value)


def test_puntaje_seis_es_rechazado() -> None:
    """El 6 esta fuera del rango 1..5."""
    with pytest.raises(ErrorValidacion) as exc:
        validar_voto({"producto": "Laptop", "puntaje": 6})
    assert "1" in _motivo(exc.value) and "5" in _motivo(exc.value)


def test_puntaje_decimal_es_rechazado() -> None:
    """Un puntaje decimal (5.5) no es un entero valido: deberia dar 422."""
    with pytest.raises(ErrorValidacion):
        validar_voto({"producto": "Laptop", "puntaje": 5.5})


@pytest.mark.parametrize("puntaje", [1, 5])
def test_puntaje_en_los_limites_es_aceptado(puntaje: int) -> None:
    """Los extremos del rango (1 y 5) son validos."""
    voto = validar_voto({"producto": "Laptop", "puntaje": puntaje})
    assert voto["puntaje"] == puntaje


def test_puntaje_numerico_en_texto_se_acepta() -> None:
    """El formulario envia el puntaje como texto: "4" se normaliza a 4."""
    voto = validar_voto({"producto": "Laptop", "puntaje": "4"})
    assert voto["puntaje"] == 4
    assert isinstance(voto["puntaje"], int)


def test_puntaje_ausente_es_rechazado() -> None:
    """Si no viene el campo 'puntaje', el error lo dice explicitamente."""
    with pytest.raises(ErrorValidacion):
        validar_voto({"producto": "Laptop"})


# ---------------------------------------------------------------------------
# Campo 'comentario'
# ---------------------------------------------------------------------------
def test_comentario_demasiado_largo_es_rechazado() -> None:
    """Un comentario de 301 caracteres supera el maximo de 300."""
    with pytest.raises(ErrorValidacion) as exc:
        validar_voto({"producto": "Laptop", "puntaje": 3, "comentario": "x" * (COMENTARIO_MAX + 1)})
    assert str(COMENTARIO_MAX) in _motivo(exc.value)


def test_comentario_en_el_limite_es_aceptado() -> None:
    """Un comentario de exactamente 300 caracteres es valido."""
    comentario = "x" * COMENTARIO_MAX
    voto = validar_voto({"producto": "Laptop", "puntaje": 3, "comentario": comentario})
    assert voto["comentario"] == comentario


def test_comentario_opcional_ausente_queda_vacio() -> None:
    """El comentario es opcional: si no viene, se guarda como cadena vacia."""
    voto = validar_voto({"producto": "Laptop", "puntaje": 3})
    assert voto["comentario"] == ""


# ---------------------------------------------------------------------------
# Payload completo
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("payload", [[1, 2, 3], "texto", 42, None, True])
def test_payload_que_no_es_objeto_json_es_rechazado(payload: object) -> None:
    """El cuerpo de la peticion debe ser un objeto JSON."""
    with pytest.raises(ErrorValidacion) as exc:
        validar_voto(payload)  # type: ignore[arg-type]
    assert "objeto JSON" in _motivo(exc.value)


def test_voto_valido_genera_votoid_uuid_hexadecimal() -> None:
    """El `votoId` es un UUID en hexadecimal de 32 caracteres (clave de DynamoDB)."""
    voto = validar_voto({"producto": "Laptop Pro", "puntaje": 5, "comentario": "Excelente"})
    identificador = voto["votoId"]
    assert isinstance(identificador, str)
    assert len(identificador) == 32
    assert re.fullmatch(r"[0-9a-f]{32}", identificador)
    assert uuid.UUID(identificador).hex == identificador


def test_voto_valido_genera_fecha_iso8601_con_zona_horaria() -> None:
    """La `fecha` es una marca de tiempo ISO-8601 con zona horaria (UTC)."""
    voto = validar_voto({"producto": "Laptop Pro", "puntaje": 5})
    fecha = voto["fecha"]
    assert isinstance(fecha, str)
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{2}:\d{2}", fecha)
    momento = datetime.fromisoformat(fecha)
    assert momento.tzinfo is not None
    assert momento.utcoffset() == timedelta(0)


def test_voto_valido_tiene_todos_los_campos_del_item() -> None:
    """El item devuelto tiene exactamente los campos que espera DynamoDB."""
    voto = validar_voto({"producto": "Laptop Pro", "puntaje": 5, "comentario": "Excelente"})
    assert set(voto) == {"votoId", "producto", "puntaje", "comentario", "fecha"}
    assert voto["producto"] == "Laptop Pro"
    assert voto["puntaje"] == 5
    assert voto["comentario"] == "Excelente"


def test_dos_votos_validos_tienen_identificadores_distintos() -> None:
    """Cada voto registrado recibe un identificador propio."""
    primero = validar_voto({"producto": "Laptop", "puntaje": 1})
    segundo = validar_voto({"producto": "Laptop", "puntaje": 1})
    assert primero["votoId"] != segundo["votoId"]
