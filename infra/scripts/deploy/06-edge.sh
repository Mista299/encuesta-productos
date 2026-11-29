#!/usr/bin/env bash
# =============================================================================
# 06-edge.sh — Capa de entrada publica: ACM + Route 53 + CloudFront (OAC).
#
# Por que esta cadena y no "subir el HTML a S3 y ya":
#   - El bucket queda PRIVADO (BlockPublicAccess). S3 entrega el archivo a
#     CloudFront mediante Origin Access Control, y CloudFront lo sirve al
#     navegador. Nadie puede leer el bucket directamente.
#   - HTTPS con certificado gestionado por AWS (sin costo).
#   - El contenido estatico se cachea en el edge: el sitio abre rapido y
#     S3 recibe menos peticiones.
#   - Route 53 aporta el dominio propio, que es lo que pide el PDF
#     ("componente de red y seguridad, con dominio").
#
# El bucket solo admite peticiones del rol de CloudFront (OAC): no hay
# lectura publica posible.
# =============================================================================
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

# ------------------------------------------------------- Origin Access Control
log "06.1 Origin Access Control (OAC)"
OAC_ID="$(aws cloudfront list-origin-access-controls --query \
  "OriginAccessControlList.Items[?Name=='${PROJECT}-oac'].Id" --output text 2>/dev/null | grep -v '^None$' || true)"
if [ -z "$OAC_ID" ]; then
  OAC_ID="$(aws cloudfront create-origin-access-control --origin-access-control-config \
    "Name=${PROJECT}-oac,Description=Acceso de CloudFront al bucket privado del frontend,OriginAccessControlOriginType=s3,SigningBehavior=always,SigningProtocol=sigv4" \
    --query 'OriginAccessControl.Id' --output text)"
  ok "OAC creado: ${OAC_ID}"
else
  skip "OAC ya existe: ${OAC_ID}"
fi
export OAC_ID

# Politica del bucket: con Origin Access Control (OAC) el acceso lo concede
# el SERVICIO de CloudFront, firmado con SigV4 y acotado a ESTA distribucion
# mediante AWS:SourceArn. Asi S3 sigue siendo totalmente privado.
#
# La politica depende del Id de la distribucion, asi que se aplica DESPUES de
# crear la distribucion (paso 06.7). Si la distribucion ya existe, se aplica
# de inmediato.
aplicar_politica_bucket() { # aplicar_politica_bucket <distribution-id>
  local dist="$1"
  cat > /tmp/opencode/bucket_policy.json <<EOF
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "PermitirCloudFrontOAC",
      "Effect": "Allow",
      "Principal": {"Service": "cloudfront.amazonaws.com"},
      "Action": "s3:GetObject",
      "Resource": "arn:aws:s3:::${BUCKET_NAME}/*",
      "Condition": {"StringEquals": {"AWS:SourceArn": "arn:aws:cloudfront::914800441079:distribution/${dist}"}}
    }
  ]
}
EOF
  aws s3api put-bucket-policy --bucket "$BUCKET_NAME" --policy file:///tmp/opencode/bucket_policy.json >/dev/null
  ok "politica del bucket: solo CloudFront puede leer, acotado a ${dist}"
}

log "06.2 Politica del bucket (solo CloudFront, acotado a esta distribucion)"
DIST_PREVIA="$(aws cloudfront list-distributions --query \
  "DistributionList.Items[?Comment=='${DISTRIBUTION_COMMENT}'].Id" --output text 2>/dev/null | grep -v '^None$' || true)"
if [ -n "$DIST_PREVIA" ]; then
  aplicar_politica_bucket "$DIST_PREVIA"
else
  skip "se aplicara en 06.7, cuando exista la distribucion"
fi

# ------------------------------------------------------------------ Route 53
log "06.3 Zona alojada de Route 53 ${HOSTED_ZONE_NAME}"
ZONE_ID="$(aws route53 list-hosted-zones-by-name --dns-name "${HOSTED_ZONE_NAME}." \
  --query 'HostedZones[0].Id' --output text 2>/dev/null | grep -v '^None$' || true)"
