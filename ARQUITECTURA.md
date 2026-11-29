# Arquitectura definitiva — Encuesta de Productos (EncuestaCloud)

> **Fuente de verdad única.** Todo lo que se despliegue, se documente o se dibuje
> debe corresponder exactamente a este documento. Si algo cambia aquí, cambia en
> todas partes.

- **Proyecto:** Encuesta de Productos — app web serverless de votación por producto.
- **Región:** `us-east-1` · **Cuenta AWS:** `914800441079`
- **Frontend desplegado:** `https://dhceilu1rskq3.cloudfront.net`
- **API desplegada:** `https://xhkf9qyfo7.execute-api.us-east-1.amazonaws.com` (API Gateway HTTP API, id `xhkf9qyfo7`)
- **Consola:** https://us-east-1.console.aws.amazon.com
- **VPC:** `academia-olimpo-vpc` · CIDR `10.20.0.0/16` · ID `vpc-05808cd9f41b11680`
- **IGW:** `igw-0d9802442292e6fd2`
- **Prefijo de nombres:** `academia-olimpo-*` (no tocar recursos de `crud-vehiculos`)

---

## 1. Topología de red

| Recurso | Nombre | CIDR / AZ | ID |
|---|---|---|---|
| VPC | `academia-olimpo-vpc` | `10.20.0.0/16` | `vpc-05808cd9f41b11680` |
| Subred **pública** | `academia-olimpo-public-a` | `10.20.0.0/24` · us-east-1a | `subnet-02384771791ebf434` |
| Subred privada | `academia-olimpo-private-b` | `10.20.1.0/24` · us-east-1b | `subnet-01cc296438b666fe4` |
| Subred privada | `academia-olimpo-private-c` | `10.20.2.0/24` · us-east-1c | `subnet-05ded42c52a6b928e` |
| Tabla de ruteo pública | `academia-olimpo-rt-public` | `0.0.0.0/0` → IGW | `rtb-03bc4f9abafaa299b` |
| Tabla de ruteo privada | `academia-olimpo-rt-private` | solo ruta local | `rtb-0f6f49d1059834c58` |

**Security Groups**

| SG | ID | Reglas |
|---|---|---|
| `academia-olimpo-sg-bot` | `sg-0fb246e3125a8ccef` | ingress 22/tcp desde `190.68.203.61/32` (solo admin); egress 443, 22→admin |
| `academia-olimpo-sg-lambda` | `sg-02319d744ad5fc7d3` | sin ingress; egress 443 |
| `academia-olimpo-sg-db` | `sg-02c50f21eb7c154a4` | reservado para recursos de base de datos futuros |

> **Decisión de diseño (sin NAT Gateway).** No se crea NAT Gateway ni VPC
> Endpoints: ahorra ~$42/mes. La Lambda vive **fuera de la VPC** (no necesita
> red privada) y solo el EC2 ocupa la subred pública. Las subredes privadas
> quedan reservadas para un futuro RDS sin recursos hoy.

---

## 2. Servicios desplegados

### 2.1 Almacenamiento

| Servicio | Nombre | Notas |
|---|---|---|
| Amazon S3 | `academia-olimpo-frontend` | **Privado**: `BlockPublicAccess` total, versionado, cifrado SSE-S3. Contains el frontend (raíz) y el prefijo `subidas/` para los CSV de catálogo. Se sirve por CloudFront con **OAC**. |
| Amazon DynamoDB | `academia-olimpo-votos` | PK `votoId` (S), PAY_PER_REQUEST. Votos de la encuesta. |
| Amazon DynamoDB | `academia-olimpo-catalogo` | PK `productoId` (S), PAY_PER_REQUEST. Catálogo de productos voters. |

### 2.2 Cómputo y aplicación

| Servicio | Nombre | Notas |
|---|---|---|
| AWS Lambda | `academia-olimpo-api` | Python 3.12, 512 MB, timeout 30 s. **Sin dependencias** (solo `boto3`, incluido en el runtime). Handler: `lambda_api.handler.lambda_handler`. |
| AWS Lambda | `academia-olimpo-catalogo` | Python 3.12, 256 MB. Disparador **S3** `ObjectCreated` en el prefijo `subidas/`. Handler: `lambda_catalogo.handler.lambda_handler`. |
| Amazon EC2 | `academia-olimpo-pruebas` | `t3.micro`, Ubuntu 24.04, EIP, en subred pública, **apagada** por defecto (el PDF lo permite). Es la VM de pruebas: verifica conectividad, IAM y el smoke test del frontend. |
| Amazon API Gateway | `academia-olimpo-http-api` | **HTTP API** (no REST API). CORS `allowedOrigins` = dominio de CloudFront + `http://localhost:8000` para desarrollo. |

