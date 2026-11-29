# Variables de entorno — Encuesta de Productos (EncuestaCloud)

Las variables se dividen en tres grupos según dónde se consumen: la **Lambda de
la API**, la **Lambda de catálogo** y el **frontend** (que no usa variables de
entorno sino una constante de JavaScript, porque el frontend es estático y no
tienemotor de plantillas ni build).

Ninguna variable contiene secretos: todas son nombres de recursos públicos de la
cuenta. Ninguna variable se fija en el código de forma obligatoria: el código
tiene valores por defecto y el despliegue los sobreescribe.

---

## 1. Lambda de la API — `academia-olimpo-api`

Handler: `lambda_api.handler.lambda_handler` · Runtime Python 3.12 · 512 MB ·
timeout 30 s · Rol `academia-olimpo-lambda-role`.

| Variable | Valor por defecto | Obligatoria | Efecto si se cambia |
|---|---|---|---|
| `TABLA_VOTOS` | `academia-olimpo-votos` | No (tiene por defecto) | Tabla de DynamoDB donde se escriben y leen los votos. **Restricción:** `backend/lambda_api/lib/dynamo.py` solo admite los nombres `academia-olimpo-votos` y `academia-olimpo-catalogo`; con cualquier otro nombre la Lambda responde `500` con el mensaje `Tabla no soportada por este handler: <nombre>`. |
| `TABLA_CATALOGO` | `academia-olimpo-catalogo` | No (tiene por defecto) | Tabla de DynamoDB de la que se lee el catálogo de productos. Misma restricción de nombres que `TABLA_VOTOS`. |
| `CW_NAMESPACE` | `EncuestaCloud` | No (tiene por defecto) | Namespace de CloudWatch donde se publican las métricas propias (`VotosRegistrados`, `PuntajeAcumulado`, `VotosFallidos`). El rol de ejecución solo tiene `cloudwatch:PutMetricData` **con la condición** `cloudwatch:namespace = EncuestaCloud`: si se cambia el namespace hay que cambiar también esa condición en el rol. |
| `PYTHONUNBUFFERED` | `1` (lo fija el script de despliegue) | No | Desactiva el buffer de salida de Python para que los logs aparezcan de inmediato en CloudWatch Logs. AWS ya lo fija por defecto en el runtime gestionado; el script lo declara de forma explícita. |

### Fijarlas en el despliegue

En el script `infra/scripts/deploy/04-lambda.sh` se construyen como un solo
bloque `Variables={...}`:

```bash
ENV_API="Variables={TABLA_VOTOS=${TABLE_VOTOS},TABLA_CATALOGO=${TABLE_CATALOGO},CW_NAMESPACE=${CW_NAMESPACE},PYTHONUNBUFFERED=1}"

aws lambda update-function-configuration --region us-east-1 \
  --function-name academia-olimpo-api \
  --environment "$ENV_API" --timeout 30 --memory-size 512
```

Los nombres salen de `infra/scripts/deploy/common.sh`
(`TABLE_VOTOS=academia-olimpo-votos`, `TABLE_CATALOGO=academia-olimpo-catalogo`,
`CW_NAMESPACE=EncuestaCloud`), así que cambiar el destino del despliegue es
cambiar esas tres variables y reejecutar el script.

Para cambiar una variable sobre un despliegue ya hecho, sin reejecutar todo:

```bash
aws lambda update-function-configuration --region us-east-1 \
  --function-name academia-olimpo-api \
  --environment 'Variables={TABLA_VOTOS=academia-olimpo-votos,TABLA_CATALOGO=academia-olimpo-catalogo,CW_NAMESPACE=EncuestaCloud,PYTHONUNBUFFERED=1}'
```

Comprobar el valor effective en AWS:

```bash
aws lambda get-function-configuration --region us-east-1 \
  --function-name academia-olimpo-api --query 'Environment.Variables' --output json
```

### Fijarlas en la consola de AWS

`Lambda` → `academia-olimpo-api` → `Configuration` → `Environment variables` →
`Edit` → añadir o modificar la variable → `Save`. Cada guardado redeploya la
función (creates a nueva versión y actualiza el puntero `$LATEST`).

---

## 2. Lambda de catálogo — `academia-olimpo-catalogo`

Handler: `lambda_catalogo.handler.lambda_handler` · Runtime Python 3.12 · 256 MB
· timeout 30 s · Rol `academia-olimpo-catalogo-role` · disparador
`s3:ObjectCreated:*` con filtro de prefijo `subidas/`.

| Variable | Valor por defecto | Obligatoria | Efecto si se cambia |
|---|---|---|---|
| `BUCKET_CATALOGOS` | `academia-olimpo-frontend` | No (tiene por defecto) | Bucket del que se leen los CSV. La Lambda **ignora** cualquier evento cuyo `bucket.name` sea distinto de este valor (`continue`), por eso el valor debe coincidir con el bucket real de la notificación. |
| `TABLA_CATALOGO` | `academia-olimpo-catalogo` | No (tiene por defecto) | Tabla de DynamoDB donde se escribe un item por producto (`productoId` + `nombre`). Debe ser la misma tabla que lee la Lambda de la API con `TABLA_CATALOGO`, o el frontend no verá los productos. |
| `PYTHONUNBUFFERED` | `1` | No | Igual que en la Lambda de la API. |

