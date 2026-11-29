"""Pruebas del contrato HTTP de la lambda de la API.

Codigo bajo prueba: `backend/lambda_api/handler.py` (NO se modifica).
Se recorre cada ruta del contrato de ARQUITECTURA.md (seccion 3) con el evento
real de API Gateway HTTP API (payload format 2.0) y con DynamoDB simulado en
memoria: sin red, sin AWS y sin credenciales.
"""

from __future__ import annotations

import json
import logging
import uuid
from typing import Any

import pytest

from backend.lambda_api.handler import lambda_handler
from backend.lambda_api.lib import dynamo

try:  # El backend publica metricas propias en CloudWatch (opcional).
    from backend.lambda_api.lib import metricas
except ImportError:  # pragma: no cover - backend sin modulo de metricas
    metricas = None  # type: ignore[assignment]


def _cuerpo(respuesta: dict[str, Any]) -> dict[str, Any]:
    """Extrae el JSON del `body` de la respuesta de la lambda."""
    return json.loads(respuesta["body"])


def _voto(producto: str, puntaje: int, fecha: str, voto_id: str | None = None) -> dict[str, Any]:
    """Construye un voto almacenado, tal y como queda en DynamoDB."""
    return {
        "votoId": voto_id or uuid.uuid4().hex,
        "producto": producto,
        "puntaje": puntaje,
        "comentario": "",
        "fecha": fecha,
    }


# ---------------------------------------------------------------------------
# POST /votos
# ---------------------------------------------------------------------------
def test_post_votos_responde_201_con_el_cuerpo_del_contrato(
    evento_post: dict[str, Any], tabla_votos_fake
) -> None:
    """Un voto valido se responde 201 con {votoId, producto, puntaje, mensaje}."""
    respuesta = lambda_handler(evento_post, None)

    assert respuesta["statusCode"] == 201
    assert respuesta["headers"]["Content-Type"] == "application/json; charset=utf-8"

    cuerpo = _cuerpo(respuesta)
    assert set(cuerpo) == {"votoId", "producto", "puntaje", "mensaje"}
    assert cuerpo["producto"] == "Laptop Pro"
    assert cuerpo["puntaje"] == 5
    assert cuerpo["mensaje"] == "Voto registrado correctamente."
    assert len(cuerpo["votoId"]) == 32
    assert uuid.UUID(cuerpo["votoId"]).hex == cuerpo["votoId"]


def test_post_votos_persiste_el_voto_en_dynamodb(
    evento_post: dict[str, Any], tabla_votos_fake
) -> None:
    """El voto validado se guarda con todos sus campos en la tabla de votos."""
    lambda_handler(evento_post, None)

    assert len(tabla_votos_fake.escritos) == 1
    guardado = tabla_votos_fake.escritos[0]
    assert set(guardado) == {"votoId", "producto", "puntaje", "comentario", "fecha"}
    assert guardado["producto"] == "Laptop Pro"
    assert guardado["puntaje"] == 5
    assert guardado["comentario"] == "Excelente"
    assert guardado["fecha"]


def test_post_votos_acepta_el_comentario_opcional(evento_post_para, tabla_votos_fake) -> None:
    """Sin comentario, el voto sigue siendo valido y se guarda vacio."""
    respuesta = lambda_handler(evento_post_para({"producto": "Tablet", "puntaje": 3}), None)

    assert respuesta["statusCode"] == 201
    assert tabla_votos_fake.escritos[0]["comentario"] == ""


def test_post_votos_acepta_un_body_ya_deserializado(
    evento_post: dict[str, Any], tabla_votos_fake
) -> None:
    """Si el body llega como objeto (no como texto JSON), el voto se registra igual."""
    evento_post["body"] = {"producto": "Tablet", "puntaje": 2}

    respuesta = lambda_handler(evento_post, None)

    assert respuesta["statusCode"] == 201
    assert _cuerpo(respuesta)["producto"] == "Tablet"
    assert tabla_votos_fake.escritos[0]["puntaje"] == 2


