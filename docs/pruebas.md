# Guía de pruebas — Encuesta de Productos (EncuestaCloud)

Dos niveles de prueba: **automática** (pytest sobre el backend, sin red ni
credenciales) y **manual** (end-to-end contra la API y el sitio desplegados).

---

## 1. Pruebas automáticas

### 1.1 Preparación

```bash
cd /home/mista/Escritorio/udea/2026-II/cloud-computing/proyecto-final/encuesta-productos
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
```

### 1.2 Ejecutar la suite

```bash
python -m pytest -q
```

Salida actual (28/11/2026):

```text
........................................................................ [ 82%]
...............                                                          [100%]
87 passed in 0.10s
```

| Comando | Para qué |
|---|---|
| `python -m pytest -q` | Suite completa, salida compacta |
| `python -m pytest -v` | Una línea por prueba |
| `python -m pytest backend/tests/test_validacion.py -v` | Un solo archivo |
| `python -m pytest -k "catalogo" -v` | Pruebas cuyo nombre coincide |
| `python -m pytest -x -q` | Parar en el primer fallo (depuración) |
| `python -m pytest --lf -q` | Reejecutar solo las que fallaron la última vez |
| `python -m pytest -m "not slow"` | Excluir las marcadas como lentas |
| `python -m pytest -q --tb=short` | Trazas de error resumidas |

