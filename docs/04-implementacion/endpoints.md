# Referencia de la API — Encuesta de Productos (EncuestaCloud)

Contrato HTTP de la Lambda `academia-olimpo-api`, expuesta por Amazon API Gateway
(**HTTP API**, no REST API) en el stage `$default`.

| Dato | Valor |
|---|---|
| Base URL (producción) | `https://xhkf9qyfo7.execute-api.us-east-1.amazonaws.com` |
| Nombre de la API | `academia-olimpo-http-api` (`apiId` = `xhkf9qyfo7`) |
| Región | `us-east-1` · Cuenta `914800441079` |
| Stage | `$default` con auto-deploy (cada cambio de ruta se publica solo) |
| Integración | `AWS_PROXY`, payload format **2.0** |
| Lambda | `academia-olimpo-api` · Python 3.12 · 512 MB · timeout 30 s |
| Handler | `lambda_api.handler.lambda_handler` |
| Formato | JSON en entrada y salida; `Content-Type: application/json; charset=utf-8` |
| Autenticación | **Ninguna**: todas las rutas son públicas (ver `../09-seguridad/seguridad.md`) |

El `apiId` se puede resolver siempre con:

```bash
aws apigatewayv2 get-apis --region us-east-1 \
  --query "Items[?Name=='academia-olimpo-http-api'].ApiEndpoint" --output text
```

---

## 1. Resumen de rutas

| Método | Ruta | Propósito | Parámetros | Cuerpo de la petición | Respuesta | Permisos / rol |
|---|---|---|---|---|---|---|
| `POST` | `/votos` | Registrar un voto | — | `{"producto", "puntaje", "comentario"?}` | `201` `{"votoId","producto","puntaje","mensaje"}` | Público, sin token. El **rol de ejecución** `academia-olimpo-lambda-role` escribe solo en `academia-olimpo-votos` |
| `GET` | `/votos` | Listar votos recientes | Query `limite` (opcional, 1–100, por defecto 50) | — | `200` `{"votos":[...]}` | Público, sin token. `academia-olimpo-lambda-role` lee `academia-olimpo-votos` |
| `GET` | `/resultados` | Ranking agregado por producto | — | — | `200` `{"resultados":[...]}` | Público, sin token. Lectura de `academia-olimpo-votos` |
| `GET` | `/catalogo` | Catálogo de productos | — | — | `200` `{"catalogo":[...]}` | Público, sin token. Lectura de `academia-olimpo-catalogo` |
| `GET` | `/salud` | Sonda de disponibilidad | — | — | `200` `{"status","servicio","version"}` | Público, sin token. No toca datos |

Ninguna ruta exige credenciales AWS ni token de aplicación: el control de acceso
es la **origen** (CORS) y el **costo** por petición (ver `../09-seguridad/seguridad.md`).

---

## 2. `POST /votos`

Registra un voto. Es la operación de escritura del flujo exigido por el PDF
(formulario → API → almacenamiento → respuesta).

### Reglas de validación

| Campo | Tipo | Obligatorio | Regla | Mensaje de error |
|---|---|---|---|---|
| `producto` | texto | Sí | 2 a 80 caracteres, se recorta el espacio sobrante | `El campo 'producto' es obligatorio.` / `El campo 'producto' debe tener entre 2 y 80 caracteres.` |
| `puntaje` | entero | Sí | Entre 1 y 5 (se acepta `"4"` en texto) | `El campo 'puntaje' debe ser un numero entero entre 1 y 5.` / `El campo 'puntaje' debe estar entre 1 y 5.` |
| `comentario` | texto | No | Hasta 300 caracteres; si no viene se guarda `""` | `El campo 'comentario' no puede superar 300 caracteres.` |

El cuerpo debe ser un objeto JSON. Si no es JSON válido o no es un objeto, la
respuesta es `422`.

### Petición

```bash
curl -s -X POST https://xhkf9qyfo7.execute-api.us-east-1.amazonaws.com/votos \
  -H 'Content-Type: application/json' \
  -d '{"producto": "Laptop Pro 14", "puntaje": 5, "comentario": "Excelente relacion precio-calidad"}'
```

```json
{
  "producto": "Laptop Pro 14",
  "puntaje": 5,
  "comentario": "Excelente relacion precio-calidad"
}
```

### Respuesta `201 Created`

```json
{
  "votoId": "2e928094f9b0482088004753918596a3",
  "producto": "Laptop Pro 14",
  "puntaje": 5,
  "mensaje": "Voto registrado correctamente."
}
```

- `votoId` es un UUID en hexadecimal de 32 caracteres y es la clave primaria del
  item en DynamoDB (`academia-olimpo-votos`).
- El item almacenado tiene exactamente los campos `votoId`, `producto`,
  `puntaje`, `comentario` y `fecha` (ISO-8601 UTC, p. ej. `2026-11-28T23:08:49+00:00`).
- Cada llamada válida publica las métricas `VotosRegistrados` (Count = 1) y
  `PuntajeAcumulado` (el puntaje) en el namespace `EncuestaCloud`.

