# Despliegue en AWS — Encuesta de Productos (EncuestaCloud)

Procedimiento completo, con los 10 scripts de `infra/scripts/deploy/` en orden,
qué hace cada uno, cómo verificar el resultado y cómo **deshacer** todo.

- **Región:** `us-east-1` · **Cuenta:** `914800441079`
- **Consola:** https://us-east-1.console.aws.amazon.com
- **Fuente de verdad del diseño:** `ARQUITECTURA.md`
- **Mecanismo de despliegue:** AWS CLI (scripts idempotentes y reejecutables) con
  los nombres de recurso centralizados en `infra/scripts/deploy/common.sh`.
  `infra/template.yaml` (AWS SAM) es el equivalente declarativo del mismo stack.

---

## 1. Estado verificado del despliegue (28/11/2026, 23:45 UTC)

Consulta hecha con AWS CLI sobre la cuenta real. Sirve de referencia para saber
qué falta después de ejecutar los scripts.

| Recurso | Nombre | Identificador | Estado |
|---|---|---|---|
| VPC | `academia-olimpo-vpc` | `vpc-05808cd9f41b11680` | Creada (`10.20.0.0/16`) |
| Subred pública | `academia-olimpo-public-a` | `subnet-02384771791ebf434` | Creada (`10.20.0.0/24`, us-east-1a) |
| Subred privada b | `academia-olimpo-private-b` | `subnet-01cc296438b666fe4` | Creada (`10.20.1.0/24`, us-east-1b) |
| Subred privada c | `academia-olimpo-private-c` | `subnet-05ded42c52a6b928e` | Creada (`10.20.2.0/24`, us-east-1c) |
| IGW | `academia-olimpo-igw` | `igw-0d9802442292e6fd2` | Creado |
| Tabla de ruteo pública | `academia-olimpo-rt-public` | `rtb-03bc4f9abafaa299b` | `0.0.0.0/0` → IGW |
| Tabla de ruteo privada | `academia-olimpo-rt-private` | `rtb-0f6f49d1059834c58` | Solo ruta local |
| SG de la VM | `academia-olimpo-sg-bot` | `sg-0fb246e3125a8ccef` | SSH 22 solo desde `190.68.203.61/32` |
| SG de la Lambda | `academia-olimpo-sg-lambda` | `sg-02319d744ad5fc7d3` | Sin ingress |
| SG de base de datos | `academia-olimpo-sg-db` | `sg-02c50f21eb7c154a4` | Reservado |
| Bucket S3 | `academia-olimpo-frontend` | — | Privado, versionado, SSE-S3 |
| DynamoDB | `academia-olimpo-votos` | PK `votoId` | On-demand, con datos |
| DynamoDB | `academia-olimpo-catalogo` | PK `productoId` | On-demand, con datos |
| Lambda | `academia-olimpo-api` | Python 3.12, 512 MB | Desplegada y verificada |
| Lambda | `academia-olimpo-catalogo` | Python 3.12, 256 MB | Desplegada, disparador S3 activo |
| API Gateway | `academia-olimpo-http-api` | `xhkf9qyfo7` | 5 rutas, stage `$default` |
| CloudFront | `academia-olimpo frontend` | `EOQV8TMHG9KP3` → `dhceilu1rskq3.cloudfront.net` | `Deployed` |
| OAC | `academia-olimpo-oac` | `E3T8HDFGD4OJ3W` | Activo |
| Route 53 | `academia-olimpo.app` | `Z04588921VAHG8M3Z3UU0` | Zona creada, **dominio sin delegar** |
| ACM | `app.academia-olimpo.app` | `a4351a4b-ccdc-41d9-8d21-b2271eed9fbd` | `PENDING_VALIDATION` |
| EC2 | `academia-olimpo-pruebas` | `i-0e7aaac6695fb936f` | `t3.micro`, **apagada** |
| Elastic IP | — | `18.206.138.221` (`eipalloc-061b3fc1adee71283`) | Asociada a la EC2 |
| IAM | 4 roles | `academia-olimpo-{lambda,catalogo,ec2,oac}-role` | Creados con mínimo privilegio |
| Logs | 3 log groups | `/aws/lambda/academia-olimpo-api`, `/aws/lambda/academia-olimpo-catalogo`, `/aws/academia/ec2-pruebas` | Retención 14 días |
| Alarmas | 5 | `LambdaErrores`, `LambdaThrottles`, `LambdaLatenciaAlta`, `CatalogoErrores`, `VotosFallidos` | En estado `OK` |
| Dashboard | `academia-olimpo-dashboard` | — | 4 widgets |
| SNS | `academia-olimpo-alarmas` | — | **Sin suscripciones** (no notifica a nadie todavía) |

---

## 2. Requisitos previos