### 2.3 Edge y dominio

| Servicio | Nombre | Notas |
|---|---|---|
| Amazon CloudFront | `academia-olimpo` | Origen S3 con **Origin Access Control (OAC)**. ID `EOQV8TMHG9KP3`. `DefaultRootObject: index.html` y una CloudFront Function que sirve `index.html` en la raíz. HTTPS obligatorio, HTTP → redirección 301. |
| Amazon Route 53 | `encuesta-cloud.app` | Zona alojada pública; registro `A` alias `app.encuesta-cloud.app` → CloudFront. |
| Certificate HTTPS | CloudFront | `CloudFrontDefaultCertificate`: CloudFront aporta el certificado y el dominio de origen, sin costo y sin registrar el dominio. |

### 2.4 Observabilidad

| Recurso | Nombre | Notas |
|---|---|---|
| CloudWatch Logs | `/aws/lambda/academia-olimpo-api` | Retención **14 días** |
| CloudWatch Logs | `/aws/lambda/academia-olimpo-catalogo` | Retención **14 días** |
| CloudWatch Logs | `/aws/academia/ec2-pruebas` | Retención 14 días |
| Métrica propia | `VotosRegistrados` | `Count` de votos creados, publicada por la Lambda API (namespace `EncuestaCloud`) |
| Métrica propia | `PuntajeAcumulado` | `Sum` de las notas de los votos (sirve para el promedio) |
| Métrica propia | `VotosFallidos` | `Count` de votos rechazados por validación |
| Alarmas | `LambdaErrores`, `LambdaThrottles`, `LambdaLatenciaAlta` (p95 > 3 s), `CatalogoErrores`, `VotosFallidos` (> 20 en 5 min) | |
| Dashboard | `academia-olimpo-dashboard` | Invocaciones, errores, duración, votos, resultados |

### 2.5 IAM (mínimo privilegio)

| Rol | Permisos |
|---|---|
| `academia-olimpo-lambda-role` | `logs:*` en sus log groups · `dynamodb:PutItem/GetItem/Scan/Query` **solo** en los ARNs de las 2 tablas · `cloudwatch:PutMetricData` en namespace `EncuestaCloud` |
| `academia-olimpo-catalogo-role` | `logs:*` en su log group · `s3:GetObject` **solo** en `academia-olimpo-frontend/subidas/*` · `dynamodb:PutItem` **solo** en `academia-olimpo-catalogo` |
| `academia-olimpo-ec2-role` | `logs:*` en `/aws/academia/ec2-pruebas` — **nada más** (el bot no existe; el rol queda mínimo por diseño) |
| `academia-olimpo-oac-role` | `s3:GetObject` en `academia-olimpo-frontend`. Con Origin Access Control, el tráfico real lo autoriza el **servicio** `cloudfront.amazonaws.com` mediante la política del bucket (más acotado: solo para esta distribución); este rol queda para inspección manual. |

---

## 3. Contrato de la API

Base: `https://{apiId}.execute-api.us-east-1.amazonaws.com` (el `apiId` se obtiene con
`aws apigatewayv2 get-apis --name academia-olimpo-http-api`).

| Método | Ruta | Request | Respuesta |
|---|---|---|---|
| `POST` | `/votos` | `{"producto": str(2-80), "puntaje": int(1-5), "comentario": str(≤300, opcional)}` | `201` `{"votoId","producto","puntaje","mensaje"}` |
| `GET` | `/votos?limite=50` | — | `200` `{"votos":[{"votoId","producto","puntaje","comentario","fecha"}]}` |
| `GET` | `/resultados` | — | `200` `{"resultados":[{"producto","totalVotos","promedio","distribucion":{"1":n,…,"5":n}}]}` |
| `GET` | `/catalogo` | — | `200` `{"catalogo":[{"productoId","nombre"}]}` |
| `GET` | `/salud` | — | `200` `{"status":"ok","servicio":"encuesta-productos-api","version":"1.0.0"}` |

Errores (todos con la misma forma): `{"error": str, "status": int}` — `422` validación,
`404` ruta inexistente, `500` error interno (sin filtrar detalle interno).

---

## 4. Flujos de datos

### 4.1 Flujo principal (el que exige el PDF: formulario → API → almacenamiento → respuesta)

