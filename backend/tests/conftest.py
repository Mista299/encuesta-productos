"""Configuracion compartida de la suite de pruebas del backend de EncuestaCloud.

Reglas de la suite (ver ARQUITECTURA.md, seccion 5):
    * pytest puro: sin red, sin AWS y sin credenciales.
    * boto3 se sustituye por dobles de prueba en memoria: nunca `moto` (no esta
      instalado) ni `unittest.mock` de los servicios de AWS.
    * El codigo del backend NO se modifica: los stubs se inyectan con el fixture
      `monkeypatch` sobre `backend.lambda_api.lib.dynamo` y
      `backend.lambda_catalogo.handler`.
"""

from __future__ import annotations

import io
import json
import os
import sys
import types
from pathlib import Path
from typing import Any

import pytest

# --- 1. Importacion del proyecto --------------------------------------------
# `backend` es un paquete de espacio de nombres (sin __init__.py): se anade la
# raiz del repositorio al sys.path para poder importar `backend.*`.
RAIZ_PROYECTO = Path(__file__).resolve().parents[2]
if str(RAIZ_PROYECTO) not in sys.path:
    sys.path.insert(0, str(RAIZ_PROYECTO))

# --- 2. Entorno: region y credenciales ficticias ----------------------------
# Nunca se sale a la red: con estas variables boto3 construye sus clientes
# sin buscar credenciales reales ni consultar el servicio de metadatos de EC2.
os.environ.setdefault("AWS_DEFAULT_REGION", "us-east-1")
os.environ.setdefault("AWS_ACCESS_KEY_ID", "pruebas-local")
os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "pruebas-local")
os.environ.setdefault("AWS_SESSION_TOKEN", "pruebas-local")
os.environ.setdefault("AWS_EC2_METADATA_DISABLED", "true")


# --- 3. Dobles de prueba de los servicios de AWS ----------------------------
class TablaDynamoFalsa:
    """Emula el `Table` resource de DynamoDB: `put_item` y `scan`.

    Guarda los items en un diccionario en memoria, indexado por su clave
    primaria (el valor del campo `votoId` / `productoId`), y registra el
    historial de escrituras para poder verificar lo que la Lambda escribio.
    """

    def __init__(self, nombre: str) -> None:
        self.nombre = nombre
        self.items: dict[str, dict[str, Any]] = {}
        self.escritos: list[dict[str, Any]] = []

    @staticmethod
    def _clave(item: dict[str, Any]) -> str:
        """Clave primaria del item: el valor de su campo `*Id`."""
        for nombre, valor in item.items():
            if nombre.lower().endswith("id"):
                return str(valor)
        return str(next(iter(item.values()), ""))

    def put_item(self, Item: dict[str, Any] | None = None, **kwargs: Any) -> dict[str, Any]:
        """Inserta un item (equivale a `put_item(Item=...)` de boto3)."""
        item = dict(Item or {})
        self.items[self._clave(item)] = item
        self.escritos.append(item)
        return {"ResponseMetadata": {"HTTPStatusCode": 200}}

    def scan(self, Limit: int | None = None, **kwargs: Any) -> dict[str, Any]:
        """Devuelve todos los items (o los primeros `Limit`)."""
        items = list(self.items.values())
        if Limit is not None:
            items = items[:Limit]
        return {"Items": items, "Count": len(items), "ScannedCount": len(items)}


class RecursoDynamoFalso:
    """Emula `boto3.resource("dynamodb")`: entrega una tabla por nombre."""

    def __init__(self) -> None:
        self.tablas: dict[str, TablaDynamoFalsa] = {}

    def Table(self, nombre: str) -> TablaDynamoFalsa:
        if nombre not in self.tablas:
            self.tablas[nombre] = TablaDynamoFalsa(nombre)
        return self.tablas[nombre]


class ClienteS3Falso:
    """Emula `boto3.client("s3")`: solo `get_object`."""

    def __init__(self, objetos: dict[str, bytes] | None = None) -> None:
        self.objetos: dict[str, bytes] = dict(objetos or {})
        self.peticiones: list[dict[str, str]] = []

    def get_object(
        self, Bucket: str | None = None, Key: str | None = None, **kwargs: Any
    ) -> dict[str, Any]:
        self.peticiones.append({"Bucket": Bucket or "", "Key": Key or ""})
        contenido = self.objetos.get(f"{Bucket}/{Key}")
        if contenido is None:
            raise FileNotFoundError(f"No existe el objeto {Bucket}/{Key}")
        return {"Body": io.BytesIO(contenido)}


