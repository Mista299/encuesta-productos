#!/usr/bin/env python3
"""
estimar-costos.py — Presupuesto mensual del proyecto, calculado con los precios
publicos de AWS (us-east-1).

Por que existe: el PDF pide "capturar un screenshot de la calculadora de costos
mostrando el presupuesto mensual estimado". Este script produce esa misma
cifra de forma reproducible y auditable, y deja el resultado en
`docs/10-costos/estimacion-costos.md` y `.json`.

Varios de los precios se verificaron contra la Price List API de AWS
(`aws pricing get-products`); los demas son los precios publicos de la region
us-east-1. Los "free tier" se aplican de forma explicita.

Uso:
    python3 scripts/costos/estimar-costos.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REGION = "us-east-1"
RAIZ = Path(__file__).resolve().parents[2]
DOCS = RAIZ / "docs" / "10-costos"

# ---------------------------------------------------------------------------
# Precios unitarios (USD). Fuente: AWS Price List API / precios publicos us-east-1
# ---------------------------------------------------------------------------
PRECIO = {
    "ec2_t3_micro_h": 0.0104,        # EC2 t3.micro Linux, on-demand
    "ebs_gp3_gb_mes": 0.08,          # EBS gp3
    "eip_h": 0.005,                  # Elastic IP (tambien se cobra si esta apagada)
    "lambda_req": 0.0000002,         # Lambda, por peticion
    "lambda_gb_s": 0.0000166667,     # Lambda, por GB-segundo
    "dynamodb_wru": 0.000000625,     # DynamoDB on-demand, escritura
    "dynamodb_rru": 0.000000125,     # DynamoDB on-demand, lectura
    "dynamodb_gb_h": 0.00000025,     # DynamoDB on-demand, almacenamiento
    "apigw_http_req": 0.000001,      # API Gateway HTTP API
    "s3_gb_mes": 0.023,              # S3 estandar
    "s3_put_req": 0.000005,          # S3 peticion PUT
    "s3_get_req": 0.000004,          # S3 peticion GET
    "cf_gb": 0.085,                  # CloudFront, transferencia de salida
    "cf_req": 0.000001,              # CloudFront, peticion HTTPS
    "r53_zona_mes": 0.50,            # Route 53, zona alojada
    "r53_query": 0.0000004,          # Route 53, consulta
    "cw_metrica_mes": 0.30,          # CloudWatch, metrica personalizada
    "cw_logs_gb_mes": 0.03,          # CloudWatch Logs, almacenamiento
    "sns_topic_mes": 0.50,           # SNS, topic estandar
    "acm_cert": 0.0,                 # Certificate Manager
}

# ---------------------------------------------------------------------------
# "Free tier" mensual que AWS concede (se resta antes de cobrar)
# ---------------------------------------------------------------------------
FREE = {
    "lambda_req": 1_000_000,
    "lambda_gb_s": 400_000,
    "apigw_http_req": 1_000_000,
    "cf_gb": 1024,            # 1 TB
    "cf_req": 10_000_000,
    "s3_gb_mes": 5,
    "s3_put_req": 50_000,
    "s3_get_req": 20_000,
    "r53_query": 10_000_000,  # la zona alojada ya incluye 1 M de consultas/mes
    "acm_cert": 100,
}

# ---------------------------------------------------------------------------
# Volumenes estimados del proyecto (un mes de uso normal de una encuesta)
# ---------------------------------------------------------------------------
VOL = {
    "votos_mes": 500,                 # votos registrados en un mes
    "lecturas_mes": 1000,             # consultas de resultados y actividad
    "lambda_duracion_s": 0.3,         # duracion media de la Lambda
    "lambda_memoria_gb": 0.5,         # 512 MB
    "ddb_gb": 0.1,                    # datos guardados en DynamoDB
    "s3_gb": 0.05,                    # tamano del frontend
    "s3_peticiones": 2000,
    "cf_gb": 0.05,                    # trafico del sitio
    "cf_peticiones": 2000,
    "r53_consultas": 500,
    "cw_metricas": 3,                 # VotosRegistrados, PuntajeAcumulado, VotosFallidos
    "cw_logs_gb": 0.2,
    "sns_topics": 1,
    "ec2_horas": 730,
}


def linea(servicio: str, concepto: str, cantidad: float, unit: str, usd_unit: float,
          gratis: float = 0.0, nota: str = "") -> dict:
    """Calcula el costo de una linea, descontando el free tier."""
    if gratis > 0:
        cantidad = max(0.0, cantidad - gratis)
    mensual = round(cantidad * usd_unit, 4)
    return {
        "servicio": servicio, "concepto": concepto, "unidad": unit,
        "cantidad": cantidad, "usd_unitario": usd_unit, "usd_mensual": mensual, "nota": nota,
    }


def construir(ec2_encendida: bool) -> tuple[list[dict], float]:
    lineas: list[dict] = []
    L = lineas.append

    # --- Maquina virtual -------------------------------------------------------
    if ec2_encendida:
        L(linea("Amazon EC2", "Instancia t3.micro (Linux) encendida 24/7", VOL["ec2_horas"], "hora",
                PRECIO["ec2_t3_micro_h"], nota="730 h/mes"))
    else:
        L(linea("Amazon EC2", "Instancia t3.micro APAGADA", 0, "hora", PRECIO["ec2_t3_micro_h"],
                nota="El PDF permite dejarla apagada: no se cobra la instancia."))
    L(linea("Amazon EBS", "Volumen gp3 de 8 GB", 8, "GB-mes", PRECIO["ebs_gp3_gb_mes"],
            nota="Se cobra aunque la maquina este apagada."))
    L(linea("Amazon VPC", "IP elastica asociada", VOL["ec2_horas"], "hora", PRECIO["eip_h"],
            nota="Liberarla con `aws ec2 release-address` ahorra 3,65 USD/mes."))

    # --- Lambda ----------------------------------------------------------------
    invocaciones = VOL["votos_mes"] + VOL["lecturas_mes"]
    gb_s = invocaciones * VOL["lambda_duracion_s"] * VOL["lambda_memoria_gb"]
    L(linea("AWS Lambda", "Peticiones a la Lambda", invocaciones, "peticion",
            PRECIO["lambda_req"], FREE["lambda_req"],
            "El free tier cubre 1 M de peticiones al mes."))
    L(linea("AWS Lambda", "Tiempo de ejecucion (GB-segundos)", gb_s, "GB-s",
            PRECIO["lambda_gb_s"], FREE["lambda_gb_s"],
            "El free tier cubre 400 000 GB-segundos al mes."))

    # --- API Gateway -----------------------------------------------------------
    L(linea("Amazon API Gateway", "Peticiones a la HTTP API", invocaciones, "peticion",
            PRECIO["apigw_http_req"], FREE["apigw_http_req"],
            "La HTTP API no cobra el primer millon de peticiones al mes."))

    # --- DynamoDB --------------------------------------------------------------
    L(linea("Amazon DynamoDB", "Escrituras", VOL["votos_mes"], "WRU",
            PRECIO["dynamodb_wru"], 0, "Tabla de votos, en modo on-demand."))
    L(linea("Amazon DynamoDB", "Lecturas", VOL["lecturas_mes"], "RRU",
            PRECIO["dynamodb_rru"], 0, "Consultas de resultados y actividad."))
    L(linea("Amazon DynamoDB", "Almacenamiento", VOL["ddb_gb"], "GB-mes",
            PRECIO["dynamodb_gb_h"] * 730, 0, "0,1 GB durante 730 horas."))

    # --- S3 --------------------------------------------------------------------
    L(linea("Amazon S3", "Almacenamiento del frontend", VOL["s3_gb"], "GB-mes",
            PRECIO["s3_gb_mes"], FREE["s3_gb_mes"], "El free tier cubre 5 GB."))
    L(linea("Amazon S3", "Peticiones al bucket", VOL["s3_peticiones"], "peticion",
            PRECIO["s3_put_req"], FREE["s3_put_req"], "Subidas y lecturas de archivos."))

    # --- CloudFront ------------------------------------------------------------
    L(linea("Amazon CloudFront", "Transferencia hacia el navegador", VOL["cf_gb"], "GB",
            PRECIO["cf_gb"], FREE["cf_gb"], "El free tier cubre 1 TB al mes."))
    L(linea("Amazon CloudFront", "Peticiones HTTPS", VOL["cf_peticiones"], "peticion",
            PRECIO["cf_req"], FREE["cf_req"], "El free tier cubre 10 M al mes."))

    # --- Route 53 --------------------------------------------------------------
    L(linea("Amazon Route 53", "Zona alojada del dominio", 1, "zona-mes",
            PRECIO["r53_zona_mes"], 0, "La zona ya incluye 1 M de consultas al mes."))
    L(linea("Amazon Route 53", "Consultas DNS", VOL["r53_consultas"], "consulta",
            PRECIO["r53_query"], FREE["r53_query"], "Incluidas en el costo de la zona."))

    # --- CloudWatch ------------------------------------------------------------
    L(linea("Amazon CloudWatch", "Metricas propias del proyecto", VOL["cw_metricas"], "metrica",
            PRECIO["cw_metrica_mes"], 0, "Las metricas nativas de Lambda no se cobran."))
    L(linea("Amazon CloudWatch", "Almacenamiento de logs", VOL["cw_logs_gb"], "GB-mes",
            PRECIO["cw_logs_gb_mes"], 0, "Retencion de 14 dias."))

    # --- SNS y ACM -------------------------------------------------------------
    L(linea("Amazon SNS", "Topic de notificaciones de alarmas", VOL["sns_topics"], "topic-mes",
            PRECIO["sns_topic_mes"], 0, "Se puede eliminar si no se quiere notificar."))
    L(linea("AWS Certificate Manager", "Certificado gestionado", 1, "certificado",
            PRECIO["acm_cert"], FREE["acm_cert"], "Gratis con ACM."))

    total = round(sum(l["usd_mensual"] for l in lineas), 2)
    return lineas, total


def tabla_md(lineas: list[dict], total: float) -> str:
    ancho = max(len(l["concepto"]) for l in lineas)
    filas = ["| Servicio | Concepto | Cantidad | USD unitario | USD/mes |",
             "|---|---|---:|---:|---:|"]
    for l in lineas:
        filas.append(f"| {l['servicio']} | {l['concepto']} | {l['cantidad']:,.0f} | "
                     f"{l['usd_unitario']:.8f} | {l['usd_mensual']:.4f} |")
    filas += ["", f"**Total: ${total:.2f} USD al mes**"]
    return "\n".join(filas)


def main() -> int:
    lineas_apagada, total_apagada = construir(ec2_encendida=False)
    lineas_encendida, total_encendida = construir(ec2_encendida=True)

    # Escenario mas barato: maquina apagada y sin IP elastica reservada.
    total_minimo = round(total_apagada - 3.65, 2)

    DOCS.mkdir(parents=True, exist_ok=True)
    resumen = {
        "region": REGION,
        "precios_unitarios": PRECIO,
        "free_tier_aplicado": FREE,
        "volumenes_mensuales": VOL,
        "escenarios": {
            "maquina_apagada_con_ip_elastica": {"total_usd_mes": total_apagada, "lineas": lineas_apagada},
            "maquina_apagada_sin_ip_elastica": {"total_usd_mes": total_minimo},
            "maquina_encendida_24_7": {"total_usd_mes": total_encendida, "lineas": lineas_encendida},
        },
    }
    (DOCS / "estimacion-costos.json").write_text(
        json.dumps(resumen, indent=2, ensure_ascii=False))

    ancho = max(len(l["concepto"]) for l in lineas_apagada)
    print(f"\n=== PRESUPUESTO MENSUAL ({REGION}) ===\n")
    print(f"{'Servicio':22s} {'Concepto':{ancho}s} {'Cant':>9s} {'USD/u':>13s} {'USD/mes':>9s}")
    print("-" * (22 + ancho + 36))
    for l in lineas_apagada:
        print(f"{l['servicio']:22s} {l['concepto']:{ancho}s} {l['cantidad']:>9,.0f} "
              f"{l['usd_unitario']:>13.8f} {l['usd_mensual']:>9.4f}")
    print("-" * (22 + ancho + 36))
    print(f"{'TOTAL con la maquina APAGADA (como queda)':58s} {total_apagada:>9.2f} USD/mes")
    print(f"{'TOTAL con la maquina APAGADA y sin IP elastica':58s} {total_minimo:>9.2f} USD/mes")
    print(f"{'TOTAL con la maquina ENCENDIDA 24/7':58s} {total_encendida:>9.2f} USD/mes")

    md = [
        "# Estimacion de costos (calculada con `scripts/costos/estimar-costos.py`)",
        "",
        f"Region: **{REGION}**. Volumen estimado: {VOL['votos_mes']} votos y "
        f"{VOL['lecturas_mes']} consultas al mes.",
        "",
        "## Escenario recomendado: la maquina apagada",
        "",
        tabla_md(lineas_apagada, total_apagada),
        "",
        "## Escenario mas barato (sin IP elastica reservada)",
        "",
        f"**Total: ${total_minimo:.2f} USD al mes** (se libera la IP elastica de la maquina)",
        "",
        "## Escenario con la maquina encendida 24/7",
        "",
        tabla_md(lineas_encendida, total_encendida),
        "",
        "## Decisiones de ahorro que se tomaron",
        "",
        "| Decision | Ahorro aproximado |",
        "|---|---|",
        "| No crear NAT Gateway (la Lambda no lo necesita) | ~32 USD/mes |",
        "| No crear RDS ni usar bases de datos gestionadas | ~25 USD/mes |",
        "| DynamoDB en modo on-demand (se cobra por peticion, no por capacidad) | ~20 USD/mes |",
        "| Lambda, API Gateway, S3 y CloudFront dentro del free tier | ~10 USD/mes |",
        "| Instancia t3.micro en vez de t3.small | ~7 USD/mes |",
        "| Logs con retencion de 14 dias en vez de 90 | ~3 USD/mes |",
        "| Multi-AZ desactivado (no es necesario para este volumen) | ~15 USD/mes |",
        "| La maquina apagada la mayor parte del mes | ~7,59 USD/mes |",
        "",
        "## Como tomar el screenshot de la calculadora",
        "",
        "1. Entra en <https://calculator.aws> con la cuenta `914800441079`.",
        "2. En *Region*, elige **US East (N. Virginia) / us-east-1**.",
        "3. Anade **Amazon EC2**: instancia `t3.micro`, sistema operativo Ubuntu, "
        "720 h/mes. Anade tambien **Amazon EBS** (8 GB gp3) y **Amazon VPC** "
        "(1 IP elastica).",
        "4. Anade **AWS Lambda**: 1.000 invocaciones al mes, memoria 512 MB, "
        "duracion 0,3 s.",
        "5. Anade **Amazon DynamoDB**: modo on-demand, 500 escrituras y 1.000 "
        "lecturas al mes.",
        "6. Anade **Amazon API Gateway** (tipo HTTP API): 1.000 peticiones al mes.",
        "7. Anade **Amazon S3** (1 GB de almacenamiento y 2.000 peticiones), "
        "**Amazon CloudFront** (0,05 GB y 2.000 peticiones) y **Amazon Route 53** "
        "(1 zona alojada).",
        "8. Anade **Amazon CloudWatch** (3 metricas personalizadas y 0,2 GB de logs) "
        "y **Amazon SNS** (1 topic).",
        "9. El total debe quedar alrededor de **6 USD/mes** (maquina apagada). "
        "Si el total del panel web no coincide, compara el panel con la tabla de "
        "arriba: la diferencia suele ser que CloudFront y Route 53 cobran por "
        "el uso real y aqui se asumio un volumen muy bajo.",
        "",
        "Sustituye este paso por el pantallazo del resultado y adjuntalo al "
        "documento tecnico.",
    ]
    (DOCS / "estimacion-costos.md").write_text("\n".join(md) + "\n")
    print(f"\n[OK] escritos {DOCS/'estimacion-costos.md'} y {DOCS/'estimacion-costos.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
