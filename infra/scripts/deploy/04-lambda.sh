#!/usr/bin/env bash
# =============================================================================
# 04-lambda.sh — Funciones Lambda (API y catalogo) + disparador de S3.
#
# Requisito del PDF:
#   - "Desarrollar al menos una funcion Lambda conectada a un evento HTTP
#      (API Gateway o equivalente) O un evento de almacenamiento (ej: subida
#      a S3)". Este proyecto cumple LAS DOS: la API (HTTP) y el catalogo (S3).
#
# Decisiones:
#   - Python 3.12 con SOLO boto3 (incluido en el runtime). Sin dependencias,
#     sin capas, sin pip install: el ZIP pesa unos KB y el arranque en frio es
#     minimo.
#   - Los log groups se crean ANTES que las funciones para poder fijar la
#     retencion en 14 dias (AWS crearia el grupo sin caducidad si no existe).
# =============================================================================
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
BUILD="${RAIZ}/infra/.build"
mkdir -p "$BUILD"

ROLE_API_ARN="$(aws iam get-role --role-name "$ROLE_API_NAME" --query 'Role.Arn' --output text)"
ROLE_CATALOGO_ARN="$(aws iam get-role --role-name "$ROLE_CATALOGO_NAME" --query 'Role.Arn' --output text)"

# ------------------------------------------------------------- Log groups (14 d)
log "04.1 Log groups con retencion de ${LOG_RETENTION_DAYS} dias"
for grupo in "$LOG_GROUP_API" "$LOG_GROUP_CATALOGO" "$LOG_GROUP_EC2"; do
  if aws logs describe-log-groups --region "$REGION" --log-group-name-prefix "$grupo" \
       --query "logGroups[?logGroupName=='$grupo'].logGroupName" --output text | grep -q "$grupo"; then
    skip "log group ${grupo}"
  else
    aws logs create-log-group --region "$REGION" --log-group-name "$grupo" >/dev/null
    ok "log group ${grupo} creado"
  fi
  aws logs put-retention-policy --region "$REGION" --log-group-name "$grupo" \
    --retention-in-days "$LOG_RETENTION_DAYS" >/dev/null
done
ok "retencion de ${LOG_RETENTION_DAYS} dias aplicada"

# ------------------------------------------------------------------- Empaquetado
log "04.2 Empaquetado del codigo"
zip_dir "${RAIZ}/backend/lambda_api"       "${BUILD}/lambda_api.zip"       >/dev/null
zip_dir "${RAIZ}/backend/lambda_catalogo"  "${BUILD}/lambda_catalogo.zip"  >/dev/null
ok "lambda_api.zip       $(du -h "${BUILD}/lambda_api.zip" | cut -f1)"
ok "lambda_catalogo.zip  $(du -h "${BUILD}/lambda_catalogo.zip" | cut -f1)"

# -------------------------------------------------------- Lambda de la API (HTTP)
log "04.3 Lambda ${LAMBDA_API_NAME} (disparador HTTP)"
ENV_API="Variables={TABLA_VOTOS=${TABLE_VOTOS},TABLA_CATALOGO=${TABLE_CATALOGO},CW_NAMESPACE=${CW_NAMESPACE},PYTHONUNBUFFERED=1}"
if aws lambda get-function --region "$REGION" --function-name "$LAMBDA_API_NAME" >/dev/null 2>&1; then
  ok "funcion ya existe: se actualizan codigo y configuracion"
  aws lambda update-function-code --region "$REGION" --function-name "$LAMBDA_API_NAME" \
    --zip-file "fileb://${BUILD}/lambda_api.zip" >/dev/null
  aws lambda update-function-configuration --region "$REGION" --function-name "$LAMBDA_API_NAME" \
    --environment "$ENV_API" --timeout 30 --memory-size 512 \
    --role "$ROLE_API_ARN" \
    --logging-config "LogGroup=${LOG_GROUP_API},LogFormat=JSON" >/dev/null
  ok "funcion actualizada"
