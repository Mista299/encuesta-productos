#!/usr/bin/env bash
# =============================================================================
# 01-vpc.sh — Red del proyecto: VPC, subredes, tabla de ruteo y seguridad.
#
# Requisitos del PDF que se cumplen aqui:
#   - "Crear y configurar una VPC con al menos una subred publica"
#   - "Componente de red y seguridad, con dominio y politicas de acceso"
#
# Diseno (decision D-05 del proyecto, explicada en docs/documento-tecnico.md):
#   - VPC 10.20.0.0/16 con 1 subred PUBLICA y 2 subredes PRIVADAS.
#   - SIN NAT Gateway: ahorra ~32 USD/mes. La Lambda vive fuera de la VPC y el
#     RDS no existe en este proyecto, asi que nadie necesita salir desde una
#     subred privada.
#   - Las subredes privadas quedan reservadas para recursos privados futuros.
#
# El script es idempotente: se puede volver a ejecutar sin romper nada.
# =============================================================================
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

log "01.1 VPC ${VPC_NAME} (${VPC_CIDR})"
VPC_ID="$(aws ec2 describe-vpcs --region "$REGION" \
  --filters "Name=tag:Name,Values=${VPC_NAME}" \
  --query 'Vpcs[0].VpcId' --output text 2>/dev/null | grep -v '^None$' || true)"
if [ -z "$VPC_ID" ]; then
  VPC_ID="$(aws ec2 create-vpc --region "$REGION" \
    --cidr-block "$VPC_CIDR" \
    --tag-specifications "ResourceType=vpc,Tags=[{Key=Name,Value=${VPC_NAME}},{Key=Project,Value=${TAG_PROJECT}},{Key=Owner,Value=${TAG_OWNER}}]" \
    --query 'Vpc.VpcId' --output text)"
  ok "VPC creada: ${VPC_ID}"
else
  skip "VPC ${VPC_ID}"
fi
export VPC_ID

# DNS resolution dentro de la VPC (lo necesitan los recursos que usan nombres).
aws ec2 modify-vpc-attribute --region "$REGION" --vpc-id "$VPC_ID" --enable-dns-hostnames >/dev/null 2>&1 || true
aws ec2 modify-vpc-attribute --region "$REGION" --vpc-id "$VPC_ID" --enable-dns-support >/dev/null 2>&1 || true
ok "resolucion de nombres interna habilitada"

log "01.2 Internet Gateway"
IGW_ID="$(aws ec2 describe-internet-gateways --region "$REGION" \
  --filters "Name=attachment.vpc-id,Values=${VPC_ID}" \
  --query 'InternetGateways[0].InternetGatewayId' --output text 2>/dev/null | grep -v '^None$' || true)"
if [ -z "$IGW_ID" ]; then
  IGW_ID="$(aws ec2 create-internet-gateway --region "$REGION" \
    --tag-specifications "ResourceType=internet-gateway,Tags=[{Key=Name,Value=${PROJECT}-igw},{Key=Project,Value=${TAG_PROJECT}}]" \
    --query 'InternetGateway.InternetGatewayId' --output text)"
  aws ec2 attach-internet-gateway --region "$REGION" --internet-gateway-id "$IGW_ID" --vpc-id "$VPC_ID"
  ok "IGW ${IGW_ID} adjunto"
else
  skip "IGW ${IGW_ID}"
fi
export IGW_ID

log "01.3 Subred publica ${SUBNET_PUB_NAME} (10.20.0.0/24, us-east-1a)"
SUBNET_PUB_ID="$(subnet_id "$SUBNET_PUB_NAME")"
if [ -z "$SUBNET_PUB_ID" ]; then
  SUBNET_PUB_ID="$(aws ec2 create-subnet --region "$REGION" --vpc-id "$VPC_ID" \
    --cidr-block "10.20.0.0/24" --availability-zone "us-east-1a" \
    --tag-specifications "ResourceType=subnet,Tags=[{Key=Name,Value=${SUBNET_PUB_NAME}},{Key=Project,Value=${TAG_PROJECT}},{Key=Tier,Value=public}]" \
    --query 'Subnet.SubnetId' --output text)"
  aws ec2 modify-subnet-attribute --region "$REGION" --subnet-id "$SUBNET_PUB_ID" \
    --map-public-ip-on-launch >/dev/null
  ok "subred publica ${SUBNET_PUB_ID}"
else
  skip "subred publica ${SUBNET_PUB_ID}"
fi

