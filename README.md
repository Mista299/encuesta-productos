# Encuesta de Productos (EncuestaCloud)

Aplicación web serverless de votación por producto: el visitante puntúa un
producto del catálogo (1 a 5) y puede dejar un comentario; el backend valida el
voto, lo guarda en DynamoDB y devuelve la confirmación, mientras el ranking por
producto se recalcula en vivo. El frontend es HTML/CSS/JavaScript puro servido
desde un bucket S3 **privado** por CloudFront con Origin Access Control; el
backend es una Lambda de Python 3.12 detrás de un API Gateway HTTP API; la
persistencia son dos tablas DynamoDB en modo on-demand; y todo está orquestado
con AWS CLI desde scripts idempotentes, con IAM de mínimo privilegio, métricas
propias en CloudWatch y un tablero de observabilidad.

| | |
|---|---|
| Región | `us-east-1` |
| Cuenta AWS | `914800441079` |
| Consola | https://us-east-1.console.aws.amazon.com |
| API | `https://xhkf9qyfo7.execute-api.us-east-1.amazonaws.com` |
| Frontend publicado | `https://dhceilu1rskq3.cloudfront.net/index.html` |
| Dominio propio | `app.academia-olimpo.app` (pendiente de delegar el dominio, ver `docs/07-aws/despliegue.md` §8)
| Sitio web | <https://dhceilu1rskq3.cloudfront.net> |
| API | <https://xhkf9qyfo7.execute-api.us-east-1.amazonaws.com> |
| Repositorio | <https://github.com/Mista299/encuesta-productos> |
| Documento de diseño | [`ARQUITECTURA.md`](ARQUITECTURA.md) |

---

## 1. Flujo principal

```mermaid
flowchart LR
    U[Navegador<br/>formulario] -->|GET /index.html| CF[CloudFront<br/>academia-olimpo]
    CF -->|OAC, HTTPS| S3[(S3 privado<br/>academia-olimpo-frontend)]
    U -->|POST /votos {producto, puntaje, comentario}| AGW[API Gateway<br/>academia-olimpo-http-api]
    AGW -->|AWS_PROXY v2.0| LAM[Lambda academia-olimpo-api<br/>validacion.py]
    LAM -->|PutItem| DDB[(DynamoDB<br/>academia-olimpo-votos)]
    DDB -->|item| LAM
    LAM -->|201 {votoId, producto, puntaje, mensaje}| AGW
    AGW -->|respuesta JSON| U
    U -->|GET /resultados| AGW
    AGW --> LAM
    LAM -->|Scan + agregacion por producto| DDB
    LAM -->|200 {resultados}| AGW
    AGW -->|ranking| U
    ADM[Administrador] -->|s3 cp productos.csv subidas/| S3
    S3 -->|ObjectCreated| LAMC[Lambda academia-olimpo-catalogo]
    LAMC -->|PutItem por producto| DDBC[(DynamoDB<br/>academia-olimpo-catalogo)]
    LAM -->|métricas y logs| CW[CloudWatch<br/>EncuestaCloud]
```

Detalle de los flujos en `ARQUITECTURA.md` §4 y en
`docs/02-arquitectura/diagrama-flujo-datos.drawio`.

---

## 2. Requisitos del PDF y estado de cumplimiento

Enunciado: `PROYECTO 2.pdf` (secciones "3 Requerimientos mínimos" y
"4 Entregables"). El seguimiento detallado, con los comandos de verificación, está
en [`docs/11-academico/matriz-cumplimiento.md`](docs/11-academico/matriz-cumplimiento.md).

### Requerimientos mínimos