### Errores de esta ruta

| Situación | Código | Cuerpo |
|---|---|---|
| Payload inválido (falta `producto`, rangos rotos, body no JSON, body no objeto) | `422` | `{"error": "El campo 'producto' debe tener entre 2 y 80 caracteres.", "status": 422}` |
| Error no controlado (DynamoDB caído, permiso denegado) | `500` | `{"error": "Error interno. Intente nuevamente.", "status": 500}` |

---

## 3. `GET /votos`

Devuelve los votos más recientes.

### Parámetros

| Parámetro | Tipo | Obligatorio | Por defecto | Rango | Notas |
|---|---|---|---|---|---|
| `limite` | entero | No | `50` | 1 a 100 | Valores fuera del rango se ajustan al rango. Un valor no numérico devuelve `422` según el código del repositorio (ver §7). |

### Petición

```bash
curl -s 'https://xhkf9qyfo7.execute-api.us-east-1.amazonaws.com/votos?limite=50'
```

### Respuesta `200 OK`

```json
{
  "votos": [
    {
      "votoId": "9ab0029aa3784c5c812c7813be0b050c",
      "producto": "Monitor de 27 pulgadas",
      "puntaje": 4,
      "comentario": "Se ve muy bien, lo recomiendo",
      "fecha": "2026-11-28T23:08:49+00:00"
    }
  ]
}
```

| Campo | Tipo | Notas |
|---|---|---|
| `votoId` | string | UUID hex de 32 caracteres |
| `producto` | string | Texto enviado por el votante, recortado |
| `puntaje` | entero | 1–5 |
| `comentario` | string | Hasta 300 caracteres; `""` si no se envió |
| `fecha` | string | ISO-8601 con zona horaria (UTC) |

Sin votos almacenados la respuesta es `{"votos": []}` (no es un error).

---

## 4. `GET /resultados`

Agrega los votos por producto: total, promedio y distribución de puntajes 1–5.
El ranking ordena por promedio descendente y, a igualdad de promedio, por número
de votos descendente.

### Petición

```bash
curl -s https://xhkf9qyfo7.execute-api.us-east-1.amazonaws.com/resultados
```

### Respuesta `200 OK`

```json
{
  "resultados": [
    {
      "producto": "Teclado mecanico",
      "totalVotos": 1,
      "promedio": 5.0,
      "distribucion": { "1": 0, "2": 0, "3": 0, "4": 0, "5": 1 }
    },
    {
      "producto": "Monitor de 27 pulgadas",
      "totalVotos": 1,
      "promedio": 4.0,
      "distribucion": { "1": 0, "2": 0, "3": 0, "4": 1, "5": 0 }
    }
  ]
}
```

| Campo | Tipo | Notas |
|---|---|---|
| `producto` | string | Producto agregado |
| `totalVotos` | entero | Votos contados para ese producto |
| `promedio` | número | Promedio del puntaje, 2 decimales |
| `distribucion` | objeto | Conteo por puntaje con las claves `"1"` … `"5"` (siempre las cinco) |

Los items con puntaje fuera de 1–5 (por ejemplo, si alguien escribe directo en
la tabla) se ignoran en la agregación en vez de tumbar el ranking.

Sin votos la respuesta es `{"resultados": []}`.

---

## 5. `GET /catalogo`

Devuelve el catálogo de productos cargado desde los CSV subidos a S3.

### Petición

```bash
curl -s https://xhkf9qyfo7.execute-api.us-east-1.amazonaws.com/catalogo
```

### Respuesta `200 OK`

```json
{
  "catalogo": [
    { "productoId": "P-001", "nombre": "Teclado mecanico" },
    { "productoId": "P-002", "nombre": "Monitor de 27 pulgadas" },
    { "productoId": "P-003", "nombre": "Silla de oficina" }
  ]
}
```

Ordenado por `nombre`. Sin catálogo cargado: `{"catalogo": []}`.

El catálogo se llena cuando un CSV llega a `s3://academia-olimpo-frontend/subidas/`
y la Lambda `academia-olimpo-catalogo` (disparador `s3:ObjectCreated:*`) lo
parsea y escribe un item por producto.

---

## 6. `GET /salud`

Sonda de disponibilidad. No accede a DynamoDB, así que sirve para comprobar que
la Lambda y el API Gateway están vivos.

```bash
curl -s https://xhkf9qyfo7.execute-api.us-east-1.amazonaws.com/salud
```

```json
{
  "status": "ok",
  "servicio": "encuesta-productos-api",
  "version": "1.0.0"
}
```

---

## 7. Códigos de estado y cuerpo de error

Todas las respuestas de error de la Lambda usan la misma forma:

```json
{ "error": "mensaje controlado", "status": 422 }
```