else
  aws lambda create-function --region "$REGION" --function-name "$LAMBDA_API_NAME" \
    --runtime python3.12 --handler lambda_api.handler.lambda_handler \
    --role "$ROLE_API_ARN" \
    --zip-file "fileb://${BUILD}/lambda_api.zip" \
    --timeout 30 --memory-size 512 \
    --environment "$ENV_API" \
    --logging-config "LogGroup=${LOG_GROUP_API},LogFormat=JSON" \
    --description "API de la Encuesta de Productos (formulario -> API -> DynamoDB -> respuesta)" >/dev/null
  ok "funcion creada"
fi
aws lambda wait function-updated --region "$REGION" --function-name "$LAMBDA_API_NAME" || true

# ------------------------------------------------- Lambda de catalogo (evento S3)
log "04.4 Lambda ${LAMBDA_CATALOGO_NAME} (disparador de almacenamiento S3)"
ENV_CAT="Variables={BUCKET_CATALOGOS=${BUCKET_NAME},TABLA_CATALOGO=${TABLE_CATALOGO},PYTHONUNBUFFERED=1}"
if aws lambda get-function --region "$REGION" --function-name "$LAMBDA_CATALOGO_NAME" >/dev/null 2>&1; then
  ok "funcion ya existe: se actualizan codigo y configuracion"
  aws lambda update-function-code --region "$REGION" --function-name "$LAMBDA_CATALOGO_NAME" \
    --zip-file "fileb://${BUILD}/lambda_catalogo.zip" >/dev/null
  aws lambda update-function-configuration --region "$REGION" --function-name "$LAMBDA_CATALOGO_NAME" \
    --environment "$ENV_CAT" --timeout 30 --memory-size 256 \
    --role "$ROLE_CATALOGO_ARN" \
    --logging-config "LogGroup=${LOG_GROUP_CATALOGO},LogFormat=JSON" >/dev/null
else
  aws lambda create-function --region "$REGION" --function-name "$LAMBDA_CATALOGO_NAME" \
    --runtime python3.12 --handler lambda_catalogo.handler.lambda_handler \
    --role "$ROLE_CATALOGO_ARN" \
    --zip-file "fileb://${BUILD}/lambda_catalogo.zip" \
    --timeout 30 --memory-size 256 \
    --environment "$ENV_CAT" \
    --logging-config "LogGroup=${LOG_GROUP_CATALOGO},LogFormat=JSON" \
    --description "Procesa catalogos CSV subidos a S3 y los guarda en DynamoDB" >/dev/null
  ok "funcion creada"
fi
aws lambda wait function-updated --region "$REGION" --function-name "$LAMBDA_CATALOGO_NAME" || true

# ------------------------------------------------ Notificacion de S3 -> Lambda
log "04.5 Notificacion del bucket (prefixo ${BUCKET_CATALOG_PREFIX}) -> Lambda"

# El permiso va PRIMERO: S3 valida que la Lambda pueda ser invocada por S3 y,
# si falta, rechaza la configuracion de notificaciones.
aws lambda add-permission --region "$REGION" --function-name "$LAMBDA_CATALOGO_NAME" \
  --statement-id "s3-trigger" --action "lambda:InvokeFunction" \
  --principal "s3.amazonaws.com" \
  --source-arn "arn:aws:s3:::${BUCKET_NAME}" >/dev/null 2>&1 \
  && ok "permiso lambda:InvokeFunction para s3.amazonaws.com" \
  || skip "permiso ya concedido"

aws s3api put-bucket-notification-configuration --bucket "$BUCKET_NAME" --notification-configuration "{
  \"LambdaFunctionConfigurations\": [
    {
      \"Id\": \"catalogo-productos\",
      \"LambdaFunctionArn\": \"arn:aws:lambda:${REGION}:914800441079:function:${LAMBDA_CATALOGO_NAME}\",
      \"Events\": [\"s3:ObjectCreated:*\"],
      \"Filter\": {\"Key\": {\"FilterRules\": [{\"Name\": \"prefix\", \"Value\": \"${BUCKET_CATALOG_PREFIX}\"}]}}
    }
  ]
}" >/dev/null
ok "notificacion configurada (s3:ObjectCreated:* con filtro de prefijo)"

log "04.6 Estado de las funciones"
aws lambda list-functions --region "$REGION" \
  --query "Functions[?starts_with(FunctionName, '${PROJECT}')].{Nombre:FunctionName,Runtime:Runtime,Memoria:MemorySize,Timeout:Timeout,UltimaMod:LastModified}" --output table