class ClienteCloudWatchFalso:
    """Emula `boto3.client("cloudwatch")`: solo `put_metric_data`."""

    def __init__(self) -> None:
        self.metricas: list[dict[str, Any]] = []

    def put_metric_data(
        self, Namespace: str | None = None, MetricData: list | None = None, **kwargs: Any
    ) -> dict[str, Any]:
        self.metricas.append({"Namespace": Namespace, "MetricData": list(MetricData or [])})
        return {"ResponseMetadata": {"HTTPStatusCode": 200}}


def _instalar_boto3_falso() -> None:
    """Registra un `boto3` en memoria si la libreria real no esta instalada.

    El backend importa boto3 en tiempo de importacion (`boto3.resource`), asi
    que sin esta red de seguridad la suite no podria ni importar el codigo bajo
    prueba. Nunca se hacen llamadas reales: el doble solo vive en `sys.modules`.
    """
    try:
        import boto3  # noqa: F401
    except ImportError:
        modulo = types.ModuleType("boto3")

        class _RecursoFalso:
            def Table(self, nombre: str) -> TablaDynamoFalsa:
                return TablaDynamoFalsa(nombre)

        def _resource(*args: Any, **kwargs: Any) -> Any:
            return _RecursoFalso()

        def _client(*args: Any, **kwargs: Any) -> Any:
            return object()

        modulo.resource = _resource  # type: ignore[attr-defined]
        modulo.client = _client  # type: ignore[attr-defined]
        sys.modules["boto3"] = modulo


_instalar_boto3_falso()

# --- 4. Modulos del backend bajo prueba -------------------------------------
from backend.lambda_api.lib import dynamo  # noqa: E402
from backend.lambda_catalogo import handler as handler_catalogo  # noqa: E402

try:  # El backend publica metricas propias en CloudWatch (opcional).
    from backend.lambda_api.lib import metricas  # noqa: E402
except ImportError:  # pragma: no cover - backend sin modulo de metricas
    metricas = None  # type: ignore[assignment]

TABLA_VOTOS = "academia-olimpo-votos"
TABLA_CATALOGO = "academia-olimpo-catalogo"
BUCKET_FRONTEND = "academia-olimpo-frontend"

# Implementacion original de `dynamo._tabla` (se captura antes de parchearla):
# se delega en ella para no dejar el codigo real del backend sin ejercitar.
_TABLA_ORIGINAL = dynamo._tabla


# --- 5. Constructores de eventos (API Gateway payload 2.0 y S3 ObjectCreated)
def crear_evento_post(cuerpo: Any = None, ruta: str = "/votos") -> dict[str, Any]:
    """Evento de API Gateway HTTP API (payload format 2.0) para una peticion POST."""
    if cuerpo is None:
        cuerpo = {"producto": "Laptop Pro", "puntaje": 5, "comentario": "Excelente"}
    return {
        "version": "2.0",
        "routeKey": f"POST {ruta}",
        "rawPath": ruta,
        "rawQueryString": "",
        "headers": {"content-type": "application/json", "user-agent": "pytest"},
        "requestContext": {
            "accountId": "914800441079",
            "apiId": "abcdef1234",
            "domainName": "abcdef1234.execute-api.us-east-1.amazonaws.com",
            "http": {
                "method": "POST",
                "path": ruta,
                "protocol": "HTTP/1.1",
                "sourceIp": "190.68.203.61",
                "userAgent": "pytest",
            },
            "requestId": "req-1",
            "routeKey": f"POST {ruta}",
            "stage": "$default",
        },
        "body": json.dumps(cuerpo),
        "isBase64Encoded": False,
    }


def crear_evento_get(ruta: str, parametros: dict[str, str] | None = None) -> dict[str, Any]:
    """Evento de API Gateway HTTP API (payload format 2.0) para una peticion GET."""
    consulta = "&".join(f"{k}={v}" for k, v in (parametros or {}).items())
    return {
        "version": "2.0",
        "routeKey": f"GET {ruta}",
        "rawPath": ruta,
        "rawQueryString": consulta,
        "headers": {"user-agent": "pytest"},
        "requestContext": {
            "accountId": "914800441079",
            "apiId": "abcdef1234",
            "domainName": "abcdef1234.execute-api.us-east-1.amazonaws.com",
            "http": {
                "method": "GET",
                "path": ruta,
                "protocol": "HTTP/1.1",
                "sourceIp": "190.68.203.61",
                "userAgent": "pytest",
            },
            "requestId": "req-2",
            "routeKey": f"GET {ruta}",
            "stage": "$default",
        },
        "queryStringParameters": dict(parametros) if parametros else {},
        "isBase64Encoded": False,
    }


def crear_evento_s3(
    bucket: str = BUCKET_FRONTEND, key: str = "subidas/productos.csv"
) -> dict[str, Any]:
    """Evento `ObjectCreated` de S3 (el que dispara la lambda de catalogo)."""
    return {
        "Records": [
            {
                "eventVersion": "2.1",
                "eventSource": "aws:s3",
                "awsRegion": "us-east-1",
                "eventTime": "2026-11-28T18:00:00Z",
                "s3": {
                    "bucket": {"name": bucket},
                    "object": {"key": key, "size": 64},
                },
            }
        ]
    }


