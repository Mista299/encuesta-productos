# Monitoreo y observabilidad — Encuesta de Productos (EncuestaCloud)

Qué se mide, dónde se mira y qué hacer cuando salta una alarma.

- **Región:** `us-east-1` · **Cuenta:** `914800441079`
- **Namespace propio:** `EncuestaCloud` · **Dimensión propia:** `Servicio`
- **Consola de CloudWatch:** https://us-east-1.console.aws.amazon.com/cloudwatch/home?region=us-east-1

---

## 1. Log groups

| Log group | Contenido | Retención | Creado por |
|---|---|---|---|
| `/aws/lambda/academia-olimpo-api` | Peticiones atendidas por la API: método, ruta, `requestId`, y el resultado (`voto registrado votoId=... producto=...`) | **14 días** | `04-lambda.sh` |
| `/aws/lambda/academia-olimpo-catalogo` | Procesamiento de los CSV subidos a S3: `procesando objeto key=...`, `catalogo actualizado productos=N key=...` | **14 días** | `04-lambda.sh` |
| `/aws/academia/ec2-pruebas` | Reservado para la VM de pruebas. **En la práctica está vacío**: la prueba de humo escribe en `/var/log/encuesta-smoke.log` dentro de la instancia (no hay agente de CloudWatch instalado), así que su salida se lee por SSH | **14 días** | `04-lambda.sh` |

Los log groups se crean **antes** que las funciones a propósito: si no existen,
AWS los crea sin caducidad y los logs se acumulan para siempre (costo y ruido).

Formato: `LogFormat=JSON` (AWS Logs Insights permite consultarlos con filtros).

Verificar y corregir la retención:

```bash
aws logs describe-log-groups --region us-east-1 \
  --query 'logGroups[?contains(logGroupName,`academia-olimpo`)].{N:logGroupName,D:retentionInDays}' --output json

aws logs put-retention-policy --region us-east-1 \
  --log-group-name /aws/lambda/academia-olimpo-api --retention-in-days 14
```

---

## 2. Métricas propias (namespace `EncuestaCloud`)

Las publica la Lambda de la API (`backend/lambda_api/lib/metricas.py`) con un
`put_metric_data` por evento. Dimensión: `Servicio=encuesta-api`.

| Métrica | Unidad | Qué mide | Quién la publica |
|---|---|---|---|
| `VotosRegistrados` | Count | Número de votos **aceptados** (valor 1 por voto) | `metricas.voto_registrado()` |
| `PuntajeAcumulado` | Count | Suma de los **puntajes** de los votos aceptados (1–5 por voto) | `metricas.voto_registrado()` |
| `VotosFallidos` | Count | Número de votos **rechazados** por la validación | `metricas.voto_fallido()` |

Además, la VM de pruebas publica `VmPruebasActiva` (dimensión
`Servicio=ec2-pruebas`) desde su prueba de humo cada 15 minutos: sirve para ver
que la máquina existe y está viva aunque esté apagada.

> **Discrepancia con `ARQUITECTURA.md` §2.4:** ese documento anuncia 2 métricas
> propias (`VotosRegistrados` con Count + Sum del puntaje, y `VotosFallidos`).
> El código publica **3** nombres distintos, porque CloudWatch no admite dos
> estadísticas en una misma métrica con valores distintos: el "Sum del puntaje"
> es la métrica `PuntajeAcumulado`. Lo que se grafica en el tablero es el par
> `VotosRegistrados` + `PuntajeAcumulado`. El nombre `PuntajeAcumulado` es el
> que hay que usar en consultas y alarmas; `ARQUITECTURA.md` debería
> actualizarse.

Las métricas propias **sí cuestan** (0,30 USD por métrica al mes y por
dimensión): 3 métricas × 0,30 = 0,90 USD/mes. Las nativas de Lambda y
DynamoDB no cuestan.

### Consulta de las métricas propias

```bash
aws cloudwatch get-metric-statistics --region us-east-1 \
  --namespace EncuestaCloud \
  --metric-name VotosRegistrados \
  --dimensions Name=Servicio,Value=encuesta-api \
  --start-time 2026-11-28T22:00:00Z --end-time 2026-11-29T00:00:00Z \
  --period 300 --statistics Sum
```