log "01.4 Subredes privadas (reservadas)"
SUBNET_PRIV_B_ID="$(subnet_id "${PROJECT}-private-b")"
if [ -z "$SUBNET_PRIV_B_ID" ]; then
  SUBNET_PRIV_B_ID="$(aws ec2 create-subnet --region "$REGION" --vpc-id "$VPC_ID" \
    --cidr-block "10.20.1.0/24" --availability-zone "us-east-1b" \
    --tag-specifications "ResourceType=subnet,Tags=[{Key=Name,Value=${PROJECT}-private-b},{Key=Project,Value=${TAG_PROJECT}},{Key=Tier,Value=private}]" \
    --query 'Subnet.SubnetId' --output text)"
  ok "subred privada B ${SUBNET_PRIV_B_ID}"
else
  skip "subred privada B ${SUBNET_PRIV_B_ID}"
fi

SUBNET_PRIV_C_ID="$(subnet_id "${PROJECT}-private-c")"
if [ -z "$SUBNET_PRIV_C_ID" ]; then
  SUBNET_PRIV_C_ID="$(aws ec2 create-subnet --region "$REGION" --vpc-id "$VPC_ID" \
    --cidr-block "10.20.2.0/24" --availability-zone "us-east-1c" \
    --tag-specifications "ResourceType=subnet,Tags=[{Key=Name,Value=${PROJECT}-private-c},{Key=Project,Value=${TAG_PROJECT}},{Key=Tier,Value=private}]" \
    --query 'Subnet.SubnetId' --output text)"
  ok "subred privada C ${SUBNET_PRIV_C_ID}"
else
  skip "subred privada C ${SUBNET_PRIV_C_ID}"
fi

log "01.5 Tablas de ruteo"
# Se buscan por etiqueta: filtrar por el IGW tambien devuelve la tabla
# principal de la VPC (que tiene la puerta de enlace asociada).
RT_PUB_ID="$(aws ec2 describe-route-tables --region "$REGION" \
  --filters "Name=vpc-id,Values=${VPC_ID}" "Name=tag:Name,Values=${PROJECT}-rt-public" \
  --query 'RouteTables[0].RouteTableId' --output text 2>/dev/null | grep -v '^None$' || true)"
if [ -z "$RT_PUB_ID" ]; then
  RT_PUB_ID="$(aws ec2 create-route-table --region "$REGION" --vpc-id "$VPC_ID" \
    --tag-specifications "ResourceType=route-table,Tags=[{Key=Name,Value=${PROJECT}-rt-public},{Key=Project,Value=${TAG_PROJECT}}]" \
    --query 'RouteTable.RouteTableId' --output text)"
  aws ec2 create-route --region "$REGION" --route-table-id "$RT_PUB_ID" \
    --destination-cidr-block "0.0.0.0/0" --gateway-id "$IGW_ID"
  ok "tabla publica ${RT_PUB_ID} (0.0.0.0/0 -> IGW)"
else
  skip "tabla publica ${RT_PUB_ID}"
fi

RT_PRIV_ID="$(aws ec2 describe-route-tables --region "$REGION" \
  --filters "Name=vpc-id,Values=${VPC_ID}" "Name=tag:Name,Values=${PROJECT}-rt-private" \
  --query 'RouteTables[0].RouteTableId' --output text 2>/dev/null | grep -v '^None$' || true)"
if [ -z "$RT_PRIV_ID" ]; then
  RT_PRIV_ID="$(aws ec2 create-route-table --region "$REGION" --vpc-id "$VPC_ID" \
    --tag-specifications "ResourceType=route-table,Tags=[{Key=Name,Value=${PROJECT}-rt-private},{Key=Project,Value=${TAG_PROJECT}}]" \
    --query 'RouteTable.RouteTableId' --output text)"
  ok "tabla privada ${RT_PRIV_ID} (sin ruta por defecto: recursos aislados)"
else
  skip "tabla privada ${RT_PRIV_ID}"
fi

asociar() { # asociar <subnet> <route-table> <etiqueta>
  local sid="$1" rtid="$2" etiqueta="$3" actual
  actual="$(aws ec2 describe-route-tables --region "$REGION" \
    --filters "Name=association.subnet-id,Values=${sid}" \
    --query 'RouteTables[0].RouteTableId' --output text 2>/dev/null | grep -v '^None$' || true)"
  if [ "$actual" = "$rtid" ]; then
    skip "${etiqueta} ya asociada"
  else
    if [ -n "$actual" ]; then
      aws ec2 disassociate-route-table --region "$REGION" --association-id \
        "$(aws ec2 describe-route-tables --region "$REGION" \
           --filters "Name=association.subnet-id,Values=${sid}" \
           --query 'RouteTables[0].Associations[0].AssociationId' --output text)" >/dev/null 2>&1 || true
    fi
    aws ec2 associate-route-table --region "$REGION" --route-table-id "$rtid" --subnet-id "$sid" >/dev/null 2>&1 \
      && ok "${etiqueta} -> ${rtid}" || skip "${etiqueta}: ya estaba asociada a esa tabla"
  fi
}
asociar "$SUBNET_PUB_ID"     "$RT_PUB_ID"  "subred publica"
asociar "$SUBNET_PRIV_B_ID" "$RT_PRIV_ID" "subred privada B"
asociar "$SUBNET_PRIV_C_ID" "$RT_PRIV_ID" "subred privada C"