if [ -z "$ZONE_ID" ]; then
  # La CLI v2.36 usa --name (en versiones anteriores era --dns-name).
  ZONE_ID="$(aws route53 create-hosted-zone --name "${HOSTED_ZONE_NAME}." \
    --caller-reference "${PROJECT}-$(date +%s)" \
    --hosted-zone-config "Comment=Zona del proyecto Encuesta de Productos" \
    --query 'HostedZone.Id' --output text)"
  ok "zona creada: ${ZONE_ID}"
else
  skip "zona ya existe: ${ZONE_ID}"
fi
# El Id viene como /hostedzone/Z... ; la CLI lo acepta en ambos formatos pero
# las llamadas siguientes lo necesitan limpio.
ZONE_ID="${ZONE_ID#/hostedzone/}"
export ZONE_ID

NS=$(aws route53 list-resource-record-sets --hosted-zone-id "$ZONE_ID" \
  --query "ResourceRecordSets[?Type=='NS'].ResourceRecords[0].Value" --output text)
ok "nameservers del dominio: ${NS}"

# ------------------------------------------------------------------ CloudFront
log "06.7 Distribucion CloudFront"
DIST_ID="$(aws cloudfront list-distributions --query \
  "DistributionList.Items[?Comment=='${DISTRIBUTION_COMMENT}'].Id" --output text 2>/dev/null | grep -v '^None$' || true)"
if [ -z "$DIST_ID" ]; then
  DIST_ID="$(aws cloudfront create-distribution \
    --distribution-config "{
      \"Comment\": \"${DISTRIBUTION_COMMENT}\",
      \"Enabled\": true,
      \"Origins\": {
        \"Quantity\": 1,
        \"Items\": [{
          \"Id\": \"frontend-s3\",
          \"DomainName\": \"${BUCKET_NAME}.s3.${REGION}.amazonaws.com\",
          \"OriginAccessControlId\": \"${OAC_ID}\",
          \"S3OriginConfig\": {\"OriginAccessIdentity\": \"\"}
        }]
      },
      \"DefaultCacheBehavior\": {
        \"TargetOriginId\": \"frontend-s3\",
        \"ViewerProtocolPolicy\": \"redirect-to-https\",
        \"Compress\": true,
        \"CachePolicyId\": \"658327ea-f89d-4fab-a63d-7e88639e58f6\",
        \"ResponseHeadersPolicyId\": \"67f7725c-6f97-4210-82d7-5512b31e9d03\"
      },
      \"ViewerCertificate\": {
        \"CloudFrontDefaultCertificate\": true
      },
      \"CallerReference\": \"${PROJECT}-$(date +%s)\",
      \"Comment\": \"${DISTRIBUTION_COMMENT}\"
    }" --query 'Distribution.Id' --output text)"
  ok "distribucion creada: ${DIST_ID}"
  log "06.8 Esperando el despliegue de la distribucion (puede tardar 5-15 min)"
  for i in $(seq 1 60); do
    ESTADO="$(aws cloudfront get-distribution --id "$DIST_ID" --query 'Distribution.Status' --output text)"
    case "$ESTADO" in
      Deployed) ok "distribucion Deployed"; break ;;
      Failed)   err "la distribucion quedo en Failed"; break ;;
    esac
    sleep 15
  done
else
  skip "distribucion ya existe: ${DIST_ID}"
fi
export DIST_ID
CF_DOMAIN="$(aws cloudfront get-distribution --id "$DIST_ID" --query 'Distribution.DomainName' --output text)"
ok "URL publica del frontend: https://${CF_DOMAIN}"

# Con la distribucion ya creada se puede acotar la politica del bucket a ella.
aplicar_politica_bucket "$DIST_ID"

# ------------------------------------------------------ CloudFront Function
# Al abrir el sitio el navegador pide "/" y S3 no resuelve solo a index.html.
# Esta funcion (gratis) reescribe la peticion de la raiz.
log "06.8 CloudFront Function: la raiz sirve index.html"
cat > /tmp/opencode/indice.js <<'JS'
function handler(event) {
  var request = event.request;
  if (request.uri === '/' || request.uri === '') {
    request.uri = '/index.html';
  }
  return request;
}
JS
FUN_NAME="indice-html"
if aws cloudfront describe-function --name "$FUN_NAME" >/dev/null 2>&1; then
  ok "la funcion ${FUN_NAME} ya existe"