| # | Requisito del PDF | Estado | Evidencia |
|---|---|---|---|
| INFRA-1 | Crear una instancia EC2 o VM (puede estar apagada si solo se usa para pruebas) | **Cumplido** | `academia-olimpo-pruebas` (`i-0e7aaac6695fb936f`), `t3.micro`, Ubuntu 24.04, subred `subnet-02384771791ebf434`, EIP `18.206.138.221`, rol `academia-olimpo-ec2-role`, estado `stopped`. Creada por `infra/scripts/deploy/08-ec2.sh` |
| INFRA-2 | Crear y configurar una VPC con al menos una subred pública | **Cumplido** | VPC `academia-olimpo-vpc` (`vpc-05808cd9f41b11680`, `10.20.0.0/16`), subred pública `academia-olimpo-public-a` (`subnet-02384771791ebf434`), 2 subredes privadas, IGW `igw-0d9802442292e6fd2`, 2 tablas de ruteo. Sin NAT Gateway |
| INFRA-3 | Configurar un bucket S3 o Blob Storage para hospedar el frontend | **Cumplido** | `academia-olimpo-frontend`: `BlockPublicAccess` total (4 banderas), versionado `Enabled`, cifrado `AES256`, frontend subido (`index.html`, `css/styles.css`, `js/*.js`), servido por CloudFront con OAC `E3T8HDFGD4OJ3W` |
| INFRA-4 | Implementar roles IAM y seguridad básica (principio de menor privilegio) | **Cumplido** | 4 roles con permisos acotados por ARN (`academia-olimpo-lambda-role`, `-catalogo-role`, `-ec2-role`, `-oac-role`) + instance profile. Script `02-iam.sh` |
| SRV-1 | Desarrollar al menos una Lambda conectada a un evento HTTP **o** de almacenamiento | **Cumplido (las dos)** | HTTP: `academia-olimpo-api` tras `academia-olimpo-http-api` (`xhkf9qyfo7`), 5 rutas verificadas con `curl`. Almacenamiento: `academia-olimpo-catalogo` con notificación `s3:ObjectCreated:*` (prefijo `subidas/`), disparada y verificada con una subida real de CSV. Scripts `04-lambda.sh` y `05-api-gateway.sh` |
| SRV-2 | Implementar un flujo de datos: formulario → API → almacenamiento → respuesta | **Cumplido** | `POST /votos` → `lib/validacion.py` → `lib/dynamo.py:put_item` → `201` con `votoId`; item verificado en DynamoDB; ranking servido por `GET /resultados`. Frontend publicado en CloudFront con el formulario conectado al catálogo |
| MON-1 | Configurar métricas básicas en CloudWatch o herramienta equivalente | **Cumplido** | 3 métricas propias en el namespace `EncuestaCloud` (`VotosRegistrados`, `PuntajeAcumulado`, `VotosFallidos`), 5 alarmas, topic SNS, dashboard `academia-olimpo-dashboard`, 3 log groups con retención de 14 días. Script `07-monitoreo.sh` |
| MON-2 | Capturar un screenshot de la calculadora de costos mostrando el presupuesto mensual estimado | **Parcial** | La cifra está reproducida de forma auditable con la AWS Price List API: `scripts/costos/estimar-costos.py` → `docs/10-costos/estimacion-costos.md` (49,81 USD/mes con la EC2 encendida; 42,22 USD/mes apagada). **Falta el screenshot literal** de la calculadora de AWS: es una acción manual en el navegador |

### Entregables

| # | Entregable del PDF | Estado | Evidencia |
|---|---|---|---|
| ENT-1 | Documento técnico (descripción, arquitectura y diagrama, servicios y justificación, buenas prácticas, conclusiones) | **Cumplido** | `docs/12-documento-tecnico/documento-tecnico.md` (8 secciones) cubre las cinco subpartes del enunciado, con los dos diagramas de referencia. La IaC es `infra/template.yaml` (AWS SAM, 44 recursos), validada con `infra/validar-plantilla.py`. El contenido de arquitectura, servicios y flujos ya está resuelto en `ARQUITECTURA.md` |
| ENT-2 | Diagrama de arquitectura en Draw.io (usuarios, red, funciones, almacenamiento y flujos) | **Cumplido** | `docs/02-arquitectura/diagrama-arquitectura.drawio` (+ `docs/02-arquitectura/diagrama-flujo-datos.drawio`) |
| ENT-3 | Repositorio con código de frontend y backend y archivos de IaC | **Parcial** | Frontend, backend, tests e IaC (`infra/template.yaml` + los 10 scripts de `infra/scripts/deploy/`) están en el disco, y el repositorio git está inicializado con un commit y su `.gitignore`. **Falta** el remoto y el `push` a GitHub/GitLab (acción manual del usuario) |
| ENT-4 | Video demostrativo de 1 a 3 min | **Parcial** | Guion completo de producción en `docs/11-academico/guion-video.md` (2:30 objetivo, reparto de roles, guion segundo a segundo, plan B). **Falta la grabación**: la hacen dos personas contra el proyecto desplegado |