### 1.3 Cobertura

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
backend/tests/conftest.py                 147     20    86%
---------------------------------------------------------------------
TOTAL                                     741     23    97%
87 passed in 0.26s
```

Informes adicionales:

```bash
python -m pytest --cov=backend --cov-report=html -q     # htmlcov/index.html
python -m pytest --cov=backend --cov-report=xml -q      # coverage.xml
```

Cobertura del **código de producción** (sin contar los propios tests):
`handler.py` 100 %, `metricas.py` 100 %, `respuestas.py` 100 %,
`lambda_catalogo/handler.py` 100 %, `validacion.py` 98 %, `dynamo.py` 96 %.

### 1.4 Linter

```bash
python -m ruff check .
python -m ruff format --check .
```

### 1.5 Por qué la suite no toca AWS

`backend/tests/conftest.py`:

- fija `AWS_DEFAULT_REGION=us-east-1` y credenciales ficticias
  (`AWS_ACCESS_KEY_ID=pruebas-local`, …) y `AWS_EC2_METADATA_DISABLED=true`,
  para que el SDK no intente buscar credenciales reales ni consultar el
  servicio de metadatos de EC2;
- si `boto3` no está instalado, registra un módulo `boto3` **en memoria** en
  `sys.modules` (no usa `moto`, que no es una dependencia del proyecto);
- sustituye todos los clientes de AWS del backend por dobles en memoria:
  `TablaDynamoFalsa` (`put_item`/`scan`), `ClienteS3Falso` (`get_object`),
  `ClienteCloudWatchFalso` (`put_metric_data`);
- el fixture `servicios_aws_falsos` es **`autouse`**: aunque un test olvidara un
  stub, no puede salir a la red.

Los constructores de evento (`crear_evento_post`, `crear_evento_get`,
`crear_evento_s3`) reproducen el evento real de API Gateway (payload format 2.0)
y el evento real `ObjectCreated` de S3.

---

## 2. Qué cubre cada archivo de prueba

| Archivo | Pruebas | Código bajo prueba | Cobertura |
|---|---:|---|---|
| `backend/tests/conftest.py` | — (fixtures) | — | Dobles de AWS, constructores de eventos, fixtures (`evento_post`, `evento_get`, `tabla_votos_fake`, `catalogo_fake`, `s3_falso`, `cloudwatch_falso`, `subir_csv`) |
| `backend/tests/test_handler_api.py` | 39 | `backend/lambda_api/handler.py` | Contrato HTTP completo de las 5 rutas |
| `backend/tests/test_validacion.py` | 33 | `backend/lambda_api/lib/validacion.py` | Reglas del payload de voto |
| `backend/tests/test_lambda_catalogo.py` | 15 | `backend/lambda_catalogo/handler.py` | Parseo de CSV y disparo por S3 |

### 2.1 `test_handler_api.py` — contrato HTTP (39 pruebas)

| Bloque | Qué verifica |
|---|---|
| `POST /votos` | `201` con las claves exactas `votoId`, `producto`, `puntaje`, `mensaje`; persistencia del item con los 5 campos; `votoId` con formato UUID hex de 32 caracteres |
| Validación de `POST` | 9 payloads inválidos parametrizados (producto vacío, demasiado corto, demasiado largo, `puntaje` no numérico, 0, 6, comentario de 301 caracteres, sin `producto`, sin `puntaje`) → `422` con `{"error","status"}` y **sin** persistir nada; body que no es JSON → `422`; body que no es un objeto → `422`; `puntaje` decimal → `422` |
| `GET /votos` | Forma `{"votos":[...]}`; orden por `fecha` descendente; parámetro `limite`; lista vacía sin datos; `queryStringParameters: null` → `200` (no `500`); `limite` no numérico → error 4xx (no `500`) |
| `GET /resultados` | Agregación por producto (`totalVotos`, `promedio`, `distribucion` 1–5); orden por promedio descendente; lista vacía; items corruptos (puntaje fuera de rango) no tumban el ranking |
| `GET /catalogo` | Forma `{"catalogo":[...]}` y orden por `nombre`; lista vacía |
| `GET /salud` | `status`, `servicio` y `version` exactos |
| Errores | `404` con `{"error","status"}` para rutas fuera del contrato; método no soportado → `404`; `500` **sin filtrar el detalle interno** a la respuesta pero **sí** en el log; un `422` se registra como aviso, sin *traceback* |
| Métricas propias | Un voto válido publica `VotosRegistrados` = 1 con dimensión `Servicio=encuesta-api` y namespace `EncuestaCloud`; un voto rechazado publica `VotosFallidos` = 1 |
| DynamoDB | `dynamo._tabla` lanza `ValueError` para un nombre de tabla no soportado |

### 2.2 `test_validacion.py` — reglas del payload (33 pruebas)

| Campo | Casos cubiertos |
|---|---|
| `producto` | Vacío o solo espacios; ausente; 1 carácter; 81 caracteres; los extremos 2 y 80 aceptados; recorte de espacios sobrantes |
| `puntaje` | No numérico (`"no-numero"`, `"cinco"`, `""`, `None`, `[]`); `0`; `6`; decimal (`5.5`); extremos 1 y 5; texto numérico `"4"` normalizado a `4`; ausente |
| `comentario` | 301 caracteres rechazado; 300 caracteres aceptado; ausente → `""` |
| Payload | Lista, texto, número, `None` y `True` → rechazados ("debe ser un objeto JSON") |
| Item | `votoId` UUID hex de 32 caracteres; `fecha` ISO-8601 con zona horaria UTC; conjunto exacto de campos; dos votos válidos con identificadores distintos |

### 2.3 `test_lambda_catalogo.py` — Lambda disparada por S3 (15 pruebas)

| Bloque | Qué verifica |
|---|---|
| Parseo del CSV | Con encabezado (`productoId,nombre`), sin encabezado y con encabezado de una columna; CSV vacío; CSV solo con saltos de línea; una sola columna (usa el `productoId` como nombre); filas vacías ignoradas; nombre recortado a 120 caracteres; BOM UTF-8 (exportación de Excel) |
| Flujo completo | Un item por producto en DynamoDB; lectura del objeto en el bucket `academia-olimpo-frontend`; objetos de **otro** bucket ignorados; en un lote solo se procesa el registro del bucket del frontend; un objeto ilegible se registra en el log y no rompe la invocación; un evento sin registros no hace nada |

---

## 3. Checklist de pruebas manuales end-to-end

Todas las órdenes se ejecutan con la API desplegada. Definir primero la URL:

```bash
export AWS_REGION=us-east-1
API_URL=$(aws apigatewayv2 get-apis --region us-east-1 \
  --query "Items[?Name=='academia-olimpo-http-api'].ApiEndpoint" --output text)