### Fijarlas en el despliegue

```bash
ENV_CAT="Variables={BUCKET_CATALOGOS=${BUCKET_NAME},TABLA_CATALOGO=${TABLE_CATALOGO},PYTHONUNBUFFERED=1}"

aws lambda update-function-configuration --region us-east-1 \
  --function-name academia-olimpo-catalogo \
  --environment "$ENV_CAT" --timeout 30 --memory-size 256
```

Si cambia `BUCKET_CATALOGOS`, hay que rehacer también la notificación del
bucket, porque el ARN de la Lambda en la notificación no depende del nombre del
bucket pero el filtro de prefijo sí:

```bash
aws s3api put-bucket-notification-configuration --bucket academia-olimpo-frontend \
  --notification-configuration '{
    "LambdaFunctionConfigurations": [{
      "Id": "catalogo-productos",
      "LambdaFunctionArn": "arn:aws:lambda:us-east-1:914800441079:function:academia-olimpo-catalogo",
      "Events": ["s3:ObjectCreated:*"],
      "Filter": {"Key": {"FilterRules": [{"Name": "prefix", "Value": "subidas/"}]}}
    }]
  }'
```

---

## 3. Frontend — `frontend/js/config.js`

El frontend es HTML + CSS + JavaScript puro servido desde S3 por CloudFront. No
tiene variables de entorno: la configuración se resuelve en **tiempo de
despliegue**, con una sustitución de texto dentro del archivo.

| Constante | Valor en el repositorio | Obligatoria | Efecto |
|---|---|---|---|
| `API_BASE` | `"https://xhkf9qyfo7.execute-api.us-east-1.amazonaws.com"` (ya sustituida por `09-frontend.sh`; en el repositorio original el valor es `"https://REEMPLAZAR.execute-api.us-east-1.amazonaws.com"`) | Sí (debe quedar con la URL real) | Origen de todas las peticiones a la API. Es el **único** archivo donde vive esa URL. Mientras contenga `REEMPLAZAR`, el frontend funciona en modo "sin API": `apiConfigurada()` devuelve `false` y la interfaz avisa en lugar de fallar. |
| `API_TIMEOUT_MS` | `10000` | No | Tiempo máximo de espera por petición (`AbortController`). |
| `LIMITE_VOTOS` | `25` | No | Cuántos votos recientes pide el frontend en `GET /votos`. |
| `PUNTAJE_MIN` / `PUNTAJE_MAX` | `1` / `5` | No | Réplica del contrato de validación del backend; se usan para pintar la escala y validar en cliente. |
| `PRODUCTO_MIN` / `PRODUCTO_MAX` | `2` / `80` | No | Ídem para el nombre del producto. |
| `COMENTARIO_MAX` | `300` | No | Ídem para el comentario. |
| `PRODUCTOS_EJEMPLO` | 5 productos de muestra | No | Catálogo de respaldo: se usa si `GET /catalogo` devuelve vacío o falla, para que el formulario siga siendo utilizable. |
| `AUTH.tokenKey` / `AUTH.usuarioKey` | `encuesta-productos.token` / `encuesta-productos.usuario` | No | Claves de `sessionStorage` donde se guarda la sesión. Nunca en `localStorage`. |

### Fijarla en el despliegue

El script `infra/scripts/deploy/09-frontend.sh` sustituye el marcador por la
URL real de API Gateway y sube el resultado al bucket:

```bash
# 1. Resolver la URL de la API
API_URL="$(aws apigatewayv2 get-apis --region us-east-1 \
  --query "Items[?Name=='academia-olimpo-http-api'].ApiEndpoint" --output text)"

# 2. Sustituir el marcador en frontend/js/config.js
python3 - frontend/js/config.js "$API_URL" <<'PY'
import re, sys
ruta, api = sys.argv[1], sys.argv[2]
texto = open(ruta, encoding="utf-8").read()
texto = re.sub(r"https://REEMPLAZAR\.execute-api\.[^\"]+", api, texto)
open(ruta, "w", encoding="utf-8").write(texto)
PY

# 3. Subir el sitio y invalidar la caché de CloudFront
aws s3 sync frontend s3://academia-olimpo-frontend/ --delete \
  --exclude "*.md" --exclude "*.py" --cache-control "public,max-age=300"
aws cloudfront create-invalidation --distribution-id EOQV8TMHG9KP3 --paths "/*"
```

Verificar que la sustitución quedó aplicada:

```bash
grep -n "API_BASE =" frontend/js/config.js
```

Resultado esperado tras el despliegue (estado actual del repositorio):

```js
export const API_BASE = "https://xhkf9qyfo7.execute-api.us-east-1.amazonaws.com";
```

