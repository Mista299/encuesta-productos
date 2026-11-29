#!/usr/bin/env bash
# =============================================================================
# 05-api-gateway.sh — API Gateway HTTP API con sus rutas.
#
# Se eligio HTTP API (y no REST API) por una razon practica: REST API cobra
# USD 4.50 por millon de peticiones, HTTP API es gratis hasta el primer
# millon al mes. Para una app academica la diferencia es real.
#
# Se eligio el modo de integracion AWS_PROXY (payload format 2.0): el evento
# que recibe la Lambda es el que ya espera `backend/lambda_api/handler.py`.
#
# CORS: se permite unicamente el dominio de CloudFront (y localhost para
# desarrollo). Asi el navegador no puede llamar la API desde otra pagina.
# =============================================================================
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

ARN_LAMBDA="arn:aws:lambda:${REGION}:914800441079:function:${LAMBDA_API_NAME}"

log "05.1 Creacion de la HTTP API ${HTTP_API_NAME}"
# El origen permitido es el dominio REAL del frontend. Si todavia no existe la
# distribucion de CloudFront (se crea en 06-edge.sh), se usan los dominios de
# desarrollo; el script 09-frontend.sh vuelve a fijar el origen definitivo.
CF_DOMAIN_ACTUAL="$(aws cloudfront list-distributions --query \
  "DistributionList.Items[?Comment=='${PROJECT} frontend'].DomainName" --output text 2>/dev/null | grep -v '^None$' || true)"
ORIGENES='["http://localhost:8000", "http://localhost:8099"'
if [ -n "$CF_DOMAIN_ACTUAL" ]; then
  ORIGENES="${ORIGENES}, \"https://${CF_DOMAIN_ACTUAL}\""
  ok "origen CORS permitido: https://${CF_DOMAIN_ACTUAL}"
fi
ORIGENES="${ORIGENES}]"

API_ID="$(aws apigatewayv2 get-apis --region "$REGION" --query "Items[?Name=='${HTTP_API_NAME}'].ApiId" --output text 2>/dev/null | grep -v '^None$' || true)"
if [ -z "$API_ID" ]; then
  API_ID="$(aws apigatewayv2 create-api --region "$REGION" \
    --name "$HTTP_API_NAME" \
    --protocol-type HTTP \
    --cors-configuration "{
      \"AllowOrigins\": ${ORIGENES},
      \"AllowMethods\": [\"GET\", \"POST\", \"OPTIONS\"],
      \"AllowHeaders\": [\"Content-Type\", \"Authorization\"],
      \"MaxAge\": 3600
    }" \
    --query 'ApiId' --output text)"
  ok "API creada: ${API_ID}"
else
  skip "API ya existe: ${API_ID}"
  # Se actualiza el CORS para que admita el origen vigente del frontend.
  aws apigatewayv2 update-api --region "$REGION" --api-id "$API_ID" \
    --cors-configuration "{
      \"AllowOrigins\": ${ORIGENES},
      \"AllowMethods\": [\"GET\", \"POST\", \"OPTIONS\"],
      \"AllowHeaders\": [\"Content-Type\", \"Authorization\"],
      \"MaxAge\": 3600
    }" >/dev/null
  ok "CORS actualizado con los origenes permitidos"
fi
export API_ID

# Stage con auto-deploy: cada cambio en las rutas se publica solo.
log "05.2 Stage \$default con auto-deploy"
STAGE_ID="$(aws apigatewayv2 get-stages --region "$REGION" --api-id "$API_ID" --query "Stages[?StageName=='\$default'].StageId" --output text 2>/dev/null | grep -v '^None$' || true)"
if [ -z "$STAGE_ID" ]; then
  aws apigatewayv2 create-stage --region "$REGION" --api-id "$API_ID" \
    --stage-name '$default' --auto-deploy >/dev/null
  ok "stage \$default creado con auto-deploy"
else
  skip "stage \$default ya existe"
fi

# Permiso para que API Gateway invoque la Lambda
aws lambda add-permission --region "$REGION" --function-name "$LAMBDA_API_NAME" \
  --statement-id "apigateway-http" --action "lambda:InvokeFunction" \
  --principal "apigateway.amazonaws.com" \
  --source-arn "arn:aws:execute-api:${REGION}:914800441079:${API_ID}/*/*" >/dev/null 2>&1 \
  && ok "permiso lambda:InvokeFunction para apigateway.amazonaws.com" \
  || skip "permiso ya concedido"

# --------------------------------------------------------------- Integracion
log "05.3 Integracion proxy con la Lambda"
INTEG_ID="$(aws apigatewayv2 get-integrations --region "$REGION" --api-id "$API_ID" \
  --query "Items[?IntegrationType=='AWS_PROXY'].IntegrationId" --output text 2>/dev/null | grep -v '^None$' || true)"
if [ -z "$INTEG_ID" ]; then
  INTEG_ID="$(aws apigatewayv2 create-integration --region "$REGION" --api-id "$API_ID" \
    --integration-type AWS_PROXY \
    --integration-uri "$ARN_LAMBDA" \
    --payload-format-version "2.0" \
    --query 'IntegrationId' --output text)"
  ok "integracion AWS_PROXY creada: ${INTEG_ID}"
else
  skip "integracion ya existe: ${INTEG_ID}"
fi
export INTEG_ID

# --------------------------------------------------------------------- Rutas
log "05.4 Rutas"
crear_ruta() { # crear_ruta <metodo> <ruta>
  local metodo="$1" ruta="$2"
  local rid
  rid="$(aws apigatewayv2 get-routes --region "$REGION" --api-id "$API_ID" \
    --query "Items[?RouteKey=='${metodo} ${ruta}'].RouteId" --output text 2>/dev/null | grep -v '^None$' || true)"
  if [ -n "$rid" ]; then
    skip "${metodo} ${ruta}"
    return
  fi
  aws apigatewayv2 create-route --region "$REGION" --api-id "$API_ID" \
    --route-key "${metodo} ${ruta}" --target "integrations/${INTEG_ID}" >/dev/null
  ok "${metodo} ${ruta}"
}

crear_ruta "POST" "/votos"
crear_ruta "GET"  "/votos"
crear_ruta "GET"  "/resultados"
crear_ruta "GET"  "/catalogo"
crear_ruta "GET"  "/salud"

log "05.5 URL del servicio"
API_URL="https://${API_ID}.execute-api.${REGION}.amazonaws.com"
ok "API_URL = ${API_URL}"
echo "$API_URL" > "${RAIZ:-/tmp}/.api_url" 2>/dev/null || true
printf 'export API_URL=%s\nexport API_ID=%s\n' "$API_URL" "$API_ID" > /tmp/opencode/api.env
ok "guardado en /tmp/opencode/api.env"

log "05.6 Rutas registradas"
aws apigatewayv2 get-routes --region "$REGION" --api-id "$API_ID" \
  --query 'Items[].{Ruta:RouteKey,Metodo:RouteKey}' --output table