Salida real (28/11/2026):

```json
{
    "Label": "VotosRegistrados",
    "Datapoints": [
        {
            "Timestamp": "2026-11-28T18:05:00-05:00",
            "Sum": 3.0,
            "Unit": "Count"
        }
    ]
}
```

Puntaje acumulado del mismo periodo:

```bash
aws cloudwatch get-metric-statistics --region us-east-1 \
  --namespace EncuestaCloud --metric-name PuntajeAcumulado \
  --dimensions Name=Servicio,Value=encuesta-api \
  --start-time 2026-11-28T22:00:00Z --end-time 2026-11-29T00:00:00Z \
  --period 300 --statistics Sum
```

Votos rechazados:

```bash
aws cloudwatch get-metric-statistics --region us-east-1 \
  --namespace EncuestaCloud --metric-name VotosFallidos \
  --dimensions Name=Servicio,Value=encuesta-api \
  --start-time 2026-11-28T22:00:00Z --end-time 2026-11-29T00:00:00Z \
  --period 300 --statistics Sum
```

---

## 3. Métricas nativas

No las publica el código: las publica AWS y **no cuestan**.

### AWS/Lambda (dimensión `FunctionName=academia-olimpo-api`)

| Métrica | Significado |
|---|---|
| `Invocations` | Número de invocaciones en el periodo |
| `Errors` | Invocaciones que terminaron en error no controlado (las `422` **no** cuentan como error: son respuestas normales) |
| `Throttles` | Invocaciones limitadas por concurrencia (429) |
| `Duration` | Duración de la invocación en milisegundos (estadísticas `Average`, `Maximum`, `p95`…) |
| `ConcurrentExecutions` | Invocaciones simultáneas |

Para la Lambda de catálogo, las mismas métricas con
`FunctionName=academia-olimpo-catalogo`.

```bash
aws cloudwatch list-metrics --region us-east-1 --namespace AWS/Lambda \
  --dimensions Name=FunctionName,Value=academia-olimpo-api \
  --query 'Metrics[].MetricName' --output text
```

```bash
aws cloudwatch get-metric-statistics --region us-east-1 \
  --namespace AWS/Lambda --metric-name Invocations \
  --dimensions Name=FunctionName,Value=academia-olimpo-api \
  --start-time 2026-11-28T22:00:00Z --end-time 2026-11-29T00:00:00Z \
  --period 300 --statistics Sum
```

Salida real:

```json
{
    "Label": "Invocations",
    "Datapoints": [
        { "Timestamp": "2026-11-28T18:05:00-05:00", "Sum": 14.0, "Unit": "Count" },
        { "Timestamp": "2026-11-28T18:30:00-05:00", "Sum": 5.0,  "Unit": "Count" },
        { "Timestamp": "2026-11-28T18:35:00-05:00", "Sum": 4.0,  "Unit": "Count" }
    ]
}
```

### AWS/DynamoDB (dimensión `TableName=academia-olimpo-votos`)

| Métrica | Significado |
|---|---|
| `ConsumedWriteCapacityUnits` | Unidades de escritura consumidas (cada `PutItem` de un voto ≈ 1 unidad) |
| `ConsumedReadCapacityUnits` | Unidades de lectura consumidas (cada `Scan` ≈ 1 unidad por KB leído) |
| `SuccessfulRequestLatency` | Latencia de las operaciones exitosas |
| `ReturnedItemCount` | Items devueltos por las lecturas |

```bash
aws cloudwatch get-metric-statistics --region us-east-1 \
  --namespace AWS/DynamoDB --metric-name ConsumedWriteCapacityUnits \
  --dimensions Name=TableName,Value=academia-olimpo-votos \
  --start-time 2026-11-28T22:00:00Z --end-time 2026-11-29T00:00:00Z \
  --period 300 --statistics Sum
```

Las tablas están en modo `PAY_PER_REQUEST`, así que estas métricas no son un
"límite" sino el gasto real: si `ConsumedWriteCapacityUnits` sube mucho sin que
haya votos, hay lecturas innecesarias (`Scan` repetidos).

---

## 4. Alarmas

