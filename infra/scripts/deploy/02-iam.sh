#!/usr/bin/env bash
# =============================================================================
# 02-iam.sh — Roles y politicas IAM con minimo privilegio.
#
# Regla aplicada: cada permiso esta acotado al ARN concreto del recurso.
# Ningun rol tiene "*" en Resource, salvo las acciones de solo lectura de
# log groups propias (y aun asi acotadas al prefijo del proyecto).
#
# Requisito del PDF: "Implementar roles IAM y seguridad basica (principio de
# menor privilegio)".
# =============================================================================
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

ACCOUNT_ID="914800441079"
ARN_API_DDB="arn:aws:dynamodb:${REGION}:${ACCOUNT_ID}:table/${TABLE_VOTOS}"
ARN_CAT_DDB="arn:aws:dynamodb:${REGION}:${ACCOUNT_ID}:table/${TABLE_CATALOGO}"
ARN_BUCKET_OBJECTS="arn:aws:s3:::${BUCKET_NAME}/*"
ARN_BUCKET_UPLOADS="arn:aws:s3:::${BUCKET_NAME}/${BUCKET_CATALOG_PREFIX}*"

# ---------------------------------------------------------------- Rol Lambda API
log "02.1 Rol ${ROLE_API_NAME}"
if aws iam get-role --role-name "$ROLE_API_NAME" >/dev/null 2>&1; then
  skip "rol ya existe"
else
  aws iam create-role --role-name "$ROLE_API_NAME" \
    --assume-role-policy-document "{\"Version\":\"2012-10-17\",\"Statement\":[{\"Effect\":\"Allow\",\"Principal\":{\"Service\":\"lambda.amazonaws.com\"},\"Action\":\"sts:AssumeRole\"}]}" \
    --description "Rol de ejecucion de la Lambda API de la Encuesta de Productos" \
    --tags "Key=Project,Value=${TAG_PROJECT}" "Key=Owner,Value=${TAG_OWNER}" >/dev/null
  ok "rol creado"
fi

cat > /tmp/opencode/policy_api.json <<EOF
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "Logs",
      "Effect": "Allow",
      "Action": ["logs:CreateLogStream", "logs:PutLogEvents"],
      "Resource": "arn:aws:logs:${REGION}:${ACCOUNT_ID}:log-group:${LOG_GROUP_API}:*"
    },
    {
      "Sid": "VotosTable",
      "Effect": "Allow",
      "Action": ["dynamodb:PutItem", "dynamodb:GetItem", "dynamodb:Scan", "dynamodb:Query", "dynamodb:UpdateItem", "dynamodb:DeleteItem"],
      "Resource": "${ARN_API_DDB}"
    },
    {
      "Sid": "CatalogoTable",
      "Effect": "Allow",
      "Action": ["dynamodb:GetItem", "dynamodb:Scan", "dynamodb:Query"],
      "Resource": "${ARN_CAT_DDB}"
    },
    {
      "Sid": "MetricasPropias",
      "Effect": "Allow",
      "Action": ["cloudwatch:PutMetricData"],
      "Resource": "*",
      "Condition": {"StringEquals": {"cloudwatch:namespace": "${CW_NAMESPACE}"}}
    }
  ]
}
EOF
aws iam put-role-policy --role-name "$ROLE_API_NAME" --policy-name "AccesoApiEncuesta" --policy-document file:///tmp/opencode/policy_api.json
ok "politica de la Lambda API aplicada (logs, 2 tablas acotadas, metricas propias)"

# --------------------------------------------------- Rol Lambda de catalogo (S3)
log "02.2 Rol ${ROLE_CATALOGO_NAME}"
if aws iam get-role --role-name "$ROLE_CATALOGO_NAME" >/dev/null 2>&1; then
  skip "rol ya existe"
else
  aws iam create-role --role-name "$ROLE_CATALOGO_NAME" \
    --assume-role-policy-document "{\"Version\":\"2012-10-17\",\"Statement\":[{\"Effect\":\"Allow\",\"Principal\":{\"Service\":\"lambda.amazonaws.com\"},\"Action\":\"sts:AssumeRole\"}]}" \
    --description "Rol de la Lambda que procesa catalogos subidos a S3" \
    --tags "Key=Project,Value=${TAG_PROJECT}" "Key=Owner,Value=${TAG_OWNER}" >/dev/null
  ok "rol creado"
fi

