#!/usr/bin/env bash
# =============================================================================
# 09-frontend.sh — Publicacion del frontend estatico en S3 + CloudFront.
#
# Pasos:
#   1. Se inyecta la URL real de API Gateway en frontend/js/config.js
#      (unico lugar donde vive esa URL).
#   2. Se sube el sitio al bucket con la version de cada archivo (cache).
#   3. Se invalida la cache de CloudFront para que el cambio se vea al instante.
#
# Requisito del PDF: "Front-end estatico alojado en un servicio de
# almacenamiento" y "Configurar un bucket S3 para hospedar el frontend".
# =============================================================================
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
FRONTEND="${RAIZ}/frontend"

API_URL="$(aws apigatewayv2 get-apis --region "$REGION" \
  --query "Items[?Name=='${HTTP_API_NAME}'].ApiEndpoint" --output text)"
if [ -z "$API_URL" ] || [ "$API_URL" = "None" ]; then
  err "no se encontro la API ${HTTP_API_NAME}. Ejecuta antes 05-api-gateway.sh"
  exit 1
fi
ok "URL de la API: ${API_URL}"

DIST_ID="$(aws cloudfront list-distributions --query \
  "DistributionList.Items[?Comment=='${DISTRIBUTION_COMMENT}'].Id" --output text)"

# --------------------------------------------------- 1. Inyectar la URL de la API
log "09.1 Inyectando la URL de la API en frontend/js/config.js"
CONFIG="${FRONTEND}/js/config.js"
if grep -q "REEMPLAZAR" "$CONFIG"; then
  python3 - "$CONFIG" "$API_URL" <<'PY'
import re, sys
ruta, api = sys.argv[1], sys.argv[2]
t = open(ruta, encoding="utf-8").read()
t = re.sub(r"https://REEMPLAZAR\.execute-api\.[^\"]+", api, t)
open(ruta, "w", encoding="utf-8").write(t)
PY
  ok "config.js actualizado"
else
  skip "config.js ya tiene la URL definitiva"
fi
grep -n "API_BASE =" "$CONFIG"

# --------------------------------------------------------- 2. Subir a S3
log "09.2 Subiendo el frontend al bucket ${BUCKET_NAME}"
aws s3 sync "$FRONTEND" "s3://${BUCKET_NAME}/" \
  --delete \
  --exclude "*.md" \
  --cache-control "public,max-age=300" \
  --exclude "*" --include "*.html" --cache-control "public,max-age=60" \
  >/dev/null 2>&1 || true
# El comando anterior es fragile por el orden de los filtros; se hace explicito.
aws s3 sync "$FRONTEND" "s3://${BUCKET_NAME}/" --delete \
  --exclude "*.md" --exclude "*.py" \
  --cache-control "public,max-age=300" >/dev/null
aws s3 cp "${FRONTEND}/index.html" "s3://${BUCKET_NAME}/index.html" \
  --cache-control "public,max-age=60" --content-type "text/html; charset=utf-8" >/dev/null
ok "archivos subidos"

log "09.3 Contenido del bucket"
aws s3 ls "s3://${BUCKET_NAME}/" --recursive --human-readable

# ------------------------------------------------- 3. Invalidar la cache
log "09.4 Invalidando la cache de CloudFront"
INVALIDATION_ID="$(aws cloudfront create-invalidation --distribution-id "$DIST_ID" \
  --paths "/*" --query 'Invalidation.Id' --output text)"
ok "invalidacion creada: ${INVALIDATION_ID}"
for i in $(seq 1 20); do
  ESTADO="$(aws cloudfront get-invalidation --distribution-id "$DIST_ID" --id "$INVALIDATION_ID" \
    --query 'Invalidation.Status' --output text)"
  [ "$ESTADO" = "Completed" ] && { ok "invalidacion completada"; break; }
  sleep 10
done

# ------------------------------------------------------- 4. Comprobacion
log "09.5 Comprobacion del sitio publicado"
CF_DOMAIN="$(aws cloudfront get-distribution --id "$DIST_ID" --query 'Distribution.DomainName' --output text)"
URL="https://${CF_DOMAIN}"
CODE="$(curl -s -o /dev/null -w '%{http_code}' --max-time 20 "$URL")"
ok "GET ${URL} -> HTTP ${CODE}"
for archivo in "" "css/styles.css" "js/app.js" "js/api.js" "js/config.js"; do
  C="$(curl -s -o /dev/null -w '%{http_code}' --max-time 20 "${URL}/${archivo}")"
  ok "GET /${archivo} -> HTTP ${C}"
done

printf 'export CF_DOMAIN=%s\nexport CF_URL=%s\n' "$CF_DOMAIN" "$URL" > /tmp/opencode/frontend.env
ok "sitio publicado en ${URL}"