---

## 3. Estructura del repositorio

```text
encuesta-productos/
├── README.md                     # este documento
├── ARQUITECTURA.md               # fuente de verdad del diseño
├── pyproject.toml                # configuración de pytest y ruff
├── requirements-dev.txt          # tooling de desarrollo
├── backend/                      # Lambdas (Python 3.12, sin dependencias de runtime)
│   ├── lambda_api/
│   │   ├── handler.py            # enrutado, códigos de estado, errores
│   │   └── lib/
│   │       ├── validacion.py     # reglas del payload de voto
│   │       ├── dynamo.py         # lectura/escritura y agregación
│   │       ├── metricas.py       # métricas propias en CloudWatch
│   │       └── respuestas.py     # envoltorios JSON de la respuesta
│   ├── lambda_catalogo/
│   │   └── handler.py            # disparador de S3, parseo del CSV
│   └── tests/                    # pytest con dobles de AWS en memoria
│       ├── conftest.py
│       ├── test_handler_api.py
│       ├── test_validacion.py
│       └── test_lambda_catalogo.py
├── frontend/                     # HTML + CSS + JS puro, sin framework ni CDN
│   ├── index.html
│   ├── css/styles.css
│   └── js/
│       ├── config.js             # única ubicación de la URL de la API
│       ├── api.js                # cliente HTTP y manejo de sesión
│       └── app.js                # interfaz
├── infra/
│   └── scripts/deploy/           # despliegue real con AWS CLI (idempotente)
│       ├── common.sh             # variables compartidas y utilidades
│       ├── 02-iam.sh
│       ├── 03-almacenamiento.sh
│       ├── 04-lambda.sh
│       ├── 05-api-gateway.sh
│       ├── 06-edge.sh
│       ├── 07-monitoreo.sh
│       ├── 08-ec2.sh
│       └── 09-frontend.sh
├── scripts/
│   └── costos/estimar-costos.py  # estimación con la AWS Price List API
└── docs/
    ├── README.md                        # índice de toda la documentación
    ├── 02-arquitectura/                 # los diagramas
    │   ├── diagrama-arquitectura.drawio  #   editable en Draw.io
    │   ├── diagrama-arquitectura.png
    │   ├── diagrama-arquitectura.svg
    │   ├── diagrama-flujo-datos.drawio
    │   ├── diagrama-flujo-datos.png
    │   └── captura-panel.png
    ├── 04-implementacion/              # cómo funciona el código
    │   ├── endpoints.md
    │   ├── variables-entorno.md
    │   └── pruebas.md
    ├── 07-aws/                         # todo lo de AWS
    │   ├── instalacion.md
    │   ├── despliegue.md
    │   ├── configuracion.md
    │   └── monitoreo.md
    ├── 09-seguridad/
    │   └── seguridad.md
    ├── 10-costos/
    │   ├── estimacion-costos.md         # el presupuesto mensual
    │   └── estimacion-costos.json
    ├── 11-academico/                   # lo que pide el enunciado
    │   ├── matriz-cumplimiento.md
    │   └── guion-video.md
    └── 12-documento-tecnico/
        └── documento-tecnico.md         # el entregable 1 del PDF
```

---

## 4. Requisitos previos

| Requisito | Versión | Para qué |
|---|---|---|
| Python | 3.11 o superior (3.12 es el runtime de las Lambdas) | Backend y suite de pruebas |
| AWS CLI | v2 | Despliegue, verificación y consultas |
| Credenciales AWS | Usuario con `AdministratorAccess` en la cuenta `914800441079` | Crear y consultar los recursos |
| Bash | Cualquier versión reciente | Los scripts de despliegue |
| Navegador moderno | — | El frontend (usa módulos ES) |

```bash
aws --version
aws sts get-caller-identity
```

```json
{
    "UserId": "AIDA5J7S2633RDFGX3ZQW",
    "Account": "914800441079",
    "Arn": "arn:aws:iam::914800441079:user/aws-lambda"
}
```

El usuario de AWS **no** se guarda en el repositorio: se configura en
`~/.aws/credentials` o con variables de entorno.

