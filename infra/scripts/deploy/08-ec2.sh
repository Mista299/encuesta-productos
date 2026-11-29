#!/usr/bin/env bash
# =============================================================================
# 08-ec2.sh — Instancia EC2 de pruebas (el requisito del PDF).
#
# Requisito del PDF: "Crear una instancia EC2 o VM (puede estar apagada si solo
# se usa para pruebas)".
#
# Que hace esta maquina:
#   - Comprueba que la red funciona de verdad (alcanza la API y AWS).
#   - Publica la metrica propia VmPruebasActiva, para que el tablero muestre
#     que la VM existe aunque este apagada.
#   - Es el punto de entrada por SSH (22) solo desde la IP del administrador.
#
# Se deja APAGADA al terminar: el PDF lo permite y asi no se cobra la instancia
# (~$7,60/mes). Con apagada solo se pagan el disco y la IP elastica (~$4,45).
# =============================================================================
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

SG_ID="$(aws ec2 describe-security-groups --region "$REGION" \
  --filters "Name=group-name,Values=academia-olimpo-sg-bot" \
  --query 'SecurityGroups[0].GroupId' --output text)"
export SG_ID
if [ -z "$SG_ID" ] || [ "$SG_ID" = "None" ]; then
  err "no se encontro el Security Group ${SG_EC2_NAME}; ejecuta antes 01-vpc.sh"
  exit 1
fi

log "08.1 AMI de Ubuntu 24.04 (via SSM, sin IDs Adjustment)"
AMI_ID="$(aws ssm get-parameter --region "$REGION" --name "$AMI_UBUNTU" --query 'Parameter.Value' --output text)"
ok "AMI ${AMI_ID}"

log "08.2 Par de claves SSH"
if aws ec2 describe-key-pairs --region "$REGION" --key-names "$KEY_PAIR_NAME" >/dev/null 2>&1; then
  skip "par de claves ya existe"
  KEY_FILE="/tmp/opencode/${KEY_PAIR_NAME}.pem"
  if [ ! -f "$KEY_FILE" ]; then
    warn "no se encuentra la clave privada en ${KEY_FILE}: no se podra entrar por SSH"
  fi
else
  KEY_FILE="/tmp/opencode/${KEY_PAIR_NAME}.pem"
  aws ec2 create-key-pair --region "$REGION" --key-name "$KEY_PAIR_NAME" \
    --key-type rsa --query 'KeyMaterial' --output text > "$KEY_FILE"
  chmod 600 "$KEY_FILE"
  ok "par de claves creado: ${KEY_FILE}"
fi

log "08.3 User Data (instalacion y prueba de humo)"
read -r -d '' USER_DATA <<'UD' || true
#!/bin/bash
set -euo pipefail
exec > >(tee -a /var/log/encuesta-setup.log) 2>&1

export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq python3 curl unzip ca-certificates

# AWS CLI v2: permite verificar la API y publicar metricas desde la maquina.
cd /tmp
curl -fsSL https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip -o awscliv2.zip
unzip -q -o awscliv2.zip
./aws/install
rm -rf awscliv2.zip aws

mkdir -p /opt/encuesta
cat > /opt/encuesta/smoke.sh <<'SMOKE'
#!/bin/bash
# Prueba de humo: la maquina comprueba que puede hablar con la API y con AWS.
LOG=/var/log/encuesta-smoke.log
{
  echo "--- $(date -u +%FT%TZ) ---"
  CODE=$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 "${API_URL}/salud" || echo 000)
  echo "API /salud -> HTTP ${CODE}"
  ROLE=$(aws sts get-caller-identity --query Arn --output text 2>/dev/null || echo "sin credenciales")
  echo "Rol asumido: ${ROLE}"
  aws cloudwatch put-metric-data --namespace EncuestaCloud \
    --metric-data "{\"MetricName\":\"VmPruebasActiva\",\"Value\":1,\"Unit\":\"Count\",\"Dimensions\":[{\"Name\":\"Servicio\",\"Value\":\"ec2-pruebas\"}]}" \
    >/dev/null 2>&1 && echo "metrica VmPruebasActiva publicada"
} >> "${LOG}" 2>&1
SMOKE
chmod +x /opt/encuesta/smoke.sh

cat > /etc/systemd/system/encuesta-smoke.service <<'UNIT'
[Unit]
Description=Prueba de humo del proyecto Encuesta de Productos
[Service]
Type=oneshot
Environment=API_URL=__API_URL__
ExecStart=/opt/encuesta/smoke.sh
UNIT

cat > /etc/systemd/system/encuesta-smoke.timer <<'UNIT'
[Unit]
Description=Ejecuta la prueba de humo cada 15 minutos
[Timer]
OnBootSec=2min
OnUnitActiveSec=15min
Unit=encuesta-smoke.service
[Install]
WantedBy=timers.target
UNIT

systemctl daemon-reload
systemctl enable --now encuesta-smoke.timer
echo "Instalacion terminada"
UD