| Código | Origen | Cuándo ocurre | Cuerpo |
|---|---|---|---|
| `200` | Lambda | Petición válida de lectura | Cuerpo del contrato |
| `201` | Lambda | Voto registrado | `{"votoId","producto","puntaje","mensaje"}` |
| `204` | API Gateway | Pre-flight CORS (`OPTIONS`), la Lambda no se invoca | Sin cuerpo |
| `403` | API Gateway | Origen no permitido por CORS o petición sin firma cuando el API exige `API_KEY` (hoy no) | Cuerpo de API Gateway |
| `404` | API Gateway | Ruta no registrada o método distinto del esperado (p. ej. `POST /salud`) | `{"message":"Not Found"}` |
| `404` | Lambda | Evento que no coincide con ninguna ruta del contrato (solo alcanzable en pruebas unitarias: la API Gateway no enruta esos eventos) | `{"error": "Ruta no encontrada: GET /otra", "status": 404}` |
| `422` | Lambda | Fallo de validación de negocio | `{"error": "...", "status": 422}` |
| `429` | API Gateway | Throttling de la API o de la Lambda | Cuerpo de API Gateway |
| `500` | Lambda | Error no controlado; el detalle interno **nunca** sale en la respuesta, solo en el log | `{"error": "Error interno. Intente nuevamente.", "status": 500}` |
| `502` / `504` | API Gateway | La Lambda devolvió una respuesta inválida o agotó el tiempo (30 s) | Cuerpo de API Gateway |

### Comportamiento observado en la API desplegada (28/11/2026)

| Petición | Resultado en AWS | Resultado con el código del repositorio |
|---|---|---|
| `GET /votos?limite=abc` | `500` `{"error":"Error interno. Intente nuevamente.","status":500}` | `422` `{"error":"El parametro 'limite' debe ser un numero entero.","status":422}` |
| `GET /votos` (sin query string) | `200` | `200` |
| `GET /votos` (`puntaje` en la respuesta) | `"puntaje": "4"` (cadena) | `"puntaje": 4` (entero) |

La Lambda desplegada (código `2026-11-28T23:06:03Z`) es anterior a la última
versión de `backend/lambda_api/handler.py` y `backend/lambda_api/lib/dynamo.py`.
Las dos diferencias se corrigen reejecutando el script de despliegue de las
funciones:

```bash
bash infra/scripts/deploy/04-lambda.sh
```

---

## 8. CORS

La configuración vive en el API Gateway (no en el código de la Lambda), por eso
API Gateway añade las cabeceras CORS también a las respuestas de error.

| Propiedad | Valor |
|---|---|
| `AllowOrigins` | `https://dhceilu1rskq3.cloudfront.net` · `https://app.academia-olimpo.app` · `http://localhost:8000` · `http://localhost:8099` |
| `AllowMethods` | `GET`, `POST`, `OPTIONS` |
| `AllowHeaders` | `content-type`, `authorization` |
| `MaxAge` | `3600` s |
| Credenciales | `credentials: "omit"` en el cliente: no se envían cookies ni credenciales |

Comprobación del pre-flight:

```bash
curl -s -X OPTIONS https://xhkf9qyfo7.execute-api.us-east-1.amazonaws.com/votos \
  -H 'Origin: https://app.academia-olimpo.app' \
  -H 'Access-Control-Request-Method: POST' -D - -o /dev/null
```

Respuesta real (28/11/2026):

```text
HTTP/2 204
access-control-allow-origin: https://app.academia-olimpo.app
access-control-allow-methods: GET,OPTIONS,POST
access-control-allow-headers: authorization,content-type
vary: origin
access-control-max-age: 3600
```

Los orígenes `http://localhost:8000` y `http://localhost:8099` existen solo para
desarrollo local; se pueden quitar cuando la aplicación se use únicamente desde
el dominio propio:

```bash
aws apigatewayv2 update-api --region us-east-1 --api-id xhkf9qyfo7 \
  --cors-configuration '{
    "AllowOrigins": ["https://app.academia-olimpo.app"],
    "AllowMethods": ["GET","POST","OPTIONS"],
    "AllowHeaders": ["content-type","authorization"],
    "MaxAge": 3600
  }'
```

---

## 9. Límites y cautelas de uso

| Límite | Valor | Dónde está impuesto |
|---|---|---|
| Tamaño máximo del cuerpo | 10 MB | API Gateway |
| Votos devueltos por `GET /votos` | 100 | `handler.py` (`min(max(limite, 1), 100)`) |
| Timeout de la invocación | 30 s | Configuración de la Lambda |
| Duración del `votoId` | 32 caracteres hex | `lib/validacion.py` (`uuid4().hex`) |
| Longitud del comentario | 300 caracteres | `lib/validacion.py` |
| Longitud del producto | 2–80 caracteres | `lib/validacion.py` |

- `GET /votos` y `GET /resultados` leen con `Scan` sobre la tabla completa: con
  volúmenes de cientos de miles de votos habría que mover la consulta a `Query`
  con un índice o a DynamoDB Streams. Para el alcance de una encuesta académica
  el `Scan` es aceptable y evita índices adicionales.
- No hay paginación con cursor: `GET /votos` siempre devuelve los votos ordenados
  por `fecha` descendente.