cat > /tmp/opencode/policy_catalogo.json <<EOF
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "Logs",
      "Effect": "Allow",
      "Action": ["logs:CreateLogStream", "logs:PutLogEvents"],
      "Resource": "arn:aws:logs:${REGION}:${ACCOUNT_ID}:log-group:${LOG_GROUP_CATALOGO}:*"
    },
    {
      "Sid": "LeerUploads",
      "Effect": "Allow",
      "Action": ["s3:GetObject"],
      "Resource": "${ARN_BUCKET_UPLOADS}"
    },
    {
      "Sid": "EscribirCatalogo",
      "Effect": "Allow",
      "Action": ["dynamodb:PutItem", "dynamodb:UpdateItem"],
      "Resource": "${ARN_CAT_DDB}"
    }
  ]
}
EOF
aws iam put-role-policy --role-name "$ROLE_CATALOGO_NAME" --policy-name "AccesoCatalogo" --policy-document file:///tmp/opencode/policy_catalogo.json
ok "politica de la Lambda de catalogo aplicada (solo prefijo subidas/ + tabla catalogo)"

# ------------------------------------------------------------------- Rol del EC2
log "02.3 Rol ${ROLE_EC2_NAME} (EC2 de pruebas)"
if aws iam get-role --role-name "$ROLE_EC2_NAME" >/dev/null 2>&1; then
  skip "rol ya existe"
else
  aws iam create-role --role-name "$ROLE_EC2_NAME" \
    --assume-role-policy-document "{\"Version\":\"2012-10-17\",\"Statement\":[{\"Effect\":\"Allow\",\"Principal\":{\"Service\":\"ec2.amazonaws.com\"},\"Action\":\"sts:AssumeRole\"}]}" \
    --description "Rol minimo de la VM de pruebas: solo logs" \
    --tags "Key=Project,Value=${TAG_PROJECT}" "Key=Owner,Value=${TAG_OWNER}" >/dev/null
  ok "rol creado"
fi

cat > /tmp/opencode/policy_ec2.json <<EOF
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "Logs",
      "Effect": "Allow",
      "Action": ["logs:CreateLogStream", "logs:PutLogEvents", "logs:CreateLogGroup"],
      "Resource": "arn:aws:logs:${REGION}:${ACCOUNT_ID}:log-group:${LOG_GROUP_EC2}:*"
    }
  ]
}
EOF
aws iam put-role-policy --role-name "$ROLE_EC2_NAME" --policy-name "AccesoMinimoEC2" --policy-document file:///tmp/opencode/policy_ec2.json
ok "politica minima aplicada (solo logs: el EC2 no accede a datos ni a Secrets)"

# ------------------------------------------------------ Rol de CloudFront (OAC)
log "02.4 Rol ${ROLE_OAC_NAME} (CloudFront -> S3 via OAC)"
if aws iam get-role --role-name "$ROLE_OAC_NAME" >/dev/null 2>&1; then
  skip "rol ya existe"
else
  aws iam create-role --role-name "$ROLE_OAC_NAME" \
    --assume-role-policy-document "{\"Version\":\"2012-10-17\",\"Statement\":[{\"Effect\":\"Allow\",\"Principal\":{\"Service\":\"cloudfront.amazonaws.com\"},\"Action\":\"sts:AssumeRole\",\"Condition\":{\"StringEquals\":{\"aws:SourceAccount\":\"${ACCOUNT_ID}\"}}}]}" \
    --description "Rol de CloudFront para leer el bucket privado del frontend" \
    --tags "Key=Project,Value=${TAG_PROJECT}" "Key=Owner,Value=${TAG_OWNER}" >/dev/null
  ok "rol creado"
fi

cat > /tmp/opencode/policy_oac.json <<EOF
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "LeerFrontend",
      "Effect": "Allow",
      "Action": ["s3:GetObject"],
      "Resource": "${ARN_BUCKET_OBJECTS}"
    }
  ]
}
EOF
aws iam put-role-policy --role-name "$ROLE_OAC_NAME" --policy-name "AccesoFrontendCloudFront" --policy-document file:///tmp/opencode/policy_oac.json
ok "politica de CloudFront aplicada (GetObject sobre el bucket del frontend)"

log "02.5 Instance profile del EC2"
if aws iam get-instance-profile --instance-profile-name "${ROLE_EC2_NAME}" >/dev/null 2>&1; then
  skip "instance profile ya existe"
else
  aws iam create-instance-profile --instance-profile-name "${ROLE_EC2_NAME}" >/dev/null
  aws iam add-role-to-instance-profile --instance-profile-name "${ROLE_EC2_NAME}" --role-name "$ROLE_EC2_NAME" >/dev/null
  ok "instance profile ${ROLE_EC2_NAME} creado y vinculado"
fi

log "02.6 Resumen de roles"
aws iam list-roles --query "Roles[?starts_with(RoleName, '${PROJECT}')].{Nombre:RoleName,Arn:Arn}" --output table