echo "$API_URL"
# https://xhkf9qyfo7.execute-api.us-east-1.amazonaws.com
```

| # | Caso | Comando | Resultado esperado |
|---:|---|---|---|
| 1 | Servicio vivo | `curl -s -i "$API_URL/salud"` | `HTTP/2 200` y `{"status":"ok","servicio":"encuesta-productos-api","version":"1.0.0"}` |
| 2 | Votar | `curl -s -X POST "$API_URL/votos" -H 'Content-Type: application/json' -d '{"producto":"Laptop Pro 14","puntaje":5,"comentario":"Excelente relacion precio-calidad"}'` | `HTTP/2 201` y `{"votoId":"<32 hex>","producto":"Laptop Pro 14","puntaje":5,"mensaje":"Voto registrado correctamente."}` |
| 3 | Voto sin comentario (campo opcional) | `curl -s -X POST "$API_URL/votos" -H 'Content-Type: application/json' -d '{"producto":"Teclado mecanico","puntaje":4}'` | `HTTP/2 201`; el item guardado tiene `"comentario":""` |
| 4 | Validación: producto corto | `curl -s -X POST "$API_URL/votos" -H 'Content-Type: application/json' -d '{"producto":"X","puntaje":3}'` | `HTTP/2 422` y `{"error":"El campo 'producto' debe tener entre 2 y 80 caracteres.","status":422}` |
| 5 | Validación: puntaje fuera de rango | `curl -s -X POST "$API_URL/votos" -H 'Content-Type: application/json' -d '{"producto":"Laptop","puntaje":9}'` | `HTTP/2 422` y `{"error":"El campo 'puntaje' debe estar entre 1 y 5.","status":422}` |
| 6 | Validación: body no JSON | `curl -s -X POST "$API_URL/votos" -H 'Content-Type: application/json' -d 'esto-no-es-json'` | `HTTP/2 422` y `{"error":"El cuerpo de la peticion no es JSON valido.","status":422}` |
| 7 | Ver resultados (ranking) | `curl -s "$API_URL/resultados"` | `HTTP/2 200` y `{"resultados":[{"producto":"...","totalVotos":N,"promedio":X.0,"distribucion":{"1":0,"2":0,"3":0,"4":0,"5":1}}, ...]}` ordenado por promedio descendente |
| 8 | Ver votos recientes | `curl -s "$API_URL/votos?limite=3"` | `HTTP/2 200` con `{"votos":[...]}` y como máximo 3 elementos, del más reciente al más antiguo |
| 9 | Límite fuera de rango (se acota) | `curl -s "$API_URL/votos?limite=999"` | `HTTP/2 200`; el servicio devuelve como máximo 100 votos |
| 10 | Ver el catálogo | `curl -s "$API_URL/catalogo"` | `HTTP/2 200` y `{"catalogo":[{"nombre":"Teclado mecanico","productoId":"P-001"}, ...]}` |
| 11 | Subir un CSV y ver el catálogo | `printf 'productoId,nombre\nP-004,Monitor 4K\nP-005,Silla ergonómica\n' > /tmp/productos.csv && aws s3 cp /tmp/productos.csv s3://academia-olimpo-frontend/subidas/productos.csv` y luego `curl -s "$API_URL/catalogo"` | El upload devuelve `upload: ...`; en 1–5 segundos el catálogo incluye `P-004` y `P-005` |
| 12 | El disparador S3 quedó registrado | `aws logs tail /aws/lambda/academia-olimpo-catalogo --since 5m --region us-east-1` | Líneas `procesando objeto key=subidas/productos.csv` y `catalogo actualizado productos=2 key=subidas/productos.csv` |
| 13 | Ruta inexistente | `curl -s -i "$API_URL/no-existe"` | `HTTP/2 404` con `{"message":"Not Found"}` (respuesta nativa de API Gateway) |
| 14 | Método no permitido | `curl -s -i -X POST "$API_URL/salud"` | `HTTP/2 404` |
| 15 | Pre-flight CORS | `curl -s -X OPTIONS "$API_URL/votos" -H 'Origin: https://app.academia-olimpo.app' -H 'Access-Control-Request-Method: POST' -D - -o /dev/null` | `HTTP/2 204` con `access-control-allow-origin: https://app.academia-olimpo.app` y `access-control-max-age: 3600` |
| 16 | Origen no permitido | `curl -s -X OPTIONS "$API_URL/votos" -H 'Origin: https://sitio-malicioso.example' -H 'Access-Control-Request-Method: POST' -D - -o /dev/null` | Sin `access-control-allow-origin` para ese origen |
| 17 | Frontend publicado | `curl -s -o /dev/null -w 'HTTP %{http_code}\n' "https://$(aws cloudfront get-distribution --id EOQV8TMHG9KP3 --query 'Distribution.DomainName' --output text)/index.html"` | `HTTP 200` |
| 18 | El formulario en el navegador | Abrir `https://dhceilu1rskq3.cloudfront.net/index.html`, elegir producto, puntuar 1–5, escribir comentario y pulsar **Enviar voto** | Mensaje de confirmación con el `votoId`; el ranking se actualiza con el voto nuevo |
| 19 | Las métricas propias se publican | `aws cloudwatch get-metric-statistics --namespace EncuestaCloud --metric-name VotosRegistrados --dimensions Name=Servicio,Value=encuesta-api --start-time 2026-11-28T22:00:00Z --end-time 2026-11-29T02:00:00Z --period 300 --statistics Sum --region us-east-1` | `Sum` mayor que 0 (coincide con los votos enviados en el paso 2) |
| 20 | La VM de pruebas arranca y habla con la API | `aws ec2 start-instances --region us-east-1 --instance-ids i-0e7aaac6695fb936f` y, tras 1 minuto, `ssh -i /tmp/opencode/academia-olimpo-key.pem ubuntu@18.206.138.221 'tail -n 20 /var/log/encuesta-smoke.log'` | En el log de la máquina: `API /salud -> HTTP 200`, `Rol asumido: arn:aws:sts::914800441079:assumed-role/academia-olimpo-ec2-role/...` y `metrica VmPruebasActiva publicada`. La métrica también se ve desde CloudWatch: `aws cloudwatch get-metric-statistics --region us-east-1 --namespace EncuestaCloud --metric-name VmPruebasActiva --dimensions Name=Servicio,Value=ec2-pruebas --start-time <inicio> --end-time <fin> --period 300 --statistics Sum`. Al terminar: `aws ec2 stop-instances --region us-east-1 --instance-ids i-0e7aaac6695fb936f` |