Las crea `07-monitoreo.sh`. Todas tienen `period=300` (5 minutos),
`evaluation-periods=1`, `treat-missing-data=notBreaching` y apuntan al topic SNS
`academia-olimpo-alarmas` (también como acción de estado OK).

| Alarma | Métrica | Condición | Qué significa | Qué hacer |
|---|---|---|---|---|
| `LambdaErrores` | `AWS/Lambda` `Errors` (dim. `FunctionName=academia-olimpo-api`) | `Sum >= 1` en 5 min | La API lanzó una excepción no controlada | Ver `aws logs tail /aws/lambda/academia-olimpo-api --since 10m`: buscar el `Traceback`. Las causas típicas son un `AccessDenied` de IAM (rol o permisos desalineados) o un `PutItem` rechazado. Comprobar el rol: `aws lambda get-function-configuration --function-name academia-olimpo-api --query Role` |
| `LambdaThrottles` | `AWS/Lambda` `Throttles` | `Sum >= 1` en 5 min | La Lambda está recibiendo más peticiones de las que attends | Subir la memoria (de 512 MB a 1024 MB reduce el número de entornos concurrentes) o reservar concurrencia: `aws lambda put-function-concurrency --function-name academia-olimpo-api --reserved-concurrent-executions 20`. Si la carga es legítima y alta, es el momento de revisar el costo |
| `LambdaLatenciaAlta` | `AWS/Lambda` `Duration` (estadística extendida `p95`) | `p95 > 3000 ms` | La API responde lento | La causa más probable es un `Scan` grande sobre la tabla de votos o un arranque en frío. Ver la duración por percentil y el número de items de la tabla: `aws dynamodb scan --table-name academia-olimpo-votos --select COUNT` |
| `CatalogoErrores` | `AWS/Lambda` `Errors` (dim. `FunctionName=academia-olimpo-catalogo`) | `Sum >= 1` en 5 min | La Lambda que procesa los CSV falló | `aws logs tail /aws/lambda/academia-olimpo-catalogo --since 10m`. Causa típica: el CSV no se puede leer (`no se pudo leer el objeto`) o el rol perdió `s3:GetObject` sobre el prefijo `subidas/` |
| `VotosFallidos` | `EncuestaCloud` `VotosFallidos` (dim. `Servicio=encuesta-api`) | `Sum >= 20` en 5 min | Muchos votos rechazados por validación | No es un fallo del servicio: o bien un cliente roto (envía mal el formulario) o bien un abuso automatizado. Mirar `aws logs tail /aws/lambda/academia-olimpo-api --since 10m | grep validacion` para ver el motivo dominante. Si son `puntaje` inválidos de forma masiva, es abuso: aplicar WAF con *rate limiting* (ver `../09-seguridad/seguridad.md` §4.2) |

> **Discrepancia con `ARQUITECTURA.md` §2.4:** ese documento anuncia las
> alarmas `LambdaErrores`, `LambdaThrottles`, `CatalogoErrores` y
> `DynamoDBThrottles`. Las tres primeras existen con esos nombres; la cuarta
> (`DynamoDBThrottles`) **no está implementada** porque las tablas están en modo
> on-demand, que no se throttlea por capacidad provisionada. En su lugar hay dos
> alarmas que sí aportan: `LambdaLatenciaAlta` y `VotosFallidos`.

Estado de las alarmas (28/11/2026):

```bash
aws cloudwatch describe-alarms --region us-east-1 \
  --query 'MetricAlarms[].{Alarma:AlarmName,Metrica:MetricName,Umbral:Threshold,Estado:StateValue}' --output json
```

```json
[
  {"Alarma":"CatalogoErrores","Metrica":"Errors","Umbral":1.0,"Estado":"OK"},
  {"Alarma":"LambdaErrores","Metrica":"Errors","Umbral":1.0,"Estado":"OK"},
  {"Alarma":"LambdaLatenciaAlta","Metrica":"Duration","Umbral":3000.0,"Estado":"OK"},
  {"Alarma":"LambdaThrottles","Metrica":"Throttles","Umbral":1.0,"Estado":"OK"},
  {"Alarma":"VotosFallidos","Metrica":"VotosFallidos","Umbral":20.0,"Estado":"OK"}
]
```

### Notificaciones por correo

