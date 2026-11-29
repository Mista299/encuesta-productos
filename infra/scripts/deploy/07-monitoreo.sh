#!/usr/bin/env bash
# =============================================================================
# 07-monitoreo.sh — Alarmas, topic de notificaciones y tablero de CloudWatch.
#
# Requisito del PDF: "Configurar metricas basicas en CloudWatch o herramienta
# equivalente".
#
# Que se mide:
#   - Metricas NATIVAS de Lambda (Invocations, Errors, Throttles, Duration):
#     AWS las publica solo y no cuestan dinero.
#   - Metricas PROPIAS del proyecto (namespace EncuestaCloud):
#     VotosRegistrados, PuntajeAcumulado y VotosFallidos.
#
# Las alarmas apuntan a un topic SNS para poder notificar por correo. Sin el
# topic, las alarmas se ven en la consola pero no avisan a nadie.
# =============================================================================
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

TOPIC_NAME="${PROJECT}-alarmas"

# ------------------------------------------------------------ Topic de SNS
log "07.1 Topic SNS para las notificaciones"
TOPIC_ARN="$(aws sns list-topics --query "Topics[?TopicName=='${TOPIC_NAME}'].TopicArn" --output text 2>/dev/null | grep -v '^None$' || true)"
if [ -z "$TOPIC_ARN" ]; then
  TOPIC_ARN="$(aws sns create-topic --name "$TOPIC_NAME" \
    --tags "Key=Project,Value=${TAG_PROJECT}" "Key=Owner,Value=${TAG_OWNER}" \
    --query 'TopicArn' --output text)"
  ok "topic creado: ${TOPIC_ARN}"
else
  skip "topic ya existe: ${TOPIC_ARN}"
fi

# ------------------------------------------------------------------ Alarmas
log "07.2 Alarmas"
crear_alarma() { # crear_alarma <nombre> <namespace> <metrica> <umbral> <descripcion> [estadistica]
  local nombre="$1" ns="$2" metrica="$3" umbral="$4" desc="$5" stat="${6:-Sum}"
  if aws cloudwatch describe-alarms --alarm-names "$nombre" --region "$REGION" \
       --query 'MetricAlarms[0].AlarmName' --output text 2>/dev/null | grep -q "$nombre"; then
    skip "alarma ${nombre}"
    return
  fi
  aws cloudwatch put-metric-alarm --region "$REGION" \
    --alarm-name "$nombre" \
    --alarm-description "$desc" \
    --namespace "$ns" \
    --metric-name "$metrica" \
    --dimensions "Name=FunctionName,Value=${LAMBDA_API_NAME}" \
    --statistic "$stat" \
    --period 300 --evaluation-periods 1 \
    --threshold "$umbral" \
    --comparison-operator "GreaterThanOrEqualToThreshold" \
    --treat-missing-data "notBreaching" \
    --alarm-actions "$TOPIC_ARN" \
    --ok-actions "$TOPIC_ARN" >/dev/null
  ok "alarma ${nombre} (${ns}/${metrica} >= ${umbral})"
}

# Errores de la Lambda de la API
crear_alarma "LambdaErrores" "AWS/Lambda" "Errors" 1 \
  "La Lambda de la API lanzo errores. Revisar /aws/lambda/${LAMBDA_API_NAME}."

# Throttles (la Lambda esta recibiendo mas peticiones de las que puede atender)
crear_alarma "LambdaThrottles" "AWS/Lambda" "Throttles" 1 \
  "La Lambda esta siendo limitada. Considerar mas memoria o mas concurrencia reservada."

# Latencia alta (percentil 95)
aws cloudwatch put-metric-alarm --region "$REGION" \
  --alarm-name "LambdaLatenciaAlta" \
  --alarm-description "El percentil 95 de duracion supera 3 segundos: la API responde lento." \
  --namespace "AWS/Lambda" --metric-name "Duration" \
  --dimensions "Name=FunctionName,Value=${LAMBDA_API_NAME}" \
  --extended-statistic "p95" --period 300 --evaluation-periods 1 \
  --threshold 3000 --comparison-operator "GreaterThanThreshold" \
  --treat-missing-data "notBreaching" \
  --alarm-actions "$TOPIC_ARN" --ok-actions "$TOPIC_ARN" >/dev/null 2>&1 \
  && ok "alarma LambdaLatenciaAlta (p95 > 3000 ms)" || skip "alarma LambdaLatenciaAlta"

# Errores de la Lambda de catalogo
if aws cloudwatch describe-alarms --alarm-names "CatalogoErrores" --region "$REGION" \
     --query 'MetricAlarms[0].AlarmName' --output text 2>/dev/null | grep -q "CatalogoErrores"; then
  skip "alarma CatalogoErrores"
else
  aws cloudwatch put-metric-alarm --region "$REGION" \
    --alarm-name "CatalogoErrores" \
    --alarm-description "La Lambda que procesa los catalogos subidos a S3 fallo." \
    --namespace "AWS/Lambda" --metric-name "Errors" \
    --dimensions "Name=FunctionName,Value=${LAMBDA_CATALOGO_NAME}" \
    --statistic Sum --period 300 --evaluation-periods 1 --threshold 1 \
    --comparison-operator "GreaterThanOrEqualToThreshold" \
    --treat-missing-data "notBreaching" \
    --alarm-actions "$TOPIC_ARN" --ok-actions "$TOPIC_ARN" >/dev/null
  ok "alarma CatalogoErrores"