### 3.1 Datos de la prueba manual, verificados

```text
$ curl -s "$API_URL/catalogo"
{"catalogo":[{"nombre":"Monitor de 27 pulgadas","productoId":"P-002"},
             {"nombre":"Silla de oficina","productoId":"P-003"},
             {"nombre":"Teclado mecanico","productoId":"P-001"}]}

$ curl -s "$API_URL/resultados"
{"resultados":[{"producto":"Teclado mecanico","totalVotos":1,"promedio":5.0,
                "distribucion":{"1":0,"2":0,"3":0,"4":0,"5":1}},
               {"producto":"Laptop Pro 14","totalVotos":1,"promedio":5.0,
                "distribucion":{"1":0,"2":0,"3":0,"4":0,"5":1}},
               {"producto":"Monitor de 27 pulgadas","totalVotos":1,"promedio":4.0,
                "distribucion":{"1":0,"2":0,"3":0,"4":1,"5":0}}]}

$ curl -s -X POST "$API_URL/votos" -H 'Content-Type: application/json' \
       -d '{"producto":"X","puntaje":9}'
{"error":"El campo 'producto' debe tener entre 2 y 80 caracteres.","status":422}
```

### 3.2 Checklist de cierre

- [ ] `python -m pytest -q` → todas las pruebas en verde
- [ ] `python -m pytest --cov=backend` → cobertura ≥ 95 % del código de producción
- [ ] `python -m ruff check .` → sin errores
- [ ] Caso 1 (salud) responde `200`
- [ ] Caso 2 (voto) responde `201` y el voto aparece en `GET /votos`
- [ ] Caso 7 (resultados) incluye el producto recién votado
- [ ] Caso 11 (CSV) amplía el catálogo
- [ ] Caso 15 (CORS) devuelve las cabeceras correctas
- [ ] Caso 18 (navegador) confirma el voto en pantalla
- [ ] Caso 19 (métricas) muestra `VotosRegistrados` mayor que 0
- [ ] Los logs de la Lambda no contienen datos personales
- [ ] La EC2 queda **apagada** al terminar