| Requisito | Detalle |
|---|---|
| AWS CLI v2 | `aws --version` → `aws-cli/2.x`. La v1 no soporta `--cli-input-json` ni los filtros de JMESPath usados por los scripts |
| Credenciales | Usuario de IAM con `AdministratorAccess` en la cuenta `914800441079`. Verificar con `aws sts get-caller-identity` |
| Región | `export AWS_REGION=us-east-1` (los scripts la toman de `AWS_REGION`) |
| Bash | Los scripts usan `set -euo pipefail`, `source`, arrays y `printf` |
| Python 3 | Solo para `zip_dir` (empaquetado de las Lambdas) y para el parseo de JSON en `06-edge.sh` |
| `curl` | Para las comprobaciones de humo |
| `zip`/`unzip` | No hacen falta: el empaquetado se hace con `zipfile` de la biblioteca estándar |

Comprobación previa:

```bash
aws --version
aws sts get-caller-identity
```

Salida esperada:

```json
{
    "UserId": "AIDA5J7S2633RDFGX3ZQW",
    "Account": "914800441079",
    "Arn": "arn:aws:iam::914800441079:user/aws-lambda"
}
```

---

## 3. Los 10 scripts, en orden

Todos se ejecutan desde la **raíz del repositorio** y todos son idempotentes:
se pueden reejecutar sin miedo (cada uno comprueba si el recurso ya existe y
en ese caso lo salta).

| # | Script | Qué hace | Recursos que crea o modifica |
|---|---|---|---|
| 01 | `infra/scripts/deploy/01-vpc.sh` | Red completa: VPC, IGW, subredes (1 pública + 2 privadas), tablas de ruteo con sus asociaciones y los 3 grupos de seguridad | VPC, IGW, 3 subredes, 2 rutas, 3 SG |
| 02 | `infra/scripts/deploy/02-iam.sh` | 4 roles de mínimo privilegio + sus políticas inline + el instance profile de la EC2 | 4 roles IAM, 4 políticas, 1 instance profile |
| 03 | `infra/scripts/deploy/03-almacenamiento.sh` | Bucket S3 privado (block public access, versionado, cifrado, CORS) y las 2 tablas de DynamoDB en modo on-demand | Bucket, 2 tablas |
| 04 | `infra/scripts/deploy/04-lambda.sh` | Log groups con retención, empaquetado ZIP de las 2 Lambdas, creación/actualización de las funciones con sus variables de entorno y la notificación `s3:ObjectCreated` del prefijo `subidas/` | 3 log groups, 2 Lambdas, notificación S3 |
| 05 | `infra/scripts/deploy/05-api-gateway.sh` | HTTP API con CORS, stage `$default` con auto-deploy, integración `AWS_PROXY` (payload 2.0) y las 5 rutas del contrato | 1 API + 5 rutas |
| 06 | `infra/scripts/deploy/06-edge.sh` | OAC, política del bucket, zona de Route 53, certificado ACM con validación DNS, distribución de CloudFront y alias propio | OAC, zona, certificado, distribución |
| 07 | `infra/scripts/deploy/07-monitoreo.sh` | Topic SNS, 5 alarmas de CloudWatch, dashboard de 4 widgets y primera datapoint de las métricas propias | 1 topic, 5 alarmas, 1 dashboard |
| 08 | `infra/scripts/deploy/08-ec2.sh` | AMI de Ubuntu 24.04 por SSM, par de claves, User Data con la prueba de humo, instancia `t3.micro` con EIP, y apagado final | 1 par de claves, 1 instancia, 1 EIP |
| 09 | `infra/scripts/deploy/09-frontend.sh` | Sustituye `REEMPLAZAR` por la URL real de la API en `frontend/js/config.js`, sube el sitio a S3 e invalida la caché de CloudFront | Objetos en S3, 1 invalidación |
| 10 | `infra/scripts/deploy/10-verificacion.sh` | Comprobación final de todos los recursos y de las 5 rutas de la API | Ninguno (solo lectura) |

### Comandos exactos

```bash
cd /home/mista/Escritorio/udea/2026-II/cloud-computing/proyecto-final/encuesta-productos
export AWS_REGION=us-east-1

# 01 — Red: VPC, subredes, IGW, rutas y grupos de seguridad
bash infra/scripts/deploy/01-vpc.sh

# 02 — IAM: 4 roles de mínimo privilegio
bash infra/scripts/deploy/02-iam.sh

# 03 — Almacenamiento: bucket S3 privado y 2 tablas DynamoDB
bash infra/scripts/deploy/03-almacenamiento.sh

# 04 — Lambdas: empaquetado, funciones, variables de entorno y disparador S3
bash infra/scripts/deploy/04-lambda.sh

# 05 — API Gateway HTTP API con las 5 rutas
bash infra/scripts/deploy/05-api-gateway.sh

# 06 — Edge: OAC, Route 53, ACM y CloudFront
bash infra/scripts/deploy/06-edge.sh

# 07 — Observabilidad: alarmas, SNS y dashboard
bash infra/scripts/deploy/07-monitoreo.sh

# 08 — EC2 de pruebas (t3.micro, apagada al final)
bash infra/scripts/deploy/08-ec2.sh

# 09 — Frontend: inyección de la URL de la API, subida a S3 e invalidación
bash infra/scripts/deploy/09-frontend.sh

# 10 — Verificación final
bash infra/scripts/deploy/10-verificacion.sh
```

