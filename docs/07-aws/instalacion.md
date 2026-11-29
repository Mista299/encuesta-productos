# Instalación y ejecución local — Encuesta de Productos (EncuestaCloud)

Guía para trabajar en el repositorio sin depender de AWS: crear el entorno
virtual, instalar el *tooling*, correr las pruebas, servir el frontend y
probar la Lambda en local.

---

## 1. Requisitos previos

| Requisito | Versión mínima | Para qué |
|---|---|---|
| Python | 3.11 (probado con 3.12, el mismo runtime que usa Lambda) | Backend y suite de pruebas |
| AWS CLI | v2 (`aws --version` → `aws-cli/2.x`) | Solo para el despliegue y las consultas a AWS |
| `pip` / `venv` | el que venga con Python | Entorno virtual |
| Navegador con módulos ES | cualquiera actual | El frontend usa `<script type="module">` |

El backend **no necesita `pip install` en AWS**: el runtime de Lambda ya trae
`boto3`. En local sí hace falta, y la suite de pruebas resuelve esa
dependencia con dobles de prueba en memoria (ver §3).

---

## 2. Crear el entorno virtual e instalar dependencias

Desde la raíz del repositorio:

```bash
cd encuesta-productos

python3 -m venv .venv
source .venv/bin/activate

python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
```

`requirements-dev.txt` instala:

| Paquete | Uso |
|---|---|
| `pytest>=8.0` | Ejecución de la suite |
| `pytest-cov>=5.0` | Cobertura |
| `pytest-mock>=3.14` | Utilidades de *mocking* |
| `ruff>=0.6` | Linter y formateador |
| `coverage>=7.5` | Motor de cobertura |

Comprobar que todo quedó instalado:

```bash
python -m pytest --version
python -m ruff --version
```

Para salir del entorno virtual:

```bash
deactivate
```

---

## 3. Ejecutar las pruebas

La suite vive en `backend/tests/` y está configurada en `pyproject.toml`
(`testpaths = ["backend/tests"]`, `pythonpath = ["."]`). No usa red, ni AWS, ni
credenciales: `backend/tests/conftest.py` sustituye todos los clientes de AWS
por dobles en memoria y, si `boto3` no está instalado, registra un módulo
`boto3` falso en `sys.modules`.

```bash
source .venv/bin/activate

# Suite completa
python -m pytest -q

# Con el nombre de cada prueba
python -m pytest -v

# Un solo archivo
python -m pytest backend/tests/test_validacion.py -v

# Una sola prueba
python -m pytest backend/tests/test_handler_api.py::test_post_votos_responde_201_con_el_cuerpo_del_contrato -v

# Solo las pruebas que fallan (útil para depurar)
python -m pytest -x -q
```

Resultado actual (28/11/2026):

```text
........................................................................ [ 82%]
...............                                                          [100%]
87 passed in 0.10s
```

### Cobertura

```bash
python -m pytest --cov=backend --cov-report=term-missing -q
```

Salida actual:

```text
Name                                    Stmts   Miss  Cover   Missing
---------------------------------------------------------------------
backend/lambda_api/handler.py              55      0   100%
backend/lambda_api/lib/dynamo.py           56      2    96%   69-70
backend/lambda_api/lib/metricas.py         13      0   100%
backend/lambda_api/lib/respuestas.py       10      0   100%
backend/lambda_api/lib/validacion.py       40      1    98%   58
backend/lambda_catalogo/handler.py         44      0   100%
---------------------------------------------------------------------
TOTAL                                     741     23    97%
87 passed in 0.26s
```

Guardar el informe en HTML (artefacto para el documento técnico):

```bash
python -m pytest --cov=backend --cov-report=html -q
# el informe queda en htmlcov/index.html
```

### Linter

```bash
python -m ruff check .
python -m ruff format --check .
```

Configuración en `pyproject.toml`: `line-length = 100`, `target-version = "py312"`,
reglas `E`, `F`, `I`, `UP`, `B`, `SIM`.

---

## 4. Ejecutar el frontend en local

El frontend es estático (HTML + CSS + JS puro, sin framework y sin CDN). Como
usa módulos ES, **no** se puede abrir con `file://`: hay que servirlo por HTTP.

