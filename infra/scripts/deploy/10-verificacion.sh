#!/usr/bin/env bash
# =============================================================================
# 10-verificacion.sh — Comprobacion de que TODO el sistema responde.
#
# Se ejecuta al final del despliegue y sirve como evidencia de que el
# proyecto esta funcionando de punta a punta. Cada comprobacion imprime
# [OK] o [X]; al final da el resumen.
# =============================================================================
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
API_URL="$(aws apigatewayv2 get-apis --region "$REGION" \
  --query "Items[?Name=='${HTTP_API_NAME}'].ApiEndpoint" --output text)"
CF_DOMAIN="$(aws cloudfront list-distributions --query \
  "DistributionList.Items[?Comment=='${DISTRIBUTION_COMMENT}'].DomainName" --output text)"
DIST_ID="$(aws cloudfront list-distributions --query \
  "DistributionList.Items[?Comment=='${DISTRIBUTION_COMMENT}'].Id" --output text)"
SITIO="https://${CF_DOMAIN}"

fallos=0
comprobar() { # comprobar <etiqueta> <valor_esperado> <valor_real>
  # La comparacion no distingue mayusculas: la CLI devuelve "True" o "true"
  # segun el servicio.
  if [ "$(echo "$2" | tr 'A-Z' 'a-z')" = "$(echo "$3" | tr 'A-Z' 'a-z')" ]; then
    printf '    \033[1;32m[OK]\033[0m %-52s %s\n' "$1" "$3"
  else
    printf '    \033[1;31m[X]\033[0m  %-52s esperado=%s real=%s\n' "$1" "$2" "$3"
    fallos=$((fallos + 1))
  fi
}

log "10.1 Red"
comprobar "VPC del proyecto" "1" "$(aws ec2 describe-vpcs --region "$REGION" \
  --filters "Name=tag:Name,Values=${VPC_NAME}" --query 'length(Vpcs[])' --output text)"
comprobar "Subred publica" "1" "$(aws ec2 describe-subnets --region "$REGION" \
  --filters "Name=tag:Name,Values=${SUBNET_PUB_NAME}" --query 'length(Subnets[])' --output text)"
comprobar "Subredes privadas" "2" "$(aws ec2 describe-subnets --region "$REGION" \
  --filters "Name=tag:Name,Values=${PROJECT}-private-*" --query 'length(Subnets[])' --output text)"

log "10.2 Almacenamiento"
comprobar "Bucket S3 privado" "true" "$(aws s3api get-public-access-block --bucket "$BUCKET_NAME" \
  --query 'PublicAccessBlockConfiguration.BlockPublicAcls' --output text)"
comprobar "Versionado del bucket" "Enabled" "$(aws s3api get-bucket-versioning --bucket "$BUCKET_NAME" \
  --query 'Status' --output text)"
comprobar "Tabla de votos" "1" "$(aws dynamodb describe-table --region "$REGION" \
  --table-name "$TABLE_VOTOS" --query 'Table.TableStatus' --output text | grep -c ACTIVE)"
comprobar "Tabla de catalogo" "1" "$(aws dynamodb describe-table --region "$REGION" \
  --table-name "$TABLE_CATALOGO" --query 'Table.TableStatus' --output text | grep -c ACTIVE)"

log "10.3 Computo"
comprobar "Lambda de la API" "1" "$(aws lambda get-function --region "$REGION" \
  --function-name "$LAMBDA_API_NAME" --query 'Configuration.FunctionName' --output text | grep -c .)"
comprobar "Lambda del catalogo" "1" "$(aws lambda get-function --region "$REGION" \
  --function-name "$LAMBDA_CATALOGO_NAME" --query 'Configuration.FunctionName' --output text | grep -c .)"
comprobar "Notificacion de S3 a la Lambda" "1" "$(aws s3api get-bucket-notification-configuration \
  --bucket "$BUCKET_NAME" --query 'length(LambdaFunctionConfigurations[])' --output text)"

log "10.4 API (formulario -> API -> almacenamiento -> respuesta)"
comprobar "GET /salud responde 200" "200" "$(curl -s -o /dev/null -w '%{http_code}' "${API_URL}/salud")"
comprobar "El cuerpo de /salud es el esperado" "ok" "$(curl -s "${API_URL}/salud" | python3 -c "import sys,json; print(json.load(sys.stdin)['status'])")"

