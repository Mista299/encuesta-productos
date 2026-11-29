#!/usr/bin/env bash
# =============================================================================
# common.sh — Configuración compartida de los scripts de despliegue (AWS CLI).
#
# ESTE es el mecanismo real de despliegue del proyecto: 10 scripts numerados,
# idempotentes y reejecutables. Todo lo que se crea aquí está declarado
# tambien en `infra/template.yaml` (AWS SAM), que es el entregable de IaC.
#
# Uso:  source common.sh   (desde 01-vpc.sh ... 10-verificacion.sh)
# =============================================================================
set -euo pipefail

export PROJECT="academia-olimpo"
export REGION="${AWS_REGION:-us-east-1}"
export AWS_PAGER=""

# --- Red (ya creada por 01-vpc.sh) ---------------------------------------------
export VPC_NAME="${PROJECT}-vpc";         export VPC_CIDR="10.20.0.0/16"
export SUBNET_PUB_NAME="${PROJECT}-public-a"
export SUBNET_PRIV_B_NAME="${PROJECT}-private-b"
export SUBNET_PRIV_C_NAME="${PROJECT}-private-c"
export SG_EC2_NAME="${PROJECT}-sg-bot"    # nombre real historico del SG de la VM
export SG_LAMBDA_NAME="${PROJECT}-sg-lambda"
export SG_DB_NAME="${PROJECT}-sg-db"

# Resolucion de IDs de la red (se consultan en cada script, son idempotentes).
subnet_id() { aws ec2 describe-subnets --region "$REGION" \
  --filters "Name=tag:Name,Values=$1" --query 'Subnets[0].SubnetId' --output text 2>/dev/null | grep -v '^None$' || true; }
sg_id() { aws ec2 describe-security-groups --region "$REGION" \
  --filters "Name=group-name,Values=$1" --query 'SecurityGroups[0].GroupId' --output text 2>/dev/null | grep -v '^None$' || true; }
export SUBNET_PUB_ID="$(subnet_id "$SUBNET_PUB_NAME")"
export SG_EC2_ID="$(sg_id "$SG_EC2_NAME")"

# --- Almacenamiento -------------------------------------------------------------
export BUCKET_NAME="${PROJECT}-frontend"
export BUCKET_CATALOG_PREFIX="subidas/"
export TABLE_VOTOS="${PROJECT}-votos"
export TABLE_CATALOGO="${PROJECT}-catalogo"

# --- Cómputo --------------------------------------------------------------------
export LAMBDA_API_NAME="${PROJECT}-api"
export LAMBDA_CATALOGO_NAME="${PROJECT}-catalogo"
export EC2_NAME="${PROJECT}-pruebas"
export KEY_PAIR_NAME="${PROJECT}-key"

# --- Edge y dominio -------------------------------------------------------------
export HTTP_API_NAME="${PROJECT}-http-api"
export DISTRIBUTION_COMMENT="${PROJECT} frontend"
export HOSTED_ZONE_NAME="${PROJECT}.app"
export DOMAIN="app.${HOSTED_ZONE_NAME}"
export CERT_NAME="${PROJECT}-cert"

# --- Observabilidad --------------------------------------------------------------
export LOG_GROUP_API="/aws/lambda/${LAMBDA_API_NAME}"
export LOG_GROUP_CATALOGO="/aws/lambda/${LAMBDA_CATALOGO_NAME}"
export LOG_GROUP_EC2="/aws/academia/ec2-pruebas"
export CW_NAMESPACE="EncuestaCloud"
export DASHBOARD_NAME="${PROJECT}-dashboard"
export LOG_RETENTION_DAYS=14

# --- IAM -------------------------------------------------------------------------
export ROLE_API_NAME="${PROJECT}-lambda-role"
export ROLE_CATALOGO_NAME="${PROJECT}-catalogo-role"
export ROLE_EC2_NAME="${PROJECT}-ec2-role"
export ROLE_OAC_NAME="${PROJECT}-oac-role"

# --- EC2 -------------------------------------------------------------------------
export ADMIN_IP="${ADMIN_IP:-190.68.203.61}"
export AMI_UBUNTU="/aws/service/canonical/ubuntu/server/24.04/stable/current/amd64/hvm/ebs-gp3/ami-id"

# --- Etiquetas -------------------------------------------------------------------
export TAG_PROJECT="academia-olimpo"
export TAG_OWNER="udea-cloud-2026-II"

# --- Logging ---------------------------------------------------------------------
log()  { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }
ok()   { printf '    \033[1;32m[OK]\033[0m %s\n' "$*"; }
warn() { printf '    \033[1;33m[!]\033[0m %s\n' "$*"; }
err()  { printf '    \033[1;31m[X]\033[0m %s\n' "$*" >&2; }
skip() { printf '    \033[1;36m[--]\033[0m %s (ya existe)\n' "$*"; }

tag() { # tag <resource-id> <name>
  aws ec2 create-tags --region "$REGION" --resources "$1" \
    --tags "Key=Name,Value=$2" "Key=Project,Value=${TAG_PROJECT}" "Key=Owner,Value=${TAG_OWNER}"
}

# Empaqueta un directorio Python como ZIP para Lambda (sin dependencias externas).
zip_dir() { # zip_dir <directorio> <salida.zip>
  python3 - "$1" "$2" <<'PY'
import os, sys, zipfile
src, out = sys.argv[1], sys.argv[2]
base = os.path.dirname(os.path.abspath(src))
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for root, dirs, files in os.walk(src):
        dirs[:] = [d for d in dirs if d not in ("__pycache__", ".pytest_cache")]
        for f in files:
            if f.endswith((".pyc", ".pyo")):
                continue
            p = os.path.join(root, f)
            z.write(p, os.path.relpath(p, base))
print(out)
PY
}