```text
Navegador (S3 + CloudFront)
   │  1) GET /index.html, /css/styles.css, /js/app.js        [CloudFront → S3, OAC]
   │  2) POST /votos  {producto, puntaje, comentario}          [HTTPS a API Gateway]
   ▼
API Gateway (academia-olimpo-http-api)
   │  3) invoca la Lambda con el evento HTTP
   ▼
Lambda academia-olimpo-api
   │  4) valida (validacion.py) → 5) PutItem en DynamoDB
   ▼
DynamoDB academia-olimpo-votos
   │  6) devuelve el item
   ▼
Lambda → API Gateway → Navegador
   │  7) 201 {"votoId", ..., "mensaje"} → la UI muestra la confirmación
   └── 8) GET /resultados → aggregation → ranking en pantalla
```

### 4.2 Flujo de almacenamiento (Lambda disparada por S3)

```text
Administrador sube  s3://academia-olimpo-frontend/subidas/productos.csv
   ▼  evento ObjectCreated
Lambda academia-olimpo-catalogo
   ▼  GetObject → parsea CSV → PutItem por producto
DynamoDB academia-olimpo-catalogo
   ▼
GET /catalogo → el frontend arma el selector de productos
```

---

## 5. Estructura del repositorio

```text
encuesta-productos/
├── README.md
├── pyproject.toml              # pytest + ruff
├── requirements-dev.txt
├── .gitignore
├── frontend/                   # HTML + CSS + JS puro, sin framework, sin CDN
│   ├── index.html
│   ├── css/styles.css
│   └── js/{config.js,api.js,app.js}
├── backend/
│   ├── lambda_api/
│   │   ├── handler.py
│   │   └── lib/{validacion.py,dynamo.py,respuestas.py}
│   ├── lambda_catalogo/handler.py
│   └── tests/                  # pytest, con boto3 simulado (sin red)
├── infra/
│   ├── template.yaml           # AWS SAM (IaC equivalente a lo que se despliega por CLI)
│   └── scripts/deploy/*.sh     # los mismos recursos, creados con AWS CLI
├── scripts/costos/estimar-costos.py
└── docs/
    ├── docs/02-arquitectura/diagrama-arquitectura.drawio (+ .png/.svg)
    ├── docs/12-documento-tecnico/documento-tecnico.md
    ├── docs/04-implementacion/endpoints.md · docs/04-implementacion/variables-entorno.md · docs/07-aws/instalacion.md · docs/07-aws/despliegue.md
    ├── docs/04-implementacion/pruebas.md · docs/09-seguridad/seguridad.md · docs/07-aws/monitoreo.md
    ├── 10-costos/estimacion-costos.md
    └── docs/11-academico/guion-video.md
```

---

## 6. Requisitos del PDF → dónde se cumple

| Requisito (PROYECTO 2.pdf) | Dónde se cumple |
|---|---|
| Front-end estático en almacenamiento (S3) | `frontend/` subido a `academia-olimpo-frontend`, servido por CloudFront |
| Back-end serverless | Lambda `academia-olimpo-api` tras API Gateway HTTP API |
| Base de datos / almacenamiento para persistir | DynamoDB (`academia-olimpo-votos`, `academia-olimpo-catalogo`) |
| Componente de red y seguridad, con dominio y políticas de acceso | VPC + subredes + SG, Route 53 + ACM + CloudFront, IAM por rol |
| Crear instancia EC2 o VM | `academia-olimpo-pruebas` (t3.micro, apagada) |
| VPC con al menos una subred pública | `academia-olimpo-vpc` + `academia-olimpo-public-a` |
| Bucket S3 para el frontend | `academia-olimpo-frontend` |
| Roles IAM y mínimo privilegio | 4 roles con permisos acotados por ARN |
| Al menos una Lambda conectada a evento HTTP **o** de almacenamiento | **Las dos**: API (HTTP) y catálogo (S3) |
| Flujo formulario → API → almacenamiento → respuesta | §4.1 |
| Métricas básicas en CloudWatch | 2 métricas propias + nativas de Lambda + dashboard |
| Screenshot de la calculadora de costos | `docs/10-costos/estimacion-costos.md` + `scripts/costos/estimar-costos.py` (AWS Price List API) + guía del screenshot |
| Documento técnico | `docs/12-documento-tecnico/documento-tecnico.md` |
| Diagrama de arquitectura (Draw.io) | `docs/02-arquitectura/diagrama-arquitectura.drawio` (+ PNG) |
| Repositorio con código de frontend, backend e IaC | este repo + `infra/template.yaml` + `infra/scripts/deploy/*.sh` |
| Video demostrativo 1–3 min | `docs/11-academico/guion-video.md` (guion para dos personas) |