---

## 5. Arranque rápido local

### 5.1 Entorno virtual y pruebas

```bash
cd encuesta-productos

python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt

python -m pytest -q
```

```text
........................................................................ [ 82%]
...............                                                          [100%]
87 passed in 0.10s
```

Cobertura y linter:

```bash
python -m pytest --cov=backend --cov-report=term-missing -q   # 97 % del código
python -m ruff check .
```

### 5.2 Frontend contra la API simulada (sin AWS)

El siguiente servidor sirve el frontend **y** simula la API en memoria (las 5
rutas del contrato, con validación y agregación). Además reescribe
`frontend/js/config.js` para que apunte a sí mismo, así que no hay que tocar
nada a mano:

```bash
cat > /tmp/mock_api.py <<'PY'
import json
import re
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

FRONTEND = Path("frontend").resolve()
PORT = 8099
CATALOGO = [
    {"productoId": "P-001", "nombre": "Teclado mecanico"},
    {"productoId": "P-002", "nombre": "Monitor de 27 pulgadas"},
    {"productoId": "P-003", "nombre": "Silla de oficina"},
]
VOTOS = []


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(FRONTEND), **kw)

    def _json(self, code, data):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.end_headers()

    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/salud":
            return self._json(200, {"status": "ok", "servicio": "encuesta-productos-api",
                                    "version": "1.0.0-local"})
        if url.path == "/catalogo":
            return self._json(200, {"catalogo": CATALOGO})
        if url.path == "/votos":
            limite = int(parse_qs(url.query).get("limite", ["50"])[0])
            return self._json(200, {"votos": VOTOS[:limite]})
        if url.path == "/resultados":
            agg = {}
            for v in VOTOS:
                a = agg.setdefault(v["producto"], {"producto": v["producto"], "totalVotos": 0,
                                                    "suma": 0,
                                                    "dist": {str(n): 0 for n in range(1, 6)}})
                a["totalVotos"] += 1
                a["suma"] += v["puntaje"]
                a["dist"][str(v["puntaje"])] += 1
            res = [{"producto": a["producto"], "totalVotos": a["totalVotos"],
                    "promedio": round(a["suma"] / a["totalVotos"], 2),
                    "distribucion": a["dist"]} for a in agg.values()]
            res.sort(key=lambda r: (-r["promedio"], -r["totalVotos"]))
            return self._json(200, {"resultados": res})
        if url.path == "/js/config.js":
            texto = (FRONTEND / "js" / "config.js").read_text(encoding="utf-8")
            texto = re.sub(r'(?m)^export const API_BASE = "[^"]*";',
                           f'export const API_BASE = "http://localhost:{PORT}";', texto)
            body = texto.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/javascript; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            return self.wfile.write(body)
        return super().do_GET()

    def do_POST(self):
        url = urlparse(self.path)
        if url.path != "/votos":
            return self._json(404, {"error": "Ruta no encontrada", "status": 404})
        largo = int(self.headers.get("Content-Length", 0))
        crudo = self.rfile.read(largo).decode("utf-8") if largo else "{}"
        try:
            datos = json.loads(crudo)
        except json.JSONDecodeError:
            return self._json(422, {"error": "El cuerpo de la peticion no es JSON valido.",
                                    "status": 422})
        producto = str(datos.get("producto", "") or "").strip()
        if not producto or len(producto) < 2 or len(producto) > 80:
            return self._json(422, {"error": "El campo 'producto' debe tener entre 2 y 80 caracteres.",
                                    "status": 422})
        try:
            puntaje = int(datos.get("puntaje"))
        except (TypeError, ValueError):
            return self._json(422, {"error": "El campo 'puntaje' debe ser un numero entero entre 1 y 5.",
                                    "status": 422})
        if puntaje < 1 or puntaje > 5:
            return self._json(422, {"error": "El campo 'puntaje' debe estar entre 1 y 5.",
                                    "status": 422})
        voto = {"votoId": f"local{int(datetime.now(timezone.utc).timestamp() * 1000):x}",
                "producto": producto, "puntaje": puntaje,
                "comentario": str(datos.get("comentario", "") or "")[:300],
                "fecha": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        VOTOS.append(voto)
        return self._json(201, {"votoId": voto["votoId"], "producto": producto,
                                "puntaje": puntaje,
                                "mensaje": "Voto registrado correctamente."})

    def log_message(self, fmt, *args):
        print("[mock-api] " + fmt % args)


if __name__ == "__main__":
    print(f"[mock-api] Frontend y API simulada en http://localhost:{PORT}")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
PY

python3 /tmp/mock_api.py
```

