"""Publicacion de metricas propias en CloudWatch.

Dos metricas del proyecto (namespace `EncuestaCloud`):
    - VotosRegistrados : Count (votos creados) + Sum (puntaje total)
    - VotosFallidos    : Count (votos rechazados por validacion)

Las metricas NATIVAS de Lambda (Invocations, Errors, Duration, Throttles) las
publica AWS solo y por eso no se cobran. Las propias si se cobran (0,30 USD por
metrica al mes), por lo que se mantienen en dos: son las que dan sentido de
negocio al tablero.
"""

from __future__ import annotations

import logging
import os

import boto3

log = logging.getLogger("encuesta.metricas")

NAMESPACE = os.getenv("CW_NAMESPACE", "EncuestaCloud")
_cloudwatch = boto3.client("cloudwatch")


def voto_registrado(puntaje: int) -> None:
    """Suma un voto valido: Count 1 y el puntaje en la metrica Sum."""
    try:
        _cloudwatch.put_metric_data(
            Namespace=NAMESPACE,
            MetricData=[
                {
                    "MetricName": "VotosRegistrados",
                    "Dimensions": [{"Name": "Servicio", "Value": "encuesta-api"}],
                    "Unit": "Count",
                    "Value": 1,
                },
                {
                    "MetricName": "PuntajeAcumulado",
                    "Dimensions": [{"Name": "Servicio", "Value": "encuesta-api"}],
                    "Unit": "Count",
                    "Value": puntaje,
                },
            ],
        )
    except Exception:  # pragma: no cover - nunca debe romper un voto
        log.warning("no se pudieron publicar las metricas del voto", exc_info=True)


def voto_fallido(motivo: str) -> None:
    """Cuenta un voto rechazado por validacion."""
    try:
        _cloudwatch.put_metric_data(
            Namespace=NAMESPACE,
            MetricData=[
                {
                    "MetricName": "VotosFallidos",
                    "Dimensions": [{"Name": "Servicio", "Value": "encuesta-api"}],
                    "Unit": "Count",
                    "Value": 1,
                }
            ],
        )
    except Exception:  # pragma: no cover
        log.warning("no se pudo publicar la metrica de voto fallido", exc_info=True)