fi

# Demasiados votos rechazados (posible abuso o cliente roto)
if aws cloudwatch describe-alarms --alarm-names "VotosFallidos" --region "$REGION" \
     --query 'MetricAlarms[0].AlarmName' --output text 2>/dev/null | grep -q "VotosFallidos"; then
  skip "alarma VotosFallidos"
else
  aws cloudwatch put-metric-alarm --region "$REGION" \
    --alarm-name "VotosFallidos" \
    --alarm-description "Muchos votos rechazados en 5 minutos: puede ser un cliente roto o un abuso." \
    --namespace "$CW_NAMESPACE" --metric-name "VotosFallidos" \
    --dimensions "Name=Servicio,Value=encuesta-api" \
    --statistic Sum --period 300 --evaluation-periods 1 --threshold 20 \
    --comparison-operator "GreaterThanOrEqualToThreshold" \
    --treat-missing-data "notBreaching" \
    --alarm-actions "$TOPIC_ARN" --ok-actions "$TOPIC_ARN" >/dev/null
  ok "alarma VotosFallidos"
fi

# ----------------------------------------------------------------- Tablero
log "07.3 Tablero ${DASHBOARD_NAME}"
cat > /tmp/opencode/dashboard.json <<EOF
{
  "widgets": [
    {
      "type": "metric", "x": 0, "y": 0, "width": 12, "height": 6,
      "properties": {
        "title": "Invocaciones de la API (5 min)",
        "region": "${REGION}",
        "metrics": [
          ["AWS/Lambda", "Invocations", "FunctionName", "${LAMBDA_API_NAME}"],
          ["AWS/Lambda", "Errors", "FunctionName", "${LAMBDA_API_NAME}"]
        ],
        "view": "timeSeries", "stat": "Sum", "period": 300
      }
    },
    {
      "type": "metric", "x": 12, "y": 0, "width": 12, "height": 6,
      "properties": {
        "title": "Duracion de la invocacion (promedio y p95)",
        "region": "${REGION}",
        "metrics": [
          ["AWS/Lambda", "Duration", "FunctionName", "${LAMBDA_API_NAME}"]
        ],
        "view": "timeSeries", "stat": "Average", "period": 300
      }
    },
    {
      "type": "metric", "x": 0, "y": 6, "width": 12, "height": 6,
      "properties": {
        "title": "Votos registrados y votos fallidos",
        "region": "${REGION}",
        "metrics": [
          ["${CW_NAMESPACE}", "VotosRegistrados", "Servicio", "encuesta-api"],
          ["${CW_NAMESPACE}", "VotosFallidos", "Servicio", "encuesta-api"]
        ],
        "view": "timeSeries", "stat": "Sum", "period": 300
      }
    },
    {
      "type": "metric", "x": 12, "y": 6, "width": 12, "height": 6,
      "properties": {
        "title": "Consumo de DynamoDB (tabla de votos)",
        "region": "${REGION}",
        "metrics": [
          ["AWS/DynamoDB", "ConsumedWriteCapacityUnits", "TableName", "${TABLE_VOTOS}"],
          ["AWS/DynamoDB", "ConsumedReadCapacityUnits", "TableName", "${TABLE_VOTOS}"]
        ],
        "view": "timeSeries", "stat": "Sum", "period": 300
      }
    }
  ]
}
EOF
aws cloudwatch put-dashboard --region "$REGION" --dashboard-name "$DASHBOARD_NAME" \
  --dashboard-body file:///tmp/opencode/dashboard.json >/dev/null
ok "tablero creado con 4 widgets"

log "07.4 Estado"
aws cloudwatch describe-alarms --region "$REGION" \
  --query "MetricAlarms[?contains(AlarmName, '${PROJECT}') || contains(AlarmName, 'Lambda') || contains(AlarmName, 'Catalogo') || contains(AlarmName, 'Votos')].{Alarma:AlarmName,Estado:StateValue,Umbral:Threshold}" --output table
aws cloudwatch list-dashboards --region "$REGION" --query "DashboardEntries[?DashboardName=='${DASHBOARD_NAME}'].{Tablero:DashboardName}" --output table

# Publica una primera datapoint de las metricas propias para que el tablero
# no arranque vacio (y para tener evidencia real de las metricas).
log "07.5 Primera datapoint de las metricas propias"
aws cloudwatch put-metric-data --region "$REGION" --namespace "$CW_NAMESPACE" \
  --metric-data "{\"MetricName\":\"VotosRegistrados\",\"Value\":0,\"Unit\":\"Count\",\"Dimensions\":[{\"Name\":\"Servicio\",\"Value\":\"encuesta-api\"}]}" \
  --metric-data "{\"MetricName\":\"PuntajeAcumulado\",\"Value\":0,\"Unit\":\"Count\",\"Dimensions\":[{\"Name\":\"Servicio\",\"Value\":\"encuesta-api\"}]}" \
  --metric-data "{\"MetricName\":\"VotosFallidos\",\"Value\":0,\"Unit\":\"Count\",\"Dimensions\":[{\"Name\":\"Servicio\",\"Value\":\"encuesta-api\"}]}" >/dev/null
ok "datapoints iniciales publicados en el namespace ${CW_NAMESPACE}"