Y en otra terminal:

```bash
curl -s http://localhost:8099/salud
curl -s -X POST http://localhost:8099/votos \
  -H 'Content-Type: application/json' \
  -d '{"producto": "Laptop Pro", "puntaje": 5, "comentario": "Excelente"}'
curl -s http://localhost:8099/resultados
```

Abrir en el navegador: <http://localhost:8099>

### 5.3 Frontend contra la API real

Si solo se quiere ver el frontend contra la API ya desplegada, se sirve la
carpeta con el servidor de la biblioteca estándar (los módulos ES no funcionan
con `file://`):

```bash
python3 -m http.server 8000 --directory frontend
```

Y se abre <http://localhost:8000>. La CSP y el CORS permiten ese origen
(`http://localhost:8000` está en `AllowOrigins`).

### 5.4 Probar la Lambda sin AWS

Ver `docs/07-aws/instalacion.md` §5: los dobles de prueba del repositorio permiten
invocar `lambda_handler` con un evento de API Gateway simulado, sin red y sin
credenciales.

---

## 6. Arranque rápido en AWS

Los 10 scripts de `infra/scripts/deploy/` son idempotentes (se pueden
reejecutar) y comparten todas las variables en `common.sh`.

```bash
cd /home/mista/Escritorio/udea/2026-II/cloud-computing/proyecto-final/encuesta-productos
export AWS_REGION=us-east-1

bash infra/scripts/deploy/01-vpc.sh            # VPC, subredes, IGW, rutas y SGs
bash infra/scripts/deploy/02-iam.sh            # 4 roles de mínimo privilegio
bash infra/scripts/deploy/03-almacenamiento.sh # bucket S3 privado + 2 tablas DynamoDB
bash infra/scripts/deploy/04-lambda.sh         # log groups, ZIPs, 2 Lambdas, disparador S3
bash infra/scripts/deploy/05-api-gateway.sh    # HTTP API con las 5 rutas y su CORS
bash infra/scripts/deploy/06-edge.sh           # OAC, Route 53, ACM y CloudFront
bash infra/scripts/deploy/07-monitoreo.sh      # alarmas, SNS y dashboard
bash infra/scripts/deploy/08-ec2.sh            # VM de pruebas t3.micro (queda apagada)
bash infra/scripts/deploy/09-frontend.sh       # publica el frontend e invalida la caché
bash infra/scripts/deploy/10-verificacion.sh   # comprobación final
```

| # | Script | Qué hace |
|---|---|---|
| 01 | `01-vpc.sh` | Red: VPC, IGW, 1 subred pública + 2 privadas, 2 tablas de ruteo, 3 security groups. Ya escrito y ejecutado: encuentra lo que existe y solo crea lo que falta |
| 02 | `02-iam.sh` | 4 roles IAM con permisos acotados por ARN + instance profile |
| 03 | `03-almacenamiento.sh` | Bucket privado (block public access, versionado, SSE-S3, CORS) y 2 tablas en `PAY_PER_REQUEST` |
| 04 | `04-lambda.sh` | Log groups con retención de 14 días, empaquetado ZIP, 2 Lambdas con sus variables de entorno y la notificación `s3:ObjectCreated` de `subidas/` |
| 05 | `05-api-gateway.sh` | HTTP API + CORS, stage `$default` con auto-deploy, integración `AWS_PROXY` (payload 2.0) y las 5 rutas |
| 06 | `06-edge.sh` | OAC, política del bucket, zona de Route 53, certificado ACM con validación DNS, distribución de CloudFront y alias propio |
| 07 | `07-monitoreo.sh` | Topic SNS, 5 alarmas de CloudWatch, dashboard de 4 widgets y primera datapoint de las métricas propias |
| 08 | `08-ec2.sh` | AMI de Ubuntu 24.04 por SSM, par de claves, User Data con prueba de humo, instancia `t3.micro` con EIP y apagado final |
| 09 | `09-frontend.sh` | Sustituye `REEMPLAZAR` por la URL real de la API en `frontend/js/config.js`, sube el sitio a S3 e invalida la caché |
| 10 | `10-verificacion.sh` | Comprobación final: 30 puntos que revisan la red, el almacenamiento, las dos Lambdas, el disparador de S3, las 5 rutas de la API, el CORS, el frontend en CloudFront, los logs, las alarmas, el tablero y la máquina virtual |