```bash
cd encuesta-productos
python3 -m http.server 8000 --directory frontend
```

Y se abre en el navegador:

```text
http://localhost:8000
```

El puerto 8000 está en la lista de orígenes permitidos por el CORS de API
Gateway (`http://localhost:8000` y `http://localhost:8099`).

### Qué se ve si la API no está configurada

En el repositorio, `frontend/js/config.js` tiene ya la URL definitiva
(`https://xhkf9qyfo7.execute-api.us-east-1.amazonaws.com`) porque el despliegue
la sustituyó. El valor original del repositorio era el marcador
`https://REEMPLAZAR.execute-api.us-east-1.amazonaws.com`, y con ese marcador:

- `apiConfigurada()` devuelve `false`;
- el frontend avisa en pantalla que la API no está configurada y **no** intenta
  llamar a `https://REEMPLAZAR.execute-api.us-east-1.amazonaws.com`;
- el selector de productos usa el catálogo de respaldo `PRODUCTOS_EJEMPLO`.

Para probar contra la API real sin desplegar el frontend, la constante se deja
como está (ya apunta a la API publicada):

```js
export const API_BASE = "https://xhkf9qyfo7.execute-api.us-east-1.amazonaws.com";
```

y se recarga la página (el navegador no cachea los módulos si se sirve con
`python3 -m http.server`, que no manda `Cache-Control` de larga duración).

Para trabajar contra una API **simulada en local** hay dos opciones:

1. Servir el frontend con el servidor que además reescribe `config.js`
   (el mock de la §5.5 del `README.md`): es lo más simple.
2. Editar la constante a mano:

```js
export const API_BASE = "http://localhost:8099";
```

> Si después de editar el archivo se ejecuta `09-frontend.sh`, el script **no**
> vuelve a sustituir nada (solo actúa si encuentra la cadena `REEMPLAZAR`), así
> que hay que acordarse de restaurar la URL real antes de publicar:
> `git checkout -- frontend/js/config.js`.

---

## 5. Probar la Lambda en local sin AWS

Hay tres formas, de menos a más realista.

### 5.1 Con los dobles de prueba del repositorio (recomendado)

Los dobles de `backend/tests/conftest.py` se pueden reutilizar fuera de pytest.
Este snippet no hace ninguna llamada de red:

```bash
source .venv/bin/activate

python - <<'PY'
import json
from backend.tests.conftest import (
    crear_evento_post, crear_evento_get,
    RecursoDynamoFalso, ClienteCloudWatchFalso,
)
from backend.lambda_api import handler as h
from backend.lambda_api.lib import dynamo, metricas

# 1. Sustituir DynamoDB y CloudWatch por dobles en memoria
recurso = RecursoDynamoFalso()
dynamo._dynamo = recurso
dynamo._votos = None
dynamo._catalogo = None
metricas._cloudwatch = ClienteCloudWatchFalso()

# 2. Construir un evento de API Gateway (payload format 2.0) y invocar
evento = crear_evento_post({"producto": "Laptop Pro", "puntaje": 5,
                            "comentario": "Excelente"})
print(json.dumps(h.lambda_handler(evento, None), indent=2, ensure_ascii=False))
PY
```

Salida real:

```json
{
  "statusCode": 201,
  "headers": {
    "Content-Type": "application/json; charset=utf-8"
  },
  "body": "{\"votoId\": \"c0aec8d641bb47549fc92dac0166413b\", \"producto\": \"Laptop Pro\", \"puntaje\": 5, \"mensaje\": \"Voto registrado correctamente.\"}"
}
```

### 5.2 Con un evento escrito a mano

El evento mínimo que entiende la Lambda es un diccionario con
`requestContext.http.method` y `requestContext.http.path`:

```bash
python - <<'PY'
import json
from backend.tests.conftest import RecursoDynamoFalso, ClienteCloudWatchFalso
from backend.lambda_api import handler as h
from backend.lambda_api.lib import dynamo, metricas

recurso = RecursoDynamoFalso()
dynamo._dynamo = recurso
dynamo._votos = None
dynamo._catalogo = None
metricas._cloudwatch = ClienteCloudWatchFalso()

evento = {
    "version": "2.0",
    "requestContext": {"http": {"method": "GET", "path": "/salud",
                                "requestId": "local-1"}},
    "body": None,
}

print(json.dumps(h.lambda_handler(evento, None), indent=2, ensure_ascii=False))
PY
```

Respuesta:

```json
{
  "statusCode": 200,
  "headers": { "Content-Type": "application/json; charset=utf-8" },
  "body": "{\"status\": \"ok\", \"servicio\": \"encuesta-productos-api\", \"version\": \"1.0.0\"}"
}
```

### 5.3 Con la Lambda de catálogo

```bash
python - <<'PY'
from backend.tests.conftest import ClienteS3Falso, RecursoDynamoFalso
from backend.lambda_catalogo import handler as cat

recurso = RecursoDynamoFalso()
tabla = recurso.Table("academia-olimpo-catalogo")
cat._tabla = tabla

s3 = ClienteS3Falso()
s3.objetos["academia-olimpo-frontend/subidas/productos.csv"] = (
    b"productoId,nombre\nP-001,Teclado mecanico\nP-002,Monitor de 27 pulgadas\n"
)
cat._s3 = s3

evento = {"Records": [{"s3": {"bucket": {"name": "academia-olimpo-frontend"},
                              "object": {"key": "subidas/productos.csv"}}}]}
cat.lambda_handler(evento, None)
print(tabla.items)
PY
```

Salida esperada:

```text
{'P-001': {'productoId': 'P-001', 'nombre': 'Teclado mecanico'},
 'P-002': {'productoId': 'P-002', 'nombre': 'Monitor de 27 pulgadas'}}
```

### 5.4 Con la Lambda real ya desplegada (sin AWS en el código)

Si se prefiere probar contra la API publicada, no hace falta nada local: el
frontend y el `curl` ya apuntan a `https://xhkf9qyfo7.execute-api.us-east-1.amazonaws.com`.

```bash
curl -s https://xhkf9qyfo7.execute-api.us-east-1.amazonaws.com/salud
```

---

## 6. Estructura del código que se está probando

```text
backend/
├── lambda_api/
│   ├── handler.py            # enrutado, códigos de estado y errores
│   └── lib/
│       ├── validacion.py     # reglas del payload de voto
│       ├── dynamo.py         # lectura/escritura y agregación
│       ├── metricas.py       # métricas propias en CloudWatch
│       └── respuestas.py     # envoltorios JSON de la respuesta
├── lambda_catalogo/
│   └── handler.py            # disparador de S3, parseo del CSV
└── tests/                    # suite pytest con dobles en memoria
    ├── conftest.py
    ├── test_handler_api.py
    ├── test_validacion.py
    └── test_lambda_catalogo.py
```

---

## 7. Problemas frecuentes en local

| Síntoma | Causa | Solución |
|---|---|---|
| `ModuleNotFoundError: No module named 'boto3'` al importar el backend fuera de pytest | `boto3` no está instalado y el doble de `conftest.py` solo se registra al importar ese módulo | `pip install boto3`, o importar `backend.tests.conftest` antes de importar el backend (como hacen los snippets de §5) |
| `botocore.exceptions.ClientError: InvalidClientTokenId` al ejecutar la Lambda local | Se intentó publicar métricas con credenciales reales o falsas | Sustituir `metricas._cloudwatch` por `ClienteCloudWatchFalso()` (ver §5.1) |
| `NoRegionError` | Falta la región para construir el cliente | `export AWS_DEFAULT_REGION=us-east-1` |
| La página en `http://localhost:8000` carga pero no llama a la API | `API_BASE` sigue con `REEMPLAZAR` | Sustituir la constante en `frontend/js/config.js` (§4) |
| El navegador bloquea la petición por CORS | Origen no permitido | Solo están `http://localhost:8000`, `http://localhost:8099` y `https://app.academia-olimpo.app` (ver `../04-implementacion/endpoints.md` §8) |
| `pytest: command not found` | Entorno virtual sin activar | `source .venv/bin/activate` |
