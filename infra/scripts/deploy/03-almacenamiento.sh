#!/usr/bin/env bash
# =============================================================================
# 03-almacenamiento.sh — S3 (frontend) y DynamoDB (votos y catalogo).
#
# Requisitos del PDF:
#   - "Configurar un bucket S3 o Blob Storage para hospedar el frontend"
#   - "Base de datos o almacenamiento para persistir datos"
#
# Decisiones:
#   - El bucket es PRIVADO: se sirve por CloudFront con Origin Access Control.
#     Un bucket publico seria una mala practica y choca con el requisito de
#     "politicas de acceso" del PDF.
#   - DynamoDB en modo "on demand": se cobra por peticion y no por capacidad
#     reservada. Para el volumen del proyecto el costo es practicamente cero.
# =============================================================================
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

# --------------------------------------------------------------------- Amazon S3
log "03.1 Bucket S3 ${BUCKET_NAME}"
if aws s3api head-bucket --bucket "$BUCKET_NAME" >/dev/null 2>&1; then
  skip "bucket ya existe"
else
  if [ "$REGION" = "us-east-1" ]; then
    # En us-east-1 el bucket se crea sin LocationConstraint (no aplica y da error).
    aws s3api create-bucket --region "$REGION" --bucket "$BUCKET_NAME" >/dev/null
  else
    aws s3api create-bucket --region "$REGION" --bucket "$BUCKET_NAME" \
      --create-bucket-configuration "LocationConstraint=${REGION}" >/dev/null
  fi
  ok "bucket creado"
fi

log "03.2 Bucket privado + versionado + cifrado"
aws s3api put-public-access-block --bucket "$BUCKET_NAME" \
  --public-access-block-configuration \
  "BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true" >/dev/null
ok "BlockPublicAccess: total (4 banderas en true)"

aws s3api put-bucket-versioning --bucket "$BUCKET_NAME" \
  --versioning-configuration "Status=Enabled" >/dev/null
ok "versionado habilitado (permite restaurar una version anterior del frontend)"

aws s3api put-bucket-encryption --bucket "$BUCKET_NAME" \
  --server-side-encryption-configuration \
  '{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"AES256"}}]}' >/dev/null
ok "cifrado en reposo SSE-S3"

aws s3api put-bucket-cors --bucket "$BUCKET_NAME" --cors-configuration '{
  "CORSRules": [{
    "AllowedHeaders": ["*"],
    "AllowedMethods": ["GET", "HEAD"],
    "AllowedOrigins": ["https://app.academia-olimpo.app"],
    "ExposeHeaders": ["ETag"],
    "MaxAgeSeconds": 3000
  }]
}' >/dev/null 2>&1 && ok "CORS del bucket: solo lectura y solo desde el dominio propio" \
  || warn "CORS del bucket: no se pudo aplicar (no es bloqueante: el frontend se sirve por CloudFront)"

# ------------------------------------------------------------------ Amazon DynamoDB
crear_tabla() { # crear_tabla <nombre> <pk>
  local nombre="$1" pk="$2"
  log "03.3 Tabla DynamoDB ${nombre} (PK ${pk})"
  if aws dynamodb describe-table --region "$REGION" --table-name "$nombre" >/dev/null 2>&1; then
    skip "tabla ya existe"
    return
  fi
  aws dynamodb create-table --region "$REGION" --table-name "$nombre" \
    --attribute-definitions "AttributeName=${pk},AttributeType=S" \
    --key-schema "AttributeName=${pk},KeyType=HASH" \
    --billing-mode PAY_PER_REQUEST \
    --tags "Key=Project,Value=${TAG_PROJECT}" "Key=Owner,Value=${TAG_OWNER}" >/dev/null
  ok "tabla creada en modo on-demand"
  aws dynamodb wait table-exists --region "$REGION" --table-name "$nombre"
  ok "tabla activa"
}

crear_tabla "$TABLE_VOTOS" "votoId"
crear_tabla "$TABLE_CATALOGO" "productoId"

log "03.4 Estado final"
aws dynamodb list-tables --region "$REGION" --query "TableNames[?starts_with(@, '${PROJECT}')]" --output table
aws s3api get-bucket-versioning --bucket "$BUCKET_NAME" --query 'Status' --output text
aws s3api get-public-access-block --bucket "$BUCKET_NAME" --query \
  'PublicAccessBlockConfiguration' --output json