> **Nota:** los diez scripts están escritos, son idempotentes y se han ejecutado
> todos. La red se recreó con `01-vpc.sh` (que encuentra lo que ya existe y solo
> crea lo que falta) y la verificación final la hace `10-verificacion.sh`, que
>actualmente da 0 fallos.

Comprobación rápida tras el despliegue:

```bash
API_URL=$(aws apigatewayv2 get-apis --region us-east-1 \
  --query "Items[?Name=='academia-olimpo-http-api'].ApiEndpoint" --output text)
curl -s "$API_URL/salud"
```

```json
{"status":"ok","servicio":"encuesta-productos-api","version":"1.0.0"}
```

Guía completa, con verificación paso a paso, **deshacer el despliegue** y las
decisiones de costo: [`docs/07-aws/despliegue.md`](docs/07-aws/despliegue.md).

---

## 7. Documentación

| Documento | Contenido |
|---|---|
| [`ARQUITECTURA.md`](ARQUITECTURA.md) | Fuente de verdad: topología de red, servicios, contrato de la API, flujos de datos y mapa de requisitos |
| [**PDF de los diagramas**](docs/02-arquitectura/diagramas.pdf) | El entregable 2 del PDF: los dos diagramas en vector (texto seleccionable), una página por diagrama, en horizontal |
| [**PDF del documento técnico**](docs/12-documento-tecnico/documento-tecnico.pdf) | **El entregable 1 del PDF, listo para entregar:** 26 páginas con portada institucional UdeA, índice, los 2 diagramas de arquitectura, 11 recreaciones de la consola de AWS con datos reales y el apéndice con todos los comandos de la AWS CLI |
| [`docs/12-documento-tecnico/documento-tecnico.md`](docs/12-documento-tecnico/documento-tecnico.md) | El mismo documento en Markdown (fuente del PDF): qué hace la app, cómo está montada, qué servicios se elegieron y por qué, buenas prácticas, limitaciones y conclusiones |
| [`docs/11-academico/matriz-cumplimiento.md`](docs/11-academico/matriz-cumplimiento.md) | Matriz de cumplimiento: cada requisito del PDF con su estado, la evidencia y lo que falta |
| [**Libreto del video (PDF)**](docs/11-academico/guion-video.pdf) | Solo lo que se dice, en orden: primero todo Persona A y después todo Persona B. 2 páginas para leer en voz alta mientras graban |
| [`docs/11-academico/guion-video.md`](docs/11-academico/guion-video.md) | El mismo guion en Markdown (editable) |
| [`docs/02-arquitectura/diagrama-arquitectura.drawio`](docs/02-arquitectura/diagrama-arquitectura.drawio) | Diagrama de arquitectura editable (+ PNG y SVG), con la explicación de cada paso |
| [`docs/README.md`](docs/README.md) | Índice de toda la documentación |
| [`docs/04-implementacion/endpoints.md`](docs/04-implementacion/endpoints.md) | Referencia completa de la API: método, ruta, parámetros, cuerpos, ejemplos de petición y respuesta, códigos de estado, CORS y permisos |
| [`docs/04-implementacion/variables-entorno.md`](docs/04-implementacion/variables-entorno.md) | Todas las variables de entorno de las dos Lambdas y las constantes del frontend, con valor por defecto, obligatoriedad, efecto y cómo fijarlas en el despliegue |
| [`docs/07-aws/instalacion.md`](docs/07-aws/instalacion.md) | Guía local: venv, dependencias, tests, cobertura, servidor del frontend y cómo invocar la Lambda en local sin AWS |
| [`docs/07-aws/configuracion.md`](docs/07-aws/configuracion.md) | Qué se puede cambiar del proyecto y cómo: la URL de la API, los catálogos, los límites de validación, el dominio propio, los logs y las alarmas |
| [`docs/07-aws/despliegue.md`](docs/07-aws/despliegue.md) | Despliegue paso a paso en AWS con los 10 scripts, verificación, **rollback** y decisiones de costo |
| [`docs/04-implementacion/pruebas.md`](docs/04-implementacion/pruebas.md) | Cómo ejecutar pytest y la cobertura, qué cubre cada archivo de test y checklist manual end-to-end con los `curl` exactos |
| [`docs/09-seguridad/seguridad.md`](docs/09-seguridad/seguridad.md) | Modelo de amenazas, controles implementados, limitaciones conocidas y cumplimiento de la Ley 1581 de 2012 |
| [`docs/07-aws/monitoreo.md`](docs/07-aws/monitoreo.md) | Log groups, métricas propias y nativas, las 5 alarmas con su umbral y qué hacer ante cada una, dashboard y cómo verlos |
| [`docs/11-academico/matriz-cumplimiento.md`](docs/11-academico/matriz-cumplimiento.md) | Seguimiento requisito por requisito del PDF con la evidencia verificada y las discrepancias detectadas |
| [`docs/10-costos/estimacion-costos.md`](docs/10-costos/estimacion-costos.md) | Estimación de costo mensual generada con la AWS Price List API |
| `docs/02-arquitectura/diagrama-arquitectura.drawio` | Diagrama de arquitectura en Draw.io (usuarios, red, funciones, almacenamiento y flujos) |
| `docs/02-arquitectura/diagrama-flujo-datos.drawio` | Detalle de los flujos de datos |