El script `09-frontend.sh` solo sustituye si el archivo **contiene** la cadena
`REEMPLAZAR`; si ya tiene la URL definitiva, lo salta y deja el archivo como
está. Para volver al marcador de origen (por ejemplo, para trabajar contra la
API simulada local), basta reescribir la constante a mano.

> **Advertencia sobre `aws s3 sync --delete`:** borra del bucket los objetos que no
> estén en `frontend/`, y eso incluye `subidas/productos.csv`, que es el CSV del
> catálogo cargado en DynamoDB. Si el catálogo ya estaba cargado, hay que volver
> a subir el CSV después de la sincronización (ver `docs/pruebas.md`, caso 11).

### Desarrollo local

Para probar el frontend contra la API real en local, basta con dejar la URL
definitiva en `config.js` (o cambiarla a mano y **no** volver a subir el archivo
al bucket). La CSP de `frontend/index.html` permite como origen de conexión
`https://*.execute-api.us-east-1.amazonaws.com`, y el CORS de API Gateway
permite `http://localhost:8000` y `http://localhost:8099`.

---

## 4. Variables del propio despliegue (no viajan a la Lambda)

`infra/scripts/deploy/common.sh` centraliza los nombres de todos los recursos.
No son variables de entorno del runtime, pero son las que gobiernan qué se
despliega.

| Variable | Valor | Uso |
|---|---|---|
| `PROJECT` | `academia-olimpo` | Prefijo de todos los nombres de recurso |
| `REGION` | `${AWS_REGION:-us-east-1}` | Región de todos los comandos |
| `VPC_NAME` / `VPC_CIDR` | `academia-olimpo-vpc` / `10.20.0.0/16` | Red |
| `SUBNET_PUB_NAME` | `academia-olimpo-public-a` | Subred pública de la EC2 |
| `SG_EC2_NAME` | `academia-olimpo-sg-bot` | SG de la VM de pruebas (nombre real en AWS) |
| `BUCKET_NAME` | `academia-olimpo-frontend` | Bucket del frontend y de los CSV |
| `BUCKET_CATALOG_PREFIX` | `subidas/` | Prefijo que dispara la Lambda de catálogo |
| `LAMBDA_API_NAME` / `LAMBDA_CATALOGO_NAME` | `academia-olimpo-api` / `academia-olimpo-catalogo` | Funciones |
| `HTTP_API_NAME` | `academia-olimpo-http-api` | API Gateway |
| `HOSTED_ZONE_NAME` / `DOMAIN` | `academia-olimpo.app` / `app.academia-olimpo.app` | Route 53 y ACM |
| `DISTRIBUTION_COMMENT` | `academia-olimpo frontend` | Identificador de la distribución en CloudFront |
| `LOG_GROUP_API` / `LOG_GROUP_CATALOGO` / `LOG_GROUP_EC2` | `/aws/lambda/academia-olimpo-api`, `/aws/lambda/academia-olimpo-catalogo`, `/aws/academia/ec2-pruebas` | Log groups con retención 14 días |
| `LOG_RETENTION_DAYS` | `14` | Retención de logs |
| `DASHBOARD_NAME` | `academia-olimpo-dashboard` | Tablero de CloudWatch |
| `ROLE_API_NAME` / `ROLE_CATALOGO_NAME` / `ROLE_EC2_NAME` / `ROLE_OAC_NAME` | `academia-olimpo-lambda-role`, `academia-olimpo-catalogo-role`, `academia-olimpo-ec2-role`, `academia-olimpo-oac-role` | Roles IAM |
| `ADMIN_IP` | `190.68.203.61` | Única IP con permiso de SSH a la EC2 |
| `AMI_UBUNTU` | `/aws/service/canonical/ubuntu/server/24.04/stable/current/amd64/hvm/ebs-gp3/ami-id` | AMI resuelta por SSM (no se fija un ID que caduca) |
| `TAG_PROJECT` / `TAG_OWNER` | `academia-olimpo` / `udea-cloud-2026-II` | Etiquetas de trazabilidad |

Para usar otro nombre de proyecto o otra IP de administración:

```bash
ADMIN_IP=190.68.203.61 bash infra/scripts/deploy/08-ec2.sh
```

---

## 5. Resumen: qué variable tocar para qué

| Quiero… | Variable a tocar | Dónde |
|---|---|---|
| Cambiar las tablas de DynamoDB | `TABLA_VOTOS`, `TABLA_CATALOGO` | Entorno de ambas Lambdas (y `common.sh`) |
| Cambiar el bucket de los CSV | `BUCKET_CATALOGOS` | Entorno de `academia-olimpo-catalogo` |
| Cambiar el namespace de métricas | `CW_NAMESPACE` | Entorno de `academia-olimpo-api` **y** la condición del rol `academia-olimpo-lambda-role` |
| Cambiar la URL de la API en el navegador | `API_BASE` | `frontend/js/config.js` (sustitución en el despliegue) |
| Cambiar la IP con acceso por SSH | `ADMIN_IP` | `common.sh` y regla del SG `academia-olimpo-sg-bot` |
| Cambiar la región o el prefijo de recursos | `REGION`, `PROJECT` | `common.sh` |