@pytest.mark.parametrize(
    "payload",
    [
        {"producto": "", "puntaje": 3},
        {"producto": "a", "puntaje": 3},
        {"producto": "x" * 81, "puntaje": 3},
        {"producto": "Laptop", "puntaje": "no-numero"},
        {"producto": "Laptop", "puntaje": 0},
        {"producto": "Laptop", "puntaje": 6},
        {"producto": "Laptop", "puntaje": 3, "comentario": "x" * 301},
        {"puntaje": 3},
        {"producto": "Laptop"},
    ],
    ids=[
        "producto-vacio",
        "producto-muy-corto",
        "producto-muy-largo",
        "puntaje-no-numerico",
        "puntaje-cero",
        "puntaje-seis",
        "comentario-muy-largo",
        "sin-producto",
        "sin-puntaje",
    ],
)
def test_post_votos_responde_422_con_los_payloads_invalidos(
    evento_post_para, tabla_votos_fake, payload: dict[str, Any]
) -> None:
    """Todo payload invalido se responde 422 con {error, status} y no se persiste."""
    respuesta = lambda_handler(evento_post_para(payload), None)

    assert respuesta["statusCode"] == 422
    cuerpo = _cuerpo(respuesta)
    assert set(cuerpo) == {"error", "status"}
    assert cuerpo["status"] == 422
    assert cuerpo["error"]
    assert tabla_votos_fake.escritos == []


def test_post_votos_responde_422_si_el_body_no_es_json(evento_post: dict[str, Any]) -> None:
    """Un body que no es JSON valido se rechaza con 422."""
    evento_post["body"] = "esto no es json"

    respuesta = lambda_handler(evento_post, None)

    assert respuesta["statusCode"] == 422
    assert _cuerpo(respuesta)["status"] == 422
    assert "JSON" in _cuerpo(respuesta)["error"]


def test_post_votos_responde_422_si_el_body_no_es_un_objeto(evento_post: dict[str, Any]) -> None:
    """Un body JSON que no es un objeto (una lista) se rechaza con 422."""
    evento_post["body"] = json.dumps([1, 2, 3])

    respuesta = lambda_handler(evento_post, None)

    assert respuesta["statusCode"] == 422
    assert "objeto JSON" in _cuerpo(respuesta)["error"]


def test_post_votos_responde_422_con_un_puntaje_decimal(evento_post_para, tabla_votos_fake) -> None:
    """Un puntaje decimal (5.5) deberia rechazarse con 422."""
    respuesta = lambda_handler(evento_post_para({"producto": "Laptop", "puntaje": 5.5}), None)

    assert respuesta["statusCode"] == 422
    assert tabla_votos_fake.escritos == []


# ---------------------------------------------------------------------------
# GET /votos
# ---------------------------------------------------------------------------
def test_get_votos_responde_con_la_lista_de_votos(
    evento_get: dict[str, Any], tabla_votos_fake
) -> None:
    """GET /votos responde 200 con la forma {"votos": [...]}."""
    tabla_votos_fake.put_item(Item=_voto("Laptop", 4, "2026-11-01T10:00:00+00:00"))

    respuesta = lambda_handler(evento_get, None)

    assert respuesta["statusCode"] == 200
    cuerpo = _cuerpo(respuesta)
    assert set(cuerpo) == {"votos"}
    assert len(cuerpo["votos"]) == 1
    assert cuerpo["votos"][0]["producto"] == "Laptop"
    assert cuerpo["votos"][0]["puntaje"] == 4
    assert set(cuerpo["votos"][0]) == {"votoId", "producto", "puntaje", "comentario", "fecha"}


def test_get_votos_devuelve_los_mas_recientes_primero(
    evento_get: dict[str, Any], tabla_votos_fake
) -> None:
    """Los votos se ordenan por fecha descendente (mas reciente primero)."""
    tabla_votos_fake.put_item(Item=_voto("Antiguo", 1, "2026-01-01T10:00:00+00:00"))
    tabla_votos_fake.put_item(Item=_voto("Reciente", 5, "2026-11-20T10:00:00+00:00"))
    tabla_votos_fake.put_item(Item=_voto("Medio", 3, "2026-06-01T10:00:00+00:00"))

    respuesta = lambda_handler(evento_get, None)

    productos = [voto["producto"] for voto in _cuerpo(respuesta)["votos"]]
    assert productos == ["Reciente", "Medio", "Antiguo"]