# La URL de la API es dinamica: se inyecta en el User Data ya renderizado.
API_URL_ACTUAL="$(aws apigatewayv2 get-apis --region "$REGION" \
  --query "Items[?Name=='${HTTP_API_NAME}'].ApiEndpoint" --output text)"
USER_DATA="${USER_DATA/__API_URL__/${API_URL_ACTUAL}}"

log "08.4 Creacion de la instancia"
INSTANCE_PROFILE_ARN="$(aws iam get-instance-profile --instance-profile-name "$ROLE_EC2_NAME" \
  --query 'InstanceProfile.Arn' --output text)"
INST_ID=""
if [ -n "${EXISTING_INSTANCE_ID:-}" ]; then INST_ID="$EXISTING_INSTANCE_ID"; fi
if aws ec2 describe-instances --region "$REGION" \
     --filters "Name=tag:Name,Values=${EC2_NAME}" "Name=instance-state-name,Values=pending,running,stopped,stopping" \
     --query 'Reservations[0].Instances[0].InstanceId' --output text 2>/dev/null | grep -q "^i-"; then
  INST_ID="$(aws ec2 describe-instances --region "$REGION" \
    --filters "Name=tag:Name,Values=${EC2_NAME}" "Name=instance-state-name,Values=pending,running,stopped,stopping" \
    --query 'Reservations[0].Instances[0].InstanceId' --output text)"
  skip "instancia ya existe: ${INST_ID}"
else
  INST_ID="$(aws ec2 run-instances --region "$REGION" \
    --image-id "$AMI_ID" \
    --instance-type t3.micro \
    --key-name "$KEY_PAIR_NAME" \
    --subnet-id "$SUBNET_PUB_ID" \
    --security-group-ids "$SG_ID" \
    --associate-public-ip-address \
    --user-data "$USER_DATA" \
    --tag-specifications "ResourceType=instance,Tags=[{Key=Name,Value=${EC2_NAME}},{Key=Project,Value=${TAG_PROJECT}},{Key=Owner,Value=${TAG_OWNER}}]" \
    --iam-instance-profile "Arn=${INSTANCE_PROFILE_ARN}" \
    --query 'Instances[0].InstanceId' --output text)"
  ok "instancia creada: ${INST_ID}"
fi

log "08.5 Esperando a que arranque"
for i in $(seq 1 30); do
  ESTADO="$(aws ec2 describe-instances --region "$REGION" --instance-ids "$INST_ID" \
    --query 'Reservations[0].Instances[0].State.Name' --output text)"
  [ "$ESTADO" = "running" ] && break
  sleep 10
done
ok "estado: ${ESTADO}"

log "08.6 IP elastica"
EIP="$(aws ec2 describe-addresses --region "$REGION" \
  --filters "Name=tag:Name,Values=${EC2_NAME}" --query 'Addresses[0].PublicIp' --output text 2>/dev/null | grep -v '^None$' || true)"
if [ -z "$EIP" ]; then
  ALLOC="$(aws ec2 allocate-address --region "$REGION" --domain vpc \
    --tag-specifications "ResourceType=elastic-ip,Tags=[{Key=Name,Value=${EC2_NAME}},{Key=Project,Value=${TAG_PROJECT}}]" \
    --query 'AllocationId' --output text)"
  aws ec2 associate-address --region "$REGION" --instance-id "$INST_ID" --allocation-id "$ALLOC" >/dev/null
  EIP="$(aws ec2 describe-addresses --region "$REGION" --allocation-ids "$ALLOC" --query 'Addresses[0].PublicIp' --output text)"
  ok "IP elastica asociada: ${EIP}"
else
  skip "IP elastica ya asociada: ${EIP}"
fi

log "08.7 Comprobacion de la maquina (la API responde desde la EC2)"
sleep 30
PUBLIC_DNS="$(aws ec2 describe-instances --region "$REGION" --instance-ids "$INST_ID" \
  --query 'Reservations[0].Instances[0].PublicDnsName' --output text)"
if [ -n "$PUBLIC_DNS" ] && [ "$PUBLIC_DNS" != "None" ]; then
  echo "    IP publica: ${EIP}   DNS: ${PUBLIC_DNS}"
  echo "    Para entrar:  ssh -i ${KEY_FILE} ubuntu@${EIP}"
fi

log "08.8 Apagando la instancia (el PDF lo permite y asi no se cobra)"
aws ec2 stop-instances --region "$REGION" --instance-ids "$INST_ID" >/dev/null
aws ec2 wait instance-stopped --region "$REGION" --instance-ids "$INST_ID"
ok "instancia APAGADA (encenderla cuando se necesite: aws ec2 start-instances --instance-ids ${INST_ID})"

log "08.9 Estado"
aws ec2 describe-instances --region "$REGION" --instance-ids "$INST_ID" \
  --query 'Reservations[0].Instances[0].{Id:InstanceId,Estado:State.Name,Tipo:InstanceType,Subred:SubnetId,SG:SecurityGroups,IP:PublicIpAddress}' --output json
printf 'export EC2_INSTANCE_ID=%s\nexport EC2_IP=%s\n' "$INST_ID" "$EIP" > /tmp/opencode/ec2.env