log "01.6 Grupos de seguridad"

# --- sg-bot: la maquina virtual. SSH solo desde la IP del administrador. ------
SG_BOT_ID="$(sg_id "$SG_EC2_NAME")"
if [ -z "$SG_BOT_ID" ]; then
  SG_BOT_ID="$(aws ec2 create-security-group --region "$REGION" \
    --group-name "$SG_EC2_NAME" --description "Maquina virtual de pruebas (bot)" --vpc-id "$VPC_ID" \
    --tag-specifications "ResourceType=security-group,Tags=[{Key=Name,Value=${SG_EC2_NAME}},{Key=Project,Value=${TAG_PROJECT}}]" \
    --query 'GroupId' --output text)"
  ok "grupo ${SG_EC2_NAME} = ${SG_BOT_ID}"
else
  skip "grupo ${SG_EC2_NAME} = ${SG_BOT_ID}"
fi
aws ec2 authorize-security-group-ingress --region "$REGION" --group-id "$SG_BOT_ID" \
  --ip-permissions "IpProtocol=tcp,FromPort=22,ToPort=22,IpRanges=[{CidrIp=${ADMIN_IP}/32,Description=SSH-del-administrador}]" >/dev/null 2>&1 \
  && ok "entrada 22 solo desde ${ADMIN_IP}/32" || skip "entrada 22 ya autorizada"
aws ec2 authorize-security-group-egress --region "$REGION" --group-id "$SG_BOT_ID" \
  --ip-permissions "IpProtocol=tcp,FromPort=443,ToPort=443,IpRanges=[{CidrIp=0.0.0.0/0}]" >/dev/null 2>&1 \
  && ok "salida 443 (HTTPS)" || skip "salida 443 ya autorizada"

# --- sg-lambda: la Lambda. Sin entradas; sale por 443. ----------------------
SG_LAMBDA_ID="$(sg_id "$SG_LAMBDA_NAME")"
if [ -z "$SG_LAMBDA_ID" ]; then
  SG_LAMBDA_ID="$(aws ec2 create-security-group --region "$REGION" \
    --group-name "$SG_LAMBDA_NAME" --description "Lambda de la API (sin entradas)" --vpc-id "$VPC_ID" \
    --tag-specifications "ResourceType=security-group,Tags=[{Key=Name,Value=${SG_LAMBDA_NAME}},{Key=Project,Value=${TAG_PROJECT}}]" \
    --query 'GroupId' --output text)"
  ok "grupo ${SG_LAMBDA_NAME} = ${SG_LAMBDA_ID}"
else
  skip "grupo ${SG_LAMBDA_NAME} = ${SG_LAMBDA_ID}"
fi
aws ec2 authorize-security-group-egress --region "$REGION" --group-id "$SG_LAMBDA_ID" \
  --ip-permissions "IpProtocol=tcp,FromPort=443,ToPort=443,IpRanges=[{CidrIp=0.0.0.0/0}]" >/dev/null 2>&1 \
  && ok "salida 443" || skip "salida 443 ya autorizada"

# --- sg-db: reservado para una base de datos futura. ------------------------
SG_DB_ID="$(sg_id "$SG_DB_NAME")"
if [ -z "$SG_DB_ID" ]; then
  SG_DB_ID="$(aws ec2 create-security-group --region "$REGION" \
    --group-name "$SG_DB_NAME" --description "Reservado para base de datos privada" --vpc-id "$VPC_ID" \
    --tag-specifications "ResourceType=security-group,Tags=[{Key=Name,Value=${SG_DB_NAME}},{Key=Project,Value=${TAG_PROJECT}}]" \
    --query 'GroupId' --output text)"
  ok "grupo ${SG_DB_NAME} = ${SG_DB_ID}"
else
  skip "grupo ${SG_DB_NAME} = ${SG_DB_ID}"
fi

log "01.7 Resumen de la red"
aws ec2 describe-subnets --region "$REGION" \
  --filters "Name=vpc-id,Values=${VPC_ID}" \
  --query 'Subnets[].{Nombre:Tags[?Key==`Name`]|[0].Value,Id:SubnetId,CIDR:CidrBlock,AZ:AvailabilityZone}' --output table
aws ec2 describe-security-groups --region "$REGION" \
  --filters "Name=vpc-id,Values=${VPC_ID}" \
  --query 'SecurityGroups[?GroupName!=`default`].{Nombre:GroupName,Id:GroupId}' --output table