def test_get_votos_respeta_el_parametro_limite(evento_get_para, tabla_votos_fake) -> None:
    """El parametro `limite` acota cuantos votos se devuelven."""
    for indice in range(5):
        tabla_votos_fake.put_item(
            Item=_voto(f"Producto {indice}", 3, f"2026-11-0{indice + 1}T10:00:00+00:00")
        )

    respuesta = lambda_handler(evento_get_para("/votos", {"limite": "2"}), None)

    assert respuesta["statusCode"] == 200
    assert len(_cuerpo(respuesta)["votos"]) == 2


def test_get_votos_sin_votos_devuelve_lista_vacia(
    evento_get: dict[str, Any], tabla_votos_fake
) -> None:
    """Sin votos almacenados, la lista viene vacia (no un error)."""
    respuesta = lambda_handler(evento_get, None)

    assert respuesta["statusCode"] == 200
    assert _cuerpo(respuesta) == {"votos": []}


def test_get_votos_tolera_query_string_parameters_nulo(
    evento_get: dict[str, Any], tabla_votos_fake
) -> None:
    """Un evento con `queryStringParameters: null` deberia devolver 200, no 500."""
    evento_get["queryStringParameters"] = None

    respuesta = lambda_handler(evento_get, None)

    assert respuesta["statusCode"] == 200
    assert _cuerpo(respuesta) == {"votos": []}


def test_get_votos_con_limite_no_numerico_responde_4xx(evento_get_para) -> None:
    """Un `limite` invalido deberia responder 422 (o 400), no 500."""
    respuesta = lambda_handler(evento_get_para("/votos", {"limite": "muchos"}), None)

    assert 400 <= respuesta["statusCode"] < 500


# ---------------------------------------------------------------------------
# GET /resultados
# ---------------------------------------------------------------------------
def test_get_resultados_agrega_votos_por_producto(evento_get_para, tabla_votos_fake) -> None:
    """La agregacion calcula totalVotos, promedio y distribucion 1..5."""
    for puntaje in (5, 4, 3):
        tabla_votos_fake.put_item(Item=_voto("Laptop", puntaje, "2026-11-01T10:00:00+00:00"))
    tabla_votos_fake.put_item(Item=_voto("Tablet", 2, "2026-11-02T10:00:00+00:00"))

    respuesta = lambda_handler(evento_get_para("/resultados"), None)

    assert respuesta["statusCode"] == 200
    cuerpo = _cuerpo(respuesta)
    assert set(cuerpo) == {"resultados"}

    laptop = next(r for r in cuerpo["resultados"] if r["producto"] == "Laptop")
    assert laptop["totalVotos"] == 3
    assert laptop["promedio"] == 4.0
    assert laptop["distribucion"] == {"1": 0, "2": 0, "3": 1, "4": 1, "5": 1}

    tablet = next(r for r in cuerpo["resultados"] if r["producto"] == "Tablet")
    assert tablet["totalVotos"] == 1
    assert tablet["promedio"] == 2.0
    assert tablet["distribucion"] == {"1": 0, "2": 1, "3": 0, "4": 0, "5": 0}


def test_get_resultados_ordena_por_promedio_descendente(evento_get_para, tabla_votos_fake) -> None:
    """El ranking muestra primero el producto con mejor promedio."""
    tabla_votos_fake.put_item(Item=_voto("Monitor", 5, "2026-11-03T10:00:00+00:00"))
    for puntaje in (5, 4, 3):
        tabla_votos_fake.put_item(Item=_voto("Laptop", puntaje, "2026-11-01T10:00:00+00:00"))
    tabla_votos_fake.put_item(Item=_voto("Tablet", 2, "2026-11-02T10:00:00+00:00"))

    respuesta = lambda_handler(evento_get_para("/resultados"), None)

    productos = [r["producto"] for r in _cuerpo(respuesta)["resultados"]]
    assert productos == ["Monitor", "Laptop", "Tablet"]
    promedios = [r["promedio"] for r in _cuerpo(respuesta)["resultados"]]
    assert promedios == sorted(promedios, reverse=True)