### Video demostrativo

El video de 1 a 3 minutos que pide el enunciado **se graba siguiendo
[`docs/11-academico/guion-video.md`](docs/11-academico/guion-video.md)**: es el guion técnico de
producción (ficha técnica, reparto de roles de las dos personas que graban,
desglose segundo a segundo con el texto exacto a decir y la acción exacta en
pantalla, ajustes de tiempo y plan B). El guion exige grabar contra el
proyecto **realmente desplegado**: si algún recurso no existe todavía en AWS,
el guion no se graba hasta que exista.

---

## 8. Estado verificado y pendientes

Verificado con AWS CLI el **28/11/2026 23:45 UTC** sobre la cuenta
`914800441079`:

| Componente | Estado |
|---|---|
| Red (VPC, subredes, IGW, rutas, SGs) | Desplegada |
| IAM (4 roles + instance profile) | Desplegado |
| S3, DynamoDB (2 tablas), Lambdas (2), API Gateway (5 rutas) | Desplegados y verificados con peticiones reales |
| CloudFront + OAC + frontend publicado | Desplegado (`https://dhceilu1rskq3.cloudfront.net/index.html` responde `200`) |
| Observabilidad (3 log groups, 5 alarmas, dashboard) | Desplegado |
| EC2 `t3.micro` | Creada y **apagada** (el PDF lo permite) |
| Route 53 + ACM | Zona creada; el certificado sigue `PENDING_VALIDATION` porque el dominio `academia-olimpo.app` **no está registrado** en un registrador |

Pendientes (detalle en `docs/07-aws/despliegue.md` §8 y `docs/11-academico/matriz-cumplimiento.md`):

1. Delegar `academia-olimpo.app` en un registrador para que ACM emita el
   certificado y se active el alias propio.
2. Crear el repositorio en GitHub o GitLab y hacer el `push` (el repositorio
   local ya está inicializado y con un commit).
3. Grabar el video con el guion de `docs/11-academico/guion-video.md`.
4. Tomar el pantallazo de la calculadora de costos (los pasos y los valores
   están en `docs/10-costos/estimacion-costos.md`).

Resueltos desde la última revisión:

- `01-vpc.sh` y `10-verificacion.sh` ya están escritos; este último da 0 fallos.
- La distribución de CloudFront ya tiene `DefaultRootObject: "index.html"` y una
  CloudFront Function que sirve `index.html` en la raíz: `GET /` devuelve `200`.
- `docs/12-documento-tecnico/documento-tecnico.md` y `infra/template.yaml` ya están escritos.
- El repositorio git está inicializado, con su `.gitignore` y su commit.