### Estado de cada script en el repositorio (28/11/2026)

| Script | ¿Existe en el repositorio? |
|---|---|
| `common.sh` | Sí — variables compartidas, funciones `log/ok/warn/err/skip`, `zip_dir` y resolutores de ID de red |
| `01-vpc.sh` | **No todavía.** La red ya está creada en AWS (tabla de la §1) y está verificada. Hay que escribir el script que la recree si se quiere un despliegue desde cero: debe crear la VPC, el IGW, las 3 subredes, las 2 tablas de ruteo con sus *associations*, y los SG `academia-olimpo-sg-bot` (ingress 22 desde `190.68.203.61/32`), `academia-olimpo-sg-lambda` (sin ingress) y `academia-olimpo-sg-db` |
| `02-iam.sh` | Sí |
| `03-almacenamiento.sh` | Sí |
| `04-lambda.sh` | Sí |
| `05-api-gateway.sh` | Sí |
| `06-edge.sh` | Sí |
| `07-monitoreo.sh` | Sí |
| `08-ec2.sh` | Sí |
| `09-frontend.sh` | Sí |
| `10-verificacion.sh` | **No todavía.** Mientras tanto, la verificación se puede hacer con los comandos de la §5 |

### Variables de entorno del despliegue

`common.sh` respeta dos variables del entorno:

```bash
export AWS_REGION=us-east-1     # región de todos los comandos
export ADMIN_IP=190.68.203.61    # única IP con SSH a la EC2
```

Para desplegar en otra IP de administración:

```bash
ADMIN_IP=203.0.113.10 bash infra/scripts/deploy/08-ec2.sh
```

---

## 4. Qué hace cada script, en detalle

### 01 — Red (`01-vpc.sh`)

Crea la red desde cero:

```bash
VPC_ID=$(aws ec2 create-vpc --region us-east-1 --cidr-block 10.20.0.0/16 \
  --query 'Vpc.VpcId' --output text)
aws ec2 create-tags --resources "$VPC_ID" \
  --tags "Key=Name,Value=academia-olimpo-vpc" "Key=Project,Value=academia-olimpo"

IGW_ID=$(aws ec2 create-internet-gateway --query 'InternetGateway.InternetGatewayId' --output text)
aws ec2 attach-internet-gateway --vpc-id "$VPC_ID" --internet-gateway-id "$IGW_ID"

aws ec2 create-subnet --vpc-id "$VPC_ID" --cidr-block 10.20.0.0/24 \
  --availability-zone us-east-1a --map-public-ip-on-launch   # publica
aws ec2 create-subnet --vpc-id "$VPC_ID" --cidr-block 10.20.1.0/24 \
  --availability-zone us-east-1b                              # privada b
aws ec2 create-subnet --vpc-id "$VPC_ID" --cidr-block 10.20.2.0/24 \
  --availability-zone us-east-1c                              # privada c

# Tabla de ruteo publica: 0.0.0.0/0 -> IGW, asociada a la subred publica
# Tabla de ruteo privada: solo la ruta local, asociada a las dos subredes privadas
```

Security groups:

```bash
SG_BOT=$(aws ec2 create-security-group --region us-east-1 \
  --group-name academia-olimpo-sg-bot --description "SSH solo desde la IP del admin" \
  --vpc-id "$VPC_ID" --query 'GroupId' --output text)
aws ec2 authorize-security-group-ingress --group-id "$SG_BOT" \
  --protocol tcp --port 22 --cidr 190.68.203.61/32

# SG de la Lambda: sin ingress; SG de base de datos: reservado para un RDS futuro
```

**Decisión de diseño: no hay NAT Gateway ni VPC Endpoints.** La Lambda vive
fuera de la VPC (no necesita red privada) y solo la EC2 ocupa la subred
pública. Ahorra unos 42 USD/mes.

### 02 — IAM (`02-iam.sh`)

Crea 4 roles con permisos acotados por ARN:

| Rol | Política | Permisos |
|---|---|---|
| `academia-olimpo-lambda-role` | `AccesoApiEncuesta` | `logs:CreateLogStream/PutLogEvents` en su log group · escritura completa solo en `academia-olimpo-votos` · **solo lectura** en `academia-olimpo-catalogo` · `cloudwatch:PutMetricData` con condición `cloudwatch:namespace = EncuestaCloud` |
| `academia-olimpo-catalogo-role` | `AccesoCatalogo` | logs propios · `s3:GetObject` **solo** en `academia-olimpo-frontend/subidas/*` · `dynamodb:PutItem/UpdateItem` **solo** en `academia-olimpo-catalogo` |
| `academia-olimpo-ec2-role` | `AccesoMinimoEC2` | **solo** logs en `/aws/academia/ec2-pruebas` (además crea el instance profile del mismo nombre) |
| `academia-olimpo-oac-role` | `AccesoFrontendCloudFront` | `s3:GetObject` en el bucket del frontend; la *trust policy* exige `aws:SourceAccount` |

### 03 — Almacenamiento (`03-almacenamiento.sh`)

```bash
aws s3api create-bucket --region us-east-1 --bucket academia-olimpo-frontend
aws s3api put-public-access-block --bucket academia-olimpo-frontend \
  --public-access-block-configuration \
  "BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true"
aws s3api put-bucket-versioning --bucket academia-olimpo-frontend \
  --versioning-configuration "Status=Enabled"
aws s3api put-bucket-encryption --bucket academia-olimpo-frontend \
  --server-side-encryption-configuration \
  '{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"AES256"}}]}'

aws dynamodb create-table --table-name academia-olimpo-votos \
  --attribute-definitions "AttributeName=votoId,AttributeType=S" \
  --key-schema "AttributeName=votoId,KeyType=HASH" --billing-mode PAY_PER_REQUEST
aws dynamodb create-table --table-name academia-olimpo-catalogo \
  --attribute-definitions "AttributeName=productoId,AttributeType=S" \
  --key-schema "AttributeName=productoId,KeyType=HASH" --billing-mode PAY_PER_REQUEST
```

El bucket es **privado**: no se sirve con `http://bucket.s3...`; el acceso es por
CloudFront con OAC.

### 04 — Lambdas (`04-lambda.sh`)

1. Crea los 3 log groups y les fija **14 días** de retención (si existieran, AWS
   los crearía sin caducidad).
2. Empaqueta `backend/lambda_api` y `backend/lambda_catalogo` en ZIP con
   `zipfile` (sin `pip install`, sin capas: el runtime ya trae `boto3`).
3. Crea las funciones:

```bash
aws lambda create-function --region us-east-1 \
  --function-name academia-olimpo-api --runtime python3.12 \
  --handler lambda_api.handler.lambda_handler \
  --role arn:aws:iam::914800441079:role/academia-olimpo-lambda-role \
  --zip-file fileb://infra/.build/lambda_api.zip \
  --timeout 30 --memory-size 512 \
  --environment "Variables={TABLA_VOTOS=academia-olimpo-votos,TABLA_CATALOGO=academia-olimpo-catalogo,CW_NAMESPACE=EncuestaCloud,PYTHONUNBUFFERED=1}" \
  --logging-config "LogGroup=/aws/lambda/academia-olimpo-api,LogFormat=JSON"
```

4. Concede a S3 el permiso de invocación y configura la notificación del prefijo
   `subidas/` (el permiso va **antes** que la notificación: si falta, S3 rechaza
   la configuración).

### 05 — API Gateway (`05-api-gateway.sh`)

```bash
aws apigatewayv2 create-api --region us-east-1 \
  --name academia-olimpo-http-api --protocol-type HTTP \
  --cors-configuration '{
    "AllowOrigins": ["https://dhceilu1rskq3.cloudfront.net","https://app.academia-olimpo.app","http://localhost:8000","http://localhost:8099"],
    "AllowMethods": ["GET","POST","OPTIONS"],
    "AllowHeaders": ["Content-Type","Authorization"],
    "MaxAge": 3600
  }'

aws apigatewayv2 create-integration --api-id "$API_ID" \
  --integration-type AWS_PROXY --integration-uri "$ARN_LAMBDA" \
  --payload-format-version "2.0"

aws apigatewayv2 create-route --api-id "$API_ID" --route-key "POST /votos" --target "integrations/$INTEG_ID"
# ... y GET /votos, GET /resultados, GET /catalogo, GET /salud
```

El script deja la URL en `/tmp/opencode/api.env`:

```bash
source /tmp/opencode/api.env
echo "$API_URL"     # https://xhkf9qyfo7.execute-api.us-east-1.amazonaws.com
```

### 06 — Edge (`06-edge.sh`)

1. Crea el OAC `academia-olimpo-oac`.
2. Aplica la política del bucket que deja leer **solo** a CloudFront:

```json
{
  "Sid": "PermitirCloudFrontOAC",
  "Effect": "Allow",
  "Principal": {"Service": "cloudfront.amazonaws.com"},
  "Action": "s3:GetObject",
  "Resource": "arn:aws:s3:::academia-olimpo-frontend/*",
  "Condition": {"StringEquals": {
    "AWS:SourceArn": "arn:aws:cloudfront::914800441079:distribution/EOQV8TMHG9KP3"}}
}
```

3. Crea la zona alojada `academia-olimpo.app` en Route 53 y pide el certificado
   ACM para `app.academia-olimpo.app` con validación DNS (crea el CNAME de
   validación en la propia zona).
4. Crea la distribución de CloudFront con `ViewerProtocolPolicy:
   redirect-to-https` y espera a que pase a `Deployed` (5–15 min).
5. Si el certificado está `ISSUED`, agrega el alias `app.academia-olimpo.app` a
   la distribución y el registro A alias en Route 53. Si el certificado sigue
   `PENDING_VALIDATION`, avisa de que falta delegar el dominio (ver §8).

### 07 — Observabilidad (`07-monitoreo.sh`)

Crea el topic SNS `academia-olimpo-alarmas`, las 5 alarmas y el dashboard
`academia-olimpo-dashboard`, y publica una primera datapoint de las métricas
propias para que el tablero no arranque vacío. Detalle en `docs/monitoreo.md`.

### 08 — EC2 (`08-ec2.sh`)

Crea la VM de pruebas: AMI de Ubuntu 24.04 resuelta por SSM (no se fija un
ID de AMI que caduca), par de claves RSA, User Data que instala AWS CLI v2 y
programa una prueba de humo cada 15 minutos, `t3.micro` en la subred pública con
EIP, y **al final la apaga** (el PDF permite una VM apagada y así solo se pagan
el disco y la IP elástica).

```bash
aws ec2 start-instances --region us-east-1 --instance-ids i-0e7aaac6695fb936f
ssh -i /tmp/opencode/academia-olimpo-key.pem ubuntu@18.206.138.221
```

### 09 — Frontend (`09-frontend.sh`)

Inyecta la URL real de la API en `frontend/js/config.js`, sube el sitio a S3 con
cabeceras de caché y crea una invalidación `/*` en CloudFront para que el
cambio se vea de inmediato.

### 10 — Verificación (`10-verificacion.sh`)

Comprueba que todos los recursos existen y que las 5 rutas de la API responden.
Mientras el script no exista, usar la §5.

---

## 5. Verificación

### 5.1 Recursos

```bash
export AWS_REGION=us-east-1

aws ec2 describe-vpcs --query 'Vpcs[?contains(Tags[?Key==`Name`].Value|[0], `academia-olimpo`)]'
aws s3api list-buckets --query 'Buckets[].Name' --output text
aws dynamodb list-tables --output text
aws lambda list-functions --query 'Functions[?contains(FunctionName,`academia-olimpo`)].FunctionName' --output text
aws apigatewayv2 get-apis --query 'Items[?contains(Name,`academia-olimpo`)].{Id:ApiId,Name:Name}' --output json
aws cloudfront list-distributions --query 'DistributionList.Items[?contains(Comment,`academia-olimpo`)].{Id:Id,Status:Status,Domain:DomainName}' --output json
aws route53 list-hosted-zones --query 'HostedZones[].Name' --output text
aws acm list-certificates --query 'CertificateSummaryList[].{Domain:DomainName,Status:Status}' --output json
aws ec2 describe-instances --query 'Reservations[].Instances[].{Id:InstanceId,State:State.Name,Type:InstanceType}' --output json
aws iam list-roles --query 'Roles[?contains(RoleName,`academia-olimpo`)].RoleName' --output text
aws logs describe-log-groups --query 'logGroups[?contains(logGroupName,`academia-olimpo`)].{N:logGroupName,R:retentionInDays}' --output json
aws cloudwatch describe-alarms --query 'MetricAlarms[].{Name:AlarmName,State:StateValue}' --output json
aws cloudwatch list-dashboards --output json
```

### 5.2 API (las 5 rutas)

```bash
API_URL=$(aws apigatewayv2 get-apis --region us-east-1 \
  --query "Items[?Name=='academia-olimpo-http-api'].ApiEndpoint" --output text)

curl -s "$API_URL/salud"
curl -s "$API_URL/catalogo"
curl -s "$API_URL/votos?limite=3"
curl -s "$API_URL/resultados"
curl -s -X POST "$API_URL/votos" -H 'Content-Type: application/json' \
  -d '{"producto": "Prueba de despliegue", "puntaje": 4}'
```

Salidas verificadas:

```json
{"status":"ok","servicio":"encuesta-productos-api","version":"1.0.0"}
{"catalogo":[{"nombre":"Monitor de 27 pulgadas","productoId":"P-002"},{"nombre":"Silla de oficina","productoId":"P-003"},{"nombre":"Teclado mecanico","productoId":"P-001"}]}
{"votos":[{"comentario":"Se ve muy bien, lo recomiendo","producto":"Monitor de 27 pulgadas","votoId":"9ab0029aa3784c5c812c7813be0b050c","fecha":"2026-11-28T23:08:49+00:00","puntaje":4}]}
{"resultados":[{"producto":"Teclado mecanico","totalVotos":1,"promedio":5.0,"distribucion":{"1":0,"2":0,"3":0,"4":0,"5":1}}, ...]}
{"votoId":"...","producto":"Prueba de despliegue","puntaje":4,"mensaje":"Voto registrado correctamente."}
```

### 5.3 Frontend servido por CloudFront

```bash
CF_DOMAIN=$(aws cloudfront get-distribution --id EOQV8TMHG9KP3 --query 'Distribution.DomainName' --output text)
curl -s -o /dev/null -w 'HTTP %{http_code}\n' "https://$CF_DOMAIN/index.html"
curl -s -o /dev/null -w 'HTTP %{http_code}\n' "https://$CF_DOMAIN/css/styles.css"
curl -s -o /dev/null -w 'HTTP %{http_code}\n' "https://$CF_DOMAIN/js/app.js"
```

---

## 6. Deshacer el despliegue (rollback completo)

Orden inverso al de creación. **Antes de borrar nada**, descargar los datos que
interesen: los votos están en DynamoDB y el catálogo se puede volver a subir
desde el CSV.

```bash
export AWS_REGION=us-east-1

# --- 1. Frontend: deshabilitar la distribucion de CloudFront ---
# CloudFront exige que la distribucion este deshabilitada antes de borrarla.
DIST_ID=EOQV8TMHG9KP3
ETAG=$(aws cloudfront get-distribution --id "$DIST_ID" --query ETag --output text)
aws cloudfront get-distribution --id "$DIST_ID" \
  --query 'Distribution.DistributionConfig' --output json > /tmp/dist.json
python3 - <<'PYEOF'
import json
cfg = json.load(open("/tmp/dist.json"))
cfg["Enabled"] = False
json.dump(cfg, open("/tmp/dist-off.json", "w"))
PYEOF
aws cloudfront update-distribution --id "$DIST_ID" --if-match "$ETAG" \
  --distribution-config file:///tmp/dist-off.json
# (esperar a que el estado vuelva a Deployed antes de borrarla)

# --- 2. Route 53: borrar el alias (si se creo) y la zona ---
# El alias solo existe si el certificado llego a ISSUED; si no, este comando
# falla con "InvalidChangeBatch" y se puede saltar.
aws route53 change-resource-record-sets --hosted-zone-id Z04588921VAHG8M3Z3UU0 \
  --change-batch '{"Changes":[{"Action":"DELETE","ResourceRecordSet":{"Name":"app.academia-olimpo.app","Type":"A","AliasTarget":{"HostedZoneId":"Z2FDTNDATAQYW2","DNSName":"EOQV8TMHG9KP3.cloudfront.net","EvaluateTargetHealth":false}}}]}' || true
aws route53 delete-hosted-zone --id Z04588921VAHG8M3Z3UU0

# --- 3. CloudFront: borrar la distribucion y el OAC ---
aws cloudfront delete-distribution --id EOQV8TMHG9KP3 --if-match "$(aws cloudfront get-distribution --id EOQV8TMHG9KP3 --query ETag --output text)"
aws cloudfront delete-origin-access-control --id E3T8HDFGD4OJ3W

# --- 4. ACM: borrar el certificado ---
aws acm delete-certificate --certificate-arn arn:aws:acm:us-east-1:914800441079:certificate/a4351a4b-ccdc-41d9-8d21-b2271eed9fbd

# --- 5. API Gateway ---
aws apigatewayv2 delete-api --region us-east-1 --api-id xhkf9qyfo7

# --- 6. Lambdas ---
aws lambda delete-function --region us-east-1 --function-name academia-olimpo-api
aws lambda delete-function --region us-east-1 --function-name academia-olimpo-catalogo

# --- 7. S3: vaciar y borrar el bucket (primero quitar la notificacion) ---
aws s3api put-bucket-notification-configuration --bucket academia-olimpo-frontend --notification-configuration '{}'
aws s3 rm s3://academia-olimpo-frontend --recursive
aws s3api delete-bucket --bucket academia-olimpo-frontend

# --- 8. DynamoDB ---
aws dynamodb delete-table --region us-east-1 --table-name academia-olimpo-votos
aws dynamodb delete-table --region us-east-1 --table-name academia-olimpo-catalogo

# --- 9. EC2: terminar la instancia, liberar la IP y borrar el par de claves ---
aws ec2 terminate-instances --region us-east-1 --instance-ids i-0e7aaac6695fb936f
aws ec2 wait instance-terminated --region us-east-1 --instance-ids i-0e7aaac6695fb936f
aws ec2 release-address --region us-east-1 --allocation-id eipalloc-061b3fc1adee71283
aws ec2 release-address --region us-east-1 --allocation-id eipalloc-085981e57a8d77acc
aws ec2 delete-key-pair --region us-east-1 --key-name academia-olimpo-key

# --- 10. Observabilidad ---
aws cloudwatch delete-alarms --region us-east-1 --alarm-names LambdaErrores LambdaThrottles LambdaLatenciaAlta CatalogoErrores VotosFallidos
aws cloudwatch delete-dashboards --region us-east-1 --dashboard-names academia-olimpo-dashboard
aws sns delete-topic --region us-east-1 --topic-arn arn:aws:sns:us-east-1:914800441079:academia-olimpo-alarmas
aws logs delete-log-group --region us-east-1 --log-group-name /aws/lambda/academia-olimpo-api
aws logs delete-log-group --region us-east-1 --log-group-name /aws/lambda/academia-olimpo-catalogo
aws logs delete-log-group --region us-east-1 --log-group-name /aws/academia/ec2-pruebas

# --- 11. IAM: políticas inline, roles e instance profile ---
for rol in academia-olimpo-lambda-role academia-olimpo-catalogo-role academia-olimpo-ec2-role academia-olimpo-oac-role; do
  aws iam list-role-policies --role-name "$rol" --query 'PolicyNames[]' --output text |
    xargs -r -I{} aws iam delete-role-policy --role-name "$rol" --policy-name {}
  aws iam delete-role --role-name "$rol"
done
aws iam delete-instance-profile --instance-profile-name academia-olimpo-ec2-role

# --- 12. Red: subredes, tabla de ruteo, IGW y VPC ---
aws ec2 delete-subnet --region us-east-1 --subnet-id subnet-02384771791ebf434
aws ec2 delete-subnet --region us-east-1 --subnet-id subnet-01cc296438b666fe4
aws ec2 delete-subnet --region us-east-1 --subnet-id subnet-05ded42c52a6b928e
aws ec2 delete-route-table --region us-east-1 --route-table-id rtb-03bc4f9abafaa299b
aws ec2 delete-route-table --region us-east-1 --route-table-id rtb-0f6f49d1059834c58
aws ec2 detach-internet-gateway --vpc-id vpc-05808cd9f41b11680 --internet-gateway-id igw-0d9802442292e6fd2
aws ec2 delete-internet-gateway --region us-east-1 --internet-gateway-id igw-0d9802442292e6fd2
aws ec2 delete-security-group --region us-east-1 --group-id sg-0fb246e3125a8ccef
aws ec2 delete-security-group --region us-east-1 --group-id sg-02319d744ad5fc7d3
aws ec2 delete-security-group --region us-east-1 --group-id sg-02c50f21eb7c154a4
aws ec2 delete-vpc --region us-east-1 --vpc-id vpc-05808cd9f41b11680
```