def test_get_resultados_sin_votos_devuelve_lista_vacia(evento_get_para) -> None:
    """Sin votos, la agregacion devuelve una lista vacia."""
    respuesta = lambda_handler(evento_get_para("/resultados"), None)

    assert respuesta["statusCode"] == 200
    assert _cuerpo(respuesta) == {"resultados": []}


def test_get_resultados_ignora_los_datos_corruptos(evento_get_para, tabla_votos_fake) -> None:
    """Un item con puntaje fuera de rango no debe tumbar todo el ranking."""
    tabla_votos_fake.put_item(Item={"votoId": "corrupto", "producto": "Laptop", "puntaje": 7})

    respuesta = lambda_handler(evento_get_para("/resultados"), None)

    assert respuesta["statusCode"] == 200


# ---------------------------------------------------------------------------
# GET /catalogo
# ---------------------------------------------------------------------------
def test_get_catalogo_devuelve_los_productos_cargados(evento_get_para, catalogo_fake) -> None:
    """GET /catalogo responde 200 con la forma {"catalogo": [...]}."""
    catalogo_fake.put_item(Item={"productoId": "P2", "nombre": "Tablet"})
    catalogo_fake.put_item(Item={"productoId": "P1", "nombre": "Laptop Pro"})

    respuesta = lambda_handler(evento_get_para("/catalogo"), None)

    assert respuesta["statusCode"] == 200
    cuerpo = _cuerpo(respuesta)
    assert set(cuerpo) == {"catalogo"}
    assert cuerpo["catalogo"] == [
        {"productoId": "P1", "nombre": "Laptop Pro"},
        {"productoId": "P2", "nombre": "Tablet"},
    ]


def test_get_catalogo_sin_productos_devuelve_lista_vacia(evento_get_para, catalogo_fake) -> None:
    """Sin catalogo cargado, la lista viene vacia."""
    respuesta = lambda_handler(evento_get_para("/catalogo"), None)

    assert respuesta["statusCode"] == 200
    assert _cuerpo(respuesta) == {"catalogo": []}


# ---------------------------------------------------------------------------
# GET /salud
# ---------------------------------------------------------------------------
def test_get_salud_responde_ok_con_la_version(evento_get_para) -> None:
    """GET /salud responde 200 con status, servicio y version."""
    respuesta = lambda_handler(evento_get_para("/salud"), None)

    assert respuesta["statusCode"] == 200
    assert _cuerpo(respuesta) == {
        "status": "ok",
        "servicio": "encuesta-productos-api",
        "version": "1.0.0",
    }


# ---------------------------------------------------------------------------
# Errores: 404 y 500
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("ruta", ["/no-existe", "/votos/extra", "/otro"])
def test_ruta_inexistente_responde_404(evento_get_para, ruta: str) -> None:
    """Una ruta fuera del contrato responde 404 con {error, status}."""
    respuesta = lambda_handler(evento_get_para(ruta), None)

    assert respuesta["statusCode"] == 404
    cuerpo = _cuerpo(respuesta)
    assert set(cuerpo) == {"error", "status"}
    assert cuerpo["status"] == 404
    assert ruta in cuerpo["error"]


def test_metodo_no_soportado_responde_404(evento_post: dict[str, Any]) -> None:
    """Un POST a una ruta que solo admite GET tambien responde 404."""
    evento_post["requestContext"]["http"]["path"] = "/salud"

    respuesta = lambda_handler(evento_post, None)

    assert respuesta["statusCode"] == 404
    assert _cuerpo(respuesta)["status"] == 404