# --- 6. Fixtures --------------------------------------------------------------
class ServiciosFalsos:
    """Contenedor con todos los dobles de prueba de los servicios de AWS."""

    def __init__(self) -> None:
        self.recurso = RecursoDynamoFalso()
        self.s3 = ClienteS3Falso()
        self.cloudwatch = ClienteCloudWatchFalso()


@pytest.fixture(autouse=True)
def servicios_aws_falsos(monkeypatch: pytest.MonkeyPatch) -> ServiciosFalsos:
    """Sustituye TODOS los clientes de AWS del backend por dobles en memoria.

    Es `autouse` a proposito: desde este equipo hay salida a internet, asi que
    un solo test que se olvidara de un stub podria escribir de verdad en AWS.
    Con este fixture ningun test puede salir a la red.

    Parchea:
        - `backend.lambda_api.lib.dynamo._dynamo` y `._tabla` (DynamoDB)
        - `backend.lambda_api.lib.metricas._cloudwatch` (CloudWatch)
        - `backend.lambda_catalogo.handler._tabla` y `._s3` (catalogo)
    """
    servicios = ServiciosFalsos()
    recurso = servicios.recurso

    monkeypatch.setattr(dynamo, "_dynamo", recurso)
    monkeypatch.setattr(dynamo, "_votos", None)
    monkeypatch.setattr(dynamo, "_catalogo", None)

    def _tabla(nombre: str) -> TablaDynamoFalsa:
        # Delega en la implementacion real: como `_dynamo` esta patcheado con el
        # recurso falso, la tabla devuelta es la de memoria.
        return _TABLA_ORIGINAL(nombre)

    monkeypatch.setattr(dynamo, "_tabla", _tabla)
    monkeypatch.setattr(handler_catalogo, "_tabla", recurso.Table(TABLA_CATALOGO))
    monkeypatch.setattr(handler_catalogo, "_s3", servicios.s3)
    if metricas is not None:
        monkeypatch.setattr(metricas, "_cloudwatch", servicios.cloudwatch)
    return servicios


@pytest.fixture
def evento_post() -> dict[str, Any]:
    """Evento POST /votos con un voto valido (payload format 2.0)."""
    return crear_evento_post()


@pytest.fixture
def evento_get() -> dict[str, Any]:
    """Evento GET /votos (payload format 2.0)."""
    return crear_evento_get("/votos")


@pytest.fixture
def evento_post_para():
    """Fabrica de eventos POST /votos con el cuerpo que se le pase."""
    return crear_evento_post


@pytest.fixture
def evento_get_para():
    """Fabrica de eventos GET para cualquier ruta del contrato."""
    return crear_evento_get


@pytest.fixture
def recurso_dynamo_falso(servicios_aws_falsos: ServiciosFalsos) -> RecursoDynamoFalso:
    """Recurso DynamoDB en memoria con una tabla por nombre."""
    return servicios_aws_falsos.recurso


@pytest.fixture
def tabla_votos_fake(servicios_aws_falsos: ServiciosFalsos) -> TablaDynamoFalsa:
    """Tabla de votos en memoria (put_item/scan) para la lambda de la API."""
    return servicios_aws_falsos.recurso.Table(TABLA_VOTOS)


@pytest.fixture
def catalogo_fake(servicios_aws_falsos: ServiciosFalsos) -> TablaDynamoFalsa:
    """Tabla de catalogo en memoria, compartida por la API y la lambda de catalogo."""
    return servicios_aws_falsos.recurso.Table(TABLA_CATALOGO)


@pytest.fixture
def s3_falso(servicios_aws_falsos: ServiciosFalsos) -> ClienteS3Falso:
    """Cliente S3 en memoria para la lambda de catalogo."""
    return servicios_aws_falsos.s3


@pytest.fixture
def cloudwatch_falso(servicios_aws_falsos: ServiciosFalsos) -> ClienteCloudWatchFalso:
    """Cliente de CloudWatch en memoria: nunca se publican metricas de verdad."""
    return servicios_aws_falsos.cloudwatch


@pytest.fixture
def subir_csv(s3_falso: ClienteS3Falso):
    """Registra un CSV en el S3 falso y devuelve el evento `ObjectCreated`."""

    def _subir(
        contenido: str,
        bucket: str = BUCKET_FRONTEND,
        key: str = "subidas/productos.csv",
    ) -> dict[str, Any]:
        s3_falso.objetos[f"{bucket}/{key}"] = contenido.encode("utf-8")
        return crear_evento_s3(bucket, key)

    return _subir
