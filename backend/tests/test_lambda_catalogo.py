"""Pruebas de la lambda que procesa los catalogos subidos a S3.

Codigo bajo prueba: `backend/lambda_catalogo/handler.py` (NO se modifica).
Se cubre el parseo del CSV (con y sin encabezado) y el flujo completo con un
evento `ObjectCreated` de S3 real y un cliente S3 simulado en memoria.
"""

from __future__ import annotations

from typing import Any

from backend.lambda_catalogo.handler import _parsear_csv, lambda_handler

# Evento real de S3 (disparador ObjectCreated) del bucket del frontend.
EVENTO_S3: dict[str, Any] = {
    "Records": [
        {
            "s3": {
                "bucket": {"name": "academia-olimpo-frontend"},
                "object": {"key": "subidas/productos.csv"},
            }
        }
    ]
}

CSV_CON_ENCABEZADO = "productoId,nombre\nP1,Laptop Pro\nP2,Tablet\n"
CSV_SIN_ENCABEZADO = "P1,Laptop Pro\nP2,Tablet\n"


# ---------------------------------------------------------------------------
# Parseo del CSV
# ---------------------------------------------------------------------------
def test_csv_con_encabezado_descarta_la_fila_de_cabecera() -> None:
    """La fila `productoId,nombre` se reconoce como encabezado y no es un producto."""
    productos = _parsear_csv(CSV_CON_ENCABEZADO.encode("utf-8"))

    assert productos == [
        {"productoId": "P1", "nombre": "Laptop Pro"},
        {"productoId": "P2", "nombre": "Tablet"},
    ]


def test_csv_sin_encabezado_se_interpreta_como_datos() -> None:
    """Sin fila de encabezado, la primera linea ya es un producto."""
    productos = _parsear_csv(CSV_SIN_ENCABEZADO.encode("utf-8"))

    assert productos == [
        {"productoId": "P1", "nombre": "Laptop Pro"},
        {"productoId": "P2", "nombre": "Tablet"},
    ]


def test_csv_con_encabezado_simple() -> None:
    """Un encabezado de una sola columna tambien se descarta."""
    productos = _parsear_csv(b"id\nP1,Laptop Pro\n")

    assert productos == [{"productoId": "P1", "nombre": "Laptop Pro"}]


def test_csv_vacio_no_devuelve_productos() -> None:
    """Un CSV sin filas no genera productos (no revienta la lambda)."""
    assert _parsear_csv(b"") == []


def test_csv_con_solo_saltos_de_linea_no_devuelve_productos() -> None:
    """Un CSV con lineas vacias se descarta sin error."""
    assert _parsear_csv(b"\n\n") == []


def test_csv_con_una_sola_columna_usa_el_productoid_como_nombre() -> None:
    """Si la fila solo tiene el productoId, ese mismo valor es el nombre."""
    productos = _parsear_csv(b"P1\nP2\n")

    assert productos == [
        {"productoId": "P1", "nombre": "P1"},
        {"productoId": "P2", "nombre": "P2"},
    ]


def test_csv_con_filas_vacias_se_ignoran() -> None:
    """Las filas sin productoId (o totalmente vacias) se descartan."""
    productos = _parsear_csv(b"P1,Laptop Pro\n\n,Sin nombre\nP2,Tablet\n")

    assert productos == [
        {"productoId": "P1", "nombre": "Laptop Pro"},
        {"productoId": "P2", "nombre": "Tablet"},
    ]


def test_csv_con_nombre_larguisimo_se_recorta_a_120() -> None:
    """El nombre se limita a 120 caracteres (limite de la tabla de catalogo)."""
    productos = _parsear_csv(b"P1," + b"x" * 300)

    assert len(productos) == 1
    assert productos[0]["nombre"] == "x" * 120
    assert len(productos[0]["nombre"]) == 120