Notas de seguridad al deshacer:

- `delete-vpc` falla si queda algún recurso dentro (por eso el orden importa:
  primero subredes, luego rutas, IGW, SGs y por último la VPC).
- La VPC, el IGW y los SG **no afectan al costo** (no hay NAT Gateway ni
  endpoints). Se pueden dejar si se va a reejecutar `01-vpc.sh` más adelante.
- El bucket tiene versionado: `aws s3 rm s3://academia-olimpo-frontend --recursive`
  crea *marcadores de eliminación* por versión; para borrarlo todo de verdad:

```bash
aws s3api list-object-versions --bucket academia-olimpo-frontend \
  --query 'Versions[].{K:Key,V:VersionId}' --output json |
while read -r obj; do
  KEY=$(echo "$obj" | python3 -c 'import sys,json; print(json.load(sys.stdin)["K"])')
  VER=$(echo "$obj" | python3 -c 'import sys,json; print(json.load(sys.stdin)["V"])')
  aws s3api delete-object --bucket academia-olimpo-frontend --key "$KEY" --version-id "$VER"
done
aws s3api delete-bucket --bucket academia-olimpo-frontend
```

- Los recursos del otro proyecto de la cuenta (`crud-vehiculos-*`) **no se
  tocan**: los scripts solo operan sobre nombres con prefijo `academia-olimpo`.

---

## 7. Decisiones de costo