else
  aws cloudfront create-function --name "$FUN_NAME" \
    --function-config "{\"Comment\":\"Sirve index.html cuando se pide la raiz\",\"Runtime\":\"cloudfront-js-2.0\"}" \
    --function-code fileb:///tmp/opencode/indice.js >/dev/null
  ok "funcion ${FUN_NAME} creada"
fi

FUN_ETAG="$(aws cloudfront describe-function --name "$FUN_NAME" --query 'ETag' --output text 2>/dev/null || true)"
FUN_STATUS="$(aws cloudfront describe-function --name "$FUN_NAME" --query 'FunctionSummary.Status' --output text 2>/dev/null || true)"
if [ "$FUN_STATUS" = "UNPUBLISHED" ]; then
  aws cloudfront publish-function --name "$FUN_NAME" --if-match "$FUN_ETAG" >/dev/null
  ok "funcion publicada"
fi

# Se asocia la funcion al comportamiento por defecto de la distribucion.
cat > /tmp/opencode/asociar_funcion.py <<'PY'
import json, sys
nombre = sys.argv[1]
cfg = json.load(sys.stdin)
# DefaultRootObject: sin esto, la peticion de "/" no encuentra index.html.
cfg["DefaultRootObject"] = "index.html"
dcb = cfg.setdefault("DefaultCacheBehavior", {})
d = dcb.setdefault("FunctionAssociations", {"Quantity": 0})
items = d.setdefault("Items", [])
if not any(i.get("FunctionARN", "").endswith(nombre) for i in items):
    items.append({"FunctionARN": f"arn:aws:cloudfront::914800441079:function/{nombre}",
                  "EventType": "viewer-request"})
d["Quantity"] = len(items)
json.dump(cfg, sys.stdout)
PY
CF_CONFIG="$(aws cloudfront get-distribution --id "$DIST_ID" --query 'Distribution.DistributionConfig' --output json)"
echo "$CF_CONFIG" | python3 /tmp/opencode/asociar_funcion.py "$FUN_NAME" > /tmp/opencode/dist_config.json
ETAG="$(aws cloudfront get-distribution --id "$DIST_ID" --query 'ETag' --output text)"
aws cloudfront update-distribution --id "$DIST_ID" --if-match "$ETAG" \
  --distribution-config file:///tmp/opencode/dist_config.json >/dev/null
ok "funcion asociada a la distribucion"
log "06.8b Esperando el redespliegue"
for i in $(seq 1 40); do
  ESTADO="$(aws cloudfront get-distribution --id "$DIST_ID" --query 'Distribution.Status' --output text)"
  case "$ESTADO" in
    Deployed) ok "distribucion Deployed"; break ;;
    Failed)   err "la distribucion quedo en Failed"; break ;;
  esac
  sleep 15
done

# ------------------------------------------------- Registro A (alias) en Route 53
log "06.9 Registro A alias de ${DOMAIN} hacia la distribucion de CloudFront"
aws route53 change-resource-record-sets --hosted-zone-id "$ZONE_ID" --change-batch "{
  \"Changes\": [{
    \"Action\": \"UPSERT\",
    \"ResourceRecordSet\": {
      \"Name\": \"${DOMAIN}\",
      \"Type\": \"A\",
      \"AliasTarget\": {
        \"HostedZoneId\": \"Z2FDTNDATAQYW2\",
        \"DNSName\": \"${DIST_ID}.cloudfront.net\",
        \"EvaluateTargetHealth\": false
      }
    }
  }]
}" >/dev/null
ok "registro A alias creado en la zona ${HOSTED_ZONE_NAME}"

# --------------------------------------------------------- Comprobacion final
log "06.10 Estado del edge"
aws cloudfront get-distribution --id "$DIST_ID" --query 'Distribution.{Id:Id,Estado:Status,Dominio:DomainName,Alias:Aliases.Items,IPv6:DistributionConfig.IPV6Enabled}' --output json
aws route53 list-resource-record-sets --hosted-zone-id "$ZONE_ID" \
  --query "ResourceRecordSets[?Name=='${DOMAIN}.'].{Nombre:Name,Tipo:Type,Destino:AliasTarget.DNSName}" --output json
printf 'export DIST_ID=%s\nexport ZONE_ID=%s\n' "$DIST_ID" "$ZONE_ID" > /tmp/opencode/edge.env
ok "datos del edge guardados en /tmp/opencode/edge.env"