VOTO="$(curl -s -X POST "${API_URL}/votos" -H 'Content-Type: application/json' \
  -d '{"producto":"Producto de verificacion","puntaje":4,"comentario":"prueba automatica"}')"
comprobar "POST /votos responde 201" "201" "$(curl -s -o /dev/null -w '%{http_code}' -X POST "${API_URL}/votos" \
  -H 'Content-Type: application/json' -d '{"producto":"Otro producto","puntaje":3}')"
comprobar "El voto devuelve identificador" "True" "$(echo "$VOTO" | python3 -c "import sys,json; d=json.load(sys.stdin); print(bool(d.get('votoId')))")"
comprobar "GET /votos responde 200" "200" "$(curl -s -o /dev/null -w '%{http_code}' "${API_URL}/votos")"
comprobar "GET /resultados responde 200" "200" "$(curl -s -o /dev/null -w '%{http_code}' "${API_URL}/resultados")"
comprobar "GET /catalogo responde 200" "200" "$(curl -s -o /dev/null -w '%{http_code}' "${API_URL}/catalogo")"
comprobar "Un voto invalido responde 422" "422" "$(curl -s -o /dev/null -w '%{http_code}' -X POST "${API_URL}/votos" \
  -H 'Content-Type: application/json' -d '{"producto":"X","puntaje":99}')"

log "10.5 CORS (el navegador del frontend debe poder llamar la API)"
ORIGEN="https://${CF_DOMAIN}"
comprobar "Preflight con el origen del frontend" "$ORIGEN" "$(curl -s -i -X OPTIONS "${API_URL}/votos" \
  -H "Origin: ${ORIGEN}" -H 'Access-Control-Request-Method: POST' | grep -i 'access-control-allow-origin' | tr -d '\r' | awk '{print $2}')"

log "10.6 Frontend publicado en CloudFront"
comprobar "El sitio responde 200" "200" "$(curl -s -o /dev/null -w '%{http_code}' "${SITIO}")"
comprobar "El HTML responde 200" "200" "$(curl -s -o /dev/null -w '%{http_code}' "${SITIO}/index.html")"
comprobar "El CSS responde 200" "200" "$(curl -s -o /dev/null -w '%{http_code}' "${SITIO}/css/styles.css")"
comprobar "El JS responde 200" "200" "$(curl -s -o /dev/null -w '%{http_code}' "${SITIO}/js/app.js")"
comprobar "El bucket NO es publico por HTTP" "403" "$(curl -s -o /dev/null -w '%{http_code}' \
  "https://${BUCKET_NAME}.s3.${REGION}.amazonaws.com/index.html")"

log "10.7 Observabilidad"
comprobar "Log group de la API (14 dias)" "14" "$(aws logs describe-log-groups --region "$REGION" \
  --log-group-name-prefix "$LOG_GROUP_API" --query "logGroups[0].retentionInDays" --output text)"
comprobar "Alarmas creadas" "5" "$(aws cloudwatch describe-alarms --region "$REGION" \
  --query "length(MetricAlarms[?contains(AlarmName,'Lambda') || contains(AlarmName,'Catalogo') || contains(AlarmName,'Votos')])" --output text)"
comprobar "Tablero creado" "1" "$(aws cloudwatch list-dashboards --region "$REGION" \
  --query "length(DashboardEntries[?DashboardName=='${DASHBOARD_NAME}'])" --output text)"

log "10.8 Maquina virtual"
INST="$(aws ec2 describe-instances --region "$REGION" \
  --filters "Name=tag:Name,Values=${EC2_NAME}" \
  --query 'Reservations[0].Instances[0].State.Name' --output text)"
comprobar "La instancia existe" "True" "$([ -n "$INST" ] && echo True || echo False)"
ok "estado de la instancia: ${INST} (apagada a proposito: el PDF lo permite)"

log "10.9 Resumen"
if [ "$fallos" -eq 0 ]; then
  printf '\n    \033[1;32m==> TODO CORRECTO: el proyecto esta desplegado y responde\033[0m\n\n'
else
  printf '\n    \033[1;31m==> %s comprobaciones fallaron\033[0m\n\n' "$fallos"
fi
exit "$fallos"