def test_error_interno_responde_500_sin_filtrar_el_detalle(
    monkeypatch: pytest.MonkeyPatch, evento_get: dict[str, Any], caplog
) -> None:
    """Un error inesperado da 500 sin detalle interno en la respuesta, pero lo deja en el log."""

    def _falla(tabla: str, limite: int = 50) -> list:
        raise RuntimeError("detalle interno: credenciales aws secretos")

    monkeypatch.setattr("backend.lambda_api.handler.listar_votos", _falla)

    with caplog.at_level(logging.ERROR):
        respuesta = lambda_handler(evento_get, None)

    assert respuesta["statusCode"] == 500
    cuerpo = _cuerpo(respuesta)
    assert set(cuerpo) == {"error", "status"}
    assert cuerpo["status"] == 500
    assert cuerpo["error"] == "Error interno. Intente nuevamente."
    assert "credenciales" not in respuesta["body"]
    assert "detalle interno" not in respuesta["body"]


def test_error_interno_queda_registrado_en_el_log(
    monkeypatch: pytest.MonkeyPatch, evento_get: dict[str, Any], caplog
) -> None:
    """El detalle interno que no se devuelve al cliente si queda en CloudWatch Logs."""

    def _falla(tabla: str, limite: int = 50) -> list:
        raise RuntimeError("detalle interno: credenciales aws secretos")

    monkeypatch.setattr("backend.lambda_api.handler.listar_votos", _falla)

    with caplog.at_level(logging.ERROR):
        lambda_handler(evento_get, None)

    assert "detalle interno: credenciales aws secretos" in caplog.text
    assert "Traceback" in caplog.text


def test_error_de_validacion_no_se_trata_como_error_interno(evento_post_para, caplog) -> None:
    """Un 422 es un error de negocio: se registra como aviso, sin traceback."""
    with caplog.at_level(logging.WARNING):
        respuesta = lambda_handler(evento_post_para({"producto": "", "puntaje": 3}), None)

    assert respuesta["statusCode"] == 422
    assert "Traceback" not in caplog.text


# ---------------------------------------------------------------------------
# Metricas propias en CloudWatch
# ---------------------------------------------------------------------------
@pytest.mark.skipif(metricas is None, reason="el backend no publica metricas propias")
def test_voto_valido_publica_la_metrica_de_votos_registrados(
    evento_post: dict[str, Any], cloudwatch_falso
) -> None:
    """Un voto aceptado publica Count=1 y el puntaje en el namespace de la app."""
    lambda_handler(evento_post, None)

    publicadas = [dato for envio in cloudwatch_falso.metricas for dato in envio["MetricData"]]
    nombres = {dato["MetricName"] for dato in publicadas}
    assert "VotosRegistrados" in nombres
    conteo = next(d for d in publicadas if d["MetricName"] == "VotosRegistrados")
    assert conteo["Value"] == 1
    assert conteo["Dimensions"] == [{"Name": "Servicio", "Value": "encuesta-api"}]
    assert all(envio["Namespace"] == "EncuestaCloud" for envio in cloudwatch_falso.metricas)


@pytest.mark.skipif(metricas is None, reason="el backend no publica metricas propias")
def test_voto_rechazado_publica_la_metrica_de_votos_fallidos(
    evento_post_para, cloudwatch_falso
) -> None:
    """Un voto rechazado por validacion publica la metrica de votos fallidos."""
    lambda_handler(evento_post_para({"producto": "", "puntaje": 3}), None)

    publicadas = [dato for envio in cloudwatch_falso.metricas for dato in envio["MetricData"]]
    fallidos = next(d for d in publicadas if d["MetricName"] == "VotosFallidos")
    assert fallidos["Value"] == 1


# ---------------------------------------------------------------------------
# Capa de almacenamiento (DynamoDB)
# ---------------------------------------------------------------------------
def test_tabla_no_soportada_es_un_error_de_configuracion() -> None:
    """`dynamo._tabla` rechaza los nombres de tabla que la lambda no soporta."""
    with pytest.raises(ValueError, match="no soportada"):
        dynamo._tabla("tabla-inexistente")