| Decisión | Motivo | Ahorro |
|---|---|---|
| **Sin NAT Gateway** | La Lambda vive fuera de la VPC y solo la EC2 necesita salida a internet (y usa IP pública). El NAT Gateway cobra por hora *y* por GB procesado | ~42 USD/mes |
| **Sin VPC Endpoints** | Igual que el NAT: crear endpoints para S3/DynamoDB costaría ~21 USD/mes cada uno | ~21 USD/mes por endpoint |
| **Sin RDS** | Los datos son documentos simples (votos y productos) con clave primaria conocida: DynamoDB on-demand paga por petición y no exige dimensionar ni parchear un motor | Un `db.t3.micro` RDS en rotación cuesta ~15–25 USD/mes |
| **Lambda fuera de la VPC** | Evita el peaje del VPC (NAT, endpoints, ENI) y el cold start es más corto | Ver arriba |
| **DynamoDB PAY_PER_REQUEST** | Sin capacidad provisionada: se paga por petición real, no por lo reservado | ~0 USD con el volumen del proyecto |
| **HTTP API en vez de REST API** | REST API cobra 4,50 USD por millón de peticiones; HTTP API no cobra el primer millón al mes | ~4,50 USD/mes |
| **EC2 apagada por defecto** | El PDF permite una VM apagada si solo se usa para pruebas. Apagada solo se pagan el disco (EBS gp3, 8 GB) y la IP elástica | ~7,60 USD/mes |
| **CloudWatch Logs con 14 días** | La retención por defecto es "nunca"; 14 días es suficiente para una entrega académica y evita el costo de guardado indefinido | — |
| **Solo 3 métricas propias** | Las métricas nativas de Lambda y DynamoDB no cuestan; las propias sí (0,30 USD por métrica al mes) | — |

Estimación completa, generada con la AWS Price List API:

```bash
python3 scripts/costos/estimar-costos.py
```

Resultado (`docs/10-costos/estimacion-costos.md`):

| Escenario | Costo mensual |
|---|---|
| Con la EC2 encendida 24/7 | **49,81 USD** |
| Con la EC2 apagada (opción que permite el PDF) | **42,22 USD** |

> La estimación cuenta **2** métricas propias; el código publica **3**
> (`VotosRegistrados`, `PuntajeAcumulado`, `VotosFallidos`), así que el costo
> real de CloudWatch es 0,30 USD/mes mayor de lo estimado. Corrección
> pendiente en `scripts/costos/estimar-costos.py`.

---

## 8. Problemas conocidos y acciones manuales pendientes

| # | Situación verificada | Impacto | Qué hacer |
|---|---|---|---|
| 1 | `academia-olimpo.app` **no está registrado** en un registrador de dominios: la zona de Route 53 existe pero el dominio no está delegado en sus nameservers | El certificado ACM queda en `PENDING_VALIDATION` y el alias `app.academia-olimpo.app` no se activa. **El sitio sí funciona** en `https://dhceilu1rskq3.cloudfront.net` con el certificado por defecto de CloudFront | Delegar el dominio en un registrador con los NS de la zona (`ns-1539.awsdns-00.co.uk`, `ns-1209.awsdns-23.org`, `ns-861.awsdns-43.net`, `ns-24.awsdns-03.com`). ACM emitirá solo el certificado y, al reejecutar `06-edge.sh`, se agrega el alias y el registro A automáticamente |
| 2 | ~~La distribución de CloudFront no tiene `DefaultRootObject`~~ | **Resuelto**: `06-edge.sh` fija `DefaultRootObject: "index.html"` y asocia la CloudFront Function `indice-html`. `GET /` devuelve **200** | — |
| 3 | `09-frontend.sh` usa `aws s3 sync --delete` | Borra del bucket lo que no esté en `frontend/`, **incluido `subidas/productos.csv`**. El catálogo en DynamoDB no se borra, pero el CSV sí | Volver a subir el CSV después de la sincronización |
| 4 | El topic SNS `academia-olimpo-alarmas` no tiene suscripciones | Las alarmas cambian de estado, pero no notifican a nadie | `aws sns subscribe --region us-east-1 --topic-arn arn:aws:sns:us-east-1:914800441079:academia-olimpo-alarmas --protocol email --notification-endpoint correo@dominio.com` (llega un correo de confirmación) |
| 5 | ~~El SG de la VM se llama `academia-olimpo-sg-bot` en AWS, pero `ARQUITECTURA.md` §1 lo llama `academia-olimpo-sg-ec2`~~ | **Resuelto**: `ARQUITECTURA.md` §1 ya usa el nombre real (`academia-olimpo-sg-bot`) | — |
| 6 | ~~`01-vpc.sh` y `10-verificacion.sh` no están escritos~~ | **Resuelto**: los dos scripts existen y `10-verificacion.sh` da 0 fallos | — |
| 7 | El screenshot literal de la calculadora de costos de AWS no está en el repositorio | El requisito de costos queda parcial | Capturar la calculadora (calculator.aws) y versionar la imagen en `docs/10-costos/` |
