"""
Lambda #2 — Procesador de catalogos subida a S3 (disparador de almacenamiento).

Cumple la segunda opcion del PDF: "Desarrollar al menos una funcion Lambda
conectada a ... un evento de almacenamiento (ej: subida a S3)".

Flujo:
    usuario sube `subidas/productos.csv` al bucket S3
        -> evento ObjectCreated
        -> esta Lambda lee el CSV
        -> valida y escribe cada producto en la tabla de catalogo (DynamoDB)
        -> registra en CloudWatch Logs

Invocacion: AWS lo llama una vez por cada objeto creado (batchSize 1).
"""

from __future__ import annotations

import csv
import io
import logging
import os

import boto3

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("encuesta.catalogo")

BUCKET = os.getenv("BUCKET_CATALOGOS", "academia-olimpo-frontend")
TABLA_CATALOGO = os.getenv("TABLA_CATALOGO", "academia-olimpo-catalogo")

_s3 = boto3.client("s3")
_ddb = boto3.resource("dynamodb")
_tabla = _ddb.Table(TABLA_CATALOGO)


def _parsear_csv(contenido: bytes) -> list[dict[str, str]]:
    """Parsea el CSV de productos. Formato: productoId,nombre (encabezado opcional)."""
    texto = contenido.decode("utf-8-sig")
    filas = list(csv.reader(io.StringIO(texto)))
    if not filas:
        return []

    # Se detecta y descarta la fila de encabezado si no parece un dato.
    if filas[0] and filas[0][0].strip().lower() in ("productoid", "id", "codigo", "código"):
        filas = filas[1:]

    productos = []
    for fila in filas:
        if not fila or not fila[0].strip():
            continue
        producto_id = fila[0].strip()
        nombre = (fila[1].strip() if len(fila) > 1 and fila[1].strip() else producto_id)
        productos.append({"productoId": producto_id, "nombre": nombre[:120]})
    return productos


def lambda_handler(event: dict, context) -> None:
    """Procesa los objetos creados en el bucket y actualiza el catalogo."""
    for registro in event.get("Records", []):
        bucket = registro["s3"]["bucket"]["name"]
        key = registro["s3"]["object"]["key"]
        if bucket != BUCKET:
            continue

        log.info("procesando objeto key=%s", key)

        try:
            respuesta = _s3.get_object(Bucket=bucket, Key=key)
            productos = _parsear_csv(respuesta["Body"].read())
        except Exception:
            log.exception("no se pudo leer el objeto key=%s", key)
            continue

        for producto in productos:
            _tabla.put_item(Item=producto)

        log.info("catalogo actualizado productos=%d key=%s", len(productos), key)