El topic SNS `academia-olimpo-alarmas` **no tiene suscriptores**, así que las
alarmas todavía no avisan a nadie. Para activarlas:

```bash
aws sns subscribe --region us-east-1 \
  --topic-arn arn:aws:sns:us-east-1:914800441079:academia-olimpo-alarmas \
  --protocol email --notification-endpoint correo@dominio.com
```

AWS envía un correo de confirmación: hasta que no se confirma, la suscripción
queda en `PendingConfirmation`.

### Crear o modificar una alarma a mano

```bash
aws cloudwatch put-metric-alarm --region us-east-1 \
  --alarm-name LambdaErrores \
  --alarm-description "La Lambda de la API lanzo errores." \
  --namespace AWS/Lambda --metric-name Errors \
  --dimensions Name=FunctionName,Value=academia-olimpo-api \
  --statistic Sum --period 300 --evaluation-periods 1 --threshold 1 \
  --comparison-operator GreaterThanOrEqualToThreshold \
  --treat-missing-data notBreaching \
  --alarm-actions arn:aws:sns:us-east-1:914800441079:academia-olimpo-alarmas
```

### Probar una alarma sin esperar a que salte

```bash
aws cloudwatch put-metric-data --region us-east-1 \
  --namespace EncuestaCloud --metric-data \
  'MetricName=VotosFallidos,Value=25,Unit=Count,Dimensions=[{Name=Servicio,Value=encuesta-api}]'
```

La alarma `VotosFallidos` (umbral 20) debe pasar a `ALARM` en el siguiente
periodo de 5 minutos.

---

## 5. Dashboard `academia-olimpo-dashboard`

Creado por `07-monitoreo.sh` con 4 widgets (periodo 5 min):

| Widget | Métricas |
|---|---|
| Invocaciones de la API (5 min) | `AWS/Lambda` `Invocations` y `Errors` de `academia-olimpo-api` |
| Duración de la invocación (promedio y p95) | `AWS/Lambda` `Duration` de `academia-olimpo-api` |
| Votos registrados y votos fallidos | `EncuestaCloud` `VotosRegistrados` y `VotosFallidos` (`Servicio=encuesta-api`) |
| Consumo de DynamoDB (tabla de votos) | `AWS/DynamoDB` `ConsumedWriteCapacityUnits` y `ConsumedReadCapacityUnits` de `academia-olimpo-votos` |

```bash
aws cloudwatch list-dashboards --region us-east-1 --output json
aws cloudwatch get-dashboard --region us-east-1 --dashboard-name academia-olimpo-dashboard --output json
```

En la consola:
https://us-east-1.console.aws.amazon.com/cloudwatch/home?region=us-east-1#dashboards:name=academia-olimpo-dashboard

### Ejemplo de widget con CloudWatch Logs Insights

```sql
fields @timestamp, @message
| filter @message like /voto registrado/
| sort @timestamp desc
| limit 20
```

---

## 6. Cómo ver la información: guía rápida

### 6.1 Logs en vivo

```bash
# Logs de la API
aws logs tail /aws/lambda/academia-olimpo-api --region us-east-1 --since 10m

# Solo los errores de la Lambda de catálogo
aws logs tail /aws/lambda/academia-olimpo-catalogo --region us-east-1 --since 10m --filter-pattern "ERROR"

# Logs de la VM de pruebas: el log group esta vacio (ver la seccion 1);
# la salida de la prueba de humo se lee por SSH:
ssh -i /tmp/opencode/academia-olimpo-key.pem ubuntu@18.206.138.221 \
  'tail -n 20 /var/log/encuesta-smoke.log'

# El estado de la VM si se ve en CloudWatch, con la metrica VmPruebasActiva:
aws cloudwatch get-metric-statistics --region us-east-1 \
  --namespace EncuestaCloud --metric-name VmPruebasActiva \
  --dimensions Name=Servicio,Value=ec2-pruebas \
  --start-time 2026-11-28T22:00:00Z --end-time 2026-11-29T00:00:00Z \
  --period 300 --statistics Sum

# Consulta histórica con Logs Insights
aws logs start-query --region us-east-1 \
  --log-group-name /aws/lambda/academia-olimpo-api \
  --start-time 1756380000 --end-time 1756466400 \
  --query-string 'fields @timestamp, @message | filter @message like /voto/ | limit 50' \
  --query-language 'CWLI' | cut -d' ' -f2
```