def test_csv_con_bom_utf8_se_parsea_bien() -> None:
    """Un CSV exportado por Excel (BOM UTF-8) tambien se lee correctamente."""
    productos = _parsear_csv(b"\xef\xbb\xbfP1,Laptop Pro\n")

    assert productos == [{"productoId": "P1", "nombre": "Laptop Pro"}]


# ---------------------------------------------------------------------------
# Flujo completo de la lambda (evento S3 real)
# ---------------------------------------------------------------------------
def test_lambda_grpc_un_item_por_producto_del_csv(s3_falso, catalogo_fake) -> None:
    """Al recibir el CSV, la lambda escribe un item en DynamoDB por producto."""
    s3_falso.objetos["academia-olimpo-frontend/subidas/productos.csv"] = CSV_CON_ENCABEZADO.encode(
        "utf-8"
    )

    lambda_handler(EVENTO_S3, None)

    assert len(catalogo_fake.escritos) == 2
    assert catalogo_fake.escritos[0] == {"productoId": "P1", "nombre": "Laptop Pro"}
    assert catalogo_fake.escritos[1] == {"productoId": "P2", "nombre": "Tablet"}
    assert set(catalogo_fake.items) == {"P1", "P2"}


def test_lambda_descarga_el_objeto_del_bucket_del_frontend(s3_falso, catalogo_fake) -> None:
    """La lambda lee el CSV del bucket `academia-olimpo-frontend`."""
    s3_falso.objetos["academia-olimpo-frontend/subidas/productos.csv"] = CSV_SIN_ENCABEZADO.encode(
        "utf-8"
    )

    lambda_handler(EVENTO_S3, None)

    assert s3_falso.peticiones == [
        {"Bucket": "academia-olimpo-frontend", "Key": "subidas/productos.csv"}
    ]


def test_lambda_ignora_objetos_de_otro_bucket(s3_falso, catalogo_fake) -> None:
    """Un objeto subido a otro bucket no se lee ni se escribe."""
    s3_falso.objetos["otro-bucket/subidas/productos.csv"] = CSV_CON_ENCABEZADO.encode("utf-8")
    evento_ajeno = {
        "Records": [
            {
                "s3": {
                    "bucket": {"name": "otro-bucket"},
                    "object": {"key": "subidas/productos.csv"},
                }
            }
        ]
    }

    lambda_handler(evento_ajeno, None)

    assert s3_falso.peticiones == []
    assert catalogo_fake.escritos == []


def test_lambda_ignora_mas_de_un_registro_y_procesa_el_del_frontend(
    s3_falso, catalogo_fake
) -> None:
    """En un lote, solo se procesan los registros del bucket del frontend."""
    s3_falso.objetos["academia-olimpo-frontend/subidas/productos.csv"] = CSV_SIN_ENCABEZADO.encode(
        "utf-8"
    )
    evento_lote = {
        "Records": [
            EVENTO_S3["Records"][0],
            {
                "s3": {
                    "bucket": {"name": "otro-bucket"},
                    "object": {"key": "subidas/otros.csv"},
                }
            },
        ]
    }

    lambda_handler(evento_lote, None)

    assert len(catalogo_fake.escritos) == 2
    assert s3_falso.peticiones == [
        {"Bucket": "academia-olimpo-frontend", "Key": "subidas/productos.csv"}
    ]


def test_lambda_no_falla_si_no_puede_leer_el_objeto(s3_falso, catalogo_fake, caplog) -> None:
    """Un objeto ausente o ilegible se registra en el log y no rompe la invocacion."""
    lambda_handler(EVENTO_S3, None)

    assert catalogo_fake.escritos == []
    assert "no se pudo leer el objeto" in caplog.text


def test_lambda_con_evento_sin_registros_no_hace_nada(s3_falso, catalogo_fake) -> None:
    """Un evento sin registros se procesa sin errores."""
    lambda_handler({"Records": []}, None)

    assert s3_falso.peticiones == []
    assert catalogo_fake.escritos == []