### 6.2 Métricas

```bash
# Votos registrados (métrica propia)
aws cloudwatch get-metric-statistics --region us-east-1 \
  --namespace EncuestaCloud --metric-name VotosRegistrados \
  --dimensions Name=Servicio,Value=encuesta-api \
  --start-time 2026-11-28T22:00:00Z --end-time 2026-11-29T00:00:00Z \
  --period 300 --statistics Sum

# Errores de la Lambda (métrica nativa)
aws cloudwatch get-metric-statistics --region us-east-1 \
  --namespace AWS/Lambda --metric-name Errors \
  --dimensions Name=FunctionName,Value=academia-olimpo-api \
  --start-time 2026-11-28T22:00:00Z --end-time 2026-11-29T00:00:00Z \
  --period 300 --statistics Sum

# Duración p95 de la invocación
aws cloudwatch get-metric-statistics --region us-east-1 \
  --namespace AWS/Lambda --metric-name Duration \
  --dimensions Name=FunctionName,Value=academia-olimpo-api \
  --start-time 2026-11-28T22:00:00Z --end-time 2026-11-29T00:00:00Z \
  --period 300 --statistics p95
```

### 6.3 Alarmas

```bash
aws cloudwatch describe-alarms --region us-east-1 \
  --query 'MetricAlarms[].{Alarma:AlarmName,Estado:StateValue,Umbral:Threshold,Accion:AlarmActions}' --output json
```

### 6.4 En la consola de AWS

| Qué | URL |
|---|---|
| CloudWatch (métricas, alarmas, dashboard) | https://us-east-1.console.aws.amazon.com/cloudwatch/home?region=us-east-1 |
| Dashboard del proyecto | https://us-east-1.console.aws.amazon.com/cloudwatch/home?region=us-east-1#dashboards:name=academia-olimpo-dashboard |
| Alarmas | https://us-east-1.console.aws.amazon.com/cloudwatch/home?region=us-east-1#alarmsV2:alarmFilter=ALL |
| Logs (grupos y streams) | https://us-east-1.console.aws.amazon.com/cloudwatch/home?region=us-east-1#logsV2:log-groups |
| Logs Insights | https://us-east-1.console.aws.amazon.com/cloudwatch/home?region=us-east-1#logsV2:log-group/log-group-name/%2Faws%2Flambda%2Facademia-olimpo-api |
| Lambda (métricas por función) | https://us-east-1.console.aws.amazon.com/lambda/home?region=us-east-1#/functions/academia-olimpo-api/monitoring |
| DynamoDB (métricas por tabla) | https://us-east-1.console.aws.amazon.com/dynamodbv2/home?region=us-east-1#table?tn=academia-olimpo-votos&tab=metrics |
| API Gateway (métricas) | https://us-east-1.console.aws.amazon.com/apigatewayv2/home?region=us-east-1#/apis/xhkf9qyfo7/stages/$default/monitoring |

---

## 7. Trazabilidad de una petición (de extremo a extremo)

1. **Entrada:** CloudWatch Logs de `/aws/lambda/academia-olimpo-api` →
   `request method=POST path=/votos requestId=...`
2. **Persistencia:** `voto almacenado votoId=...`
3. **Métrica:** `VotosRegistrados` = 1 y `PuntajeAcumulado` = puntaje
4. **Salida:** `voto registrado votoId=... producto=...` y la respuesta `201`
5. **Verificación desde fuera:**
   `curl -s "https://xhkf9qyfo7.execute-api.us-east-1.amazonaws.com/votos?limite=1"`

El `requestId` de API Gateway es la clave para correlacionar la entrada con la
salida en los logs y con las trazas de CloudWatch (CloudTrail registra las
llamadas a `lambda:InvokeFunction`).

```bash
# Trazas de CloudTrail de las invocaciones a la Lambda
aws cloudtrail lookup-events --region us-east-1 \
  --lookup-attributes AttributeKey=EventName,AttributeValue=Invoke \
  --max-results 20
```
