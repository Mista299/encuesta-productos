# Seguridad — Encuesta de Productos (EncuestaCloud)

Este documento describe el modelo de amenazas, los controles implementados, las
**limitaciones conocidas** (que en este proyecto son varias y conviene decir con
sus nombres) y el cumplimiento de la Ley 1581 de 2012.

---

## 1. Alcance y activos

| Activo | Descripción | Criticidad |
|---|---|---|
| Votos de la encuesta | Registros `{votoId, producto, puntaje, comentario, fecha}` en DynamoDB | Media: son la respuesta de negocio |
| Catálogo de productos | Items `{productoId, nombre}` en DynamoDB | Baja |
| Bucket del frontend | HTML, CSS y JS en `academia-olimpo-frontend` | Media: si se sustituye, se puede redirigir el tráfico o inyectar scripts |
| Credenciales de AWS | Usuario `aws-lambda` con `AdministratorAccess` en la cuenta | **Alta**: afecta a toda la cuenta |
| VM de pruebas | `t3.micro` con acceso por SSH | Media |
| API pública | 5 rutas HTTP sin autenticación | Media |

---

## 2. Modelo de amenazas (breve)

| Actor | Superficie de ataque | Objetivo plausible | Control que lo mitiga |
|---|---|---|---|
| Visitante anónimo (navegador o `curl`) | Las 5 rutas de API Gateway | Inyectar votos falsos, degradar el servicio, leer datos | Validación estricta del payload, CORS restringido, sin datos personales almacenados, throttling de API Gateway (límite de la cuenta) |
| Bot / atacante automatizado | Enviar miles de votos por minuto | Sesgar el ranking | **Limitación real:** no hay WAF ni rate limiting por origen. Ver §4 |
| Visitante desde otra web | Llamar a la API desde `sitio-malicioso.example` | Usar la API como servicio | CORS con `AllowOrigins` cerrado: el navegador no permite la lectura de la respuesta desde orígenes no permitidos |
| Atacante con acceso al bucket | Leer o sobrescribir el frontend | Inyectar JavaScript, redirigir usuarios | Bucket privado (`BlockPublicAccess` total), política que solo permite `s3:GetObject` a CloudFront con `AWS:SourceArn` acotado a la distribución, versionado activo (se puede volver a una versión anterior) |
| Atacante con credenciales filtradas | Todo lo que permita `AdministratorAccess` | Borrar el proyecto, leer los votos | Credenciales fuera del repositorio (perfil de AWS / variables de entorno), sin secretos en el código, mínimo privilegio en los roles de runtime |
| Atacante externo | SSH a la EC2 | Tomar la VM | El SG solo admite `22/tcp` desde `190.68.203.61/32`; la instancia se deja apagada |
| Terceros en la cadena de suministro | Dependencias de Python | Código malicioso en las Lambdas | **Cero dependencias** en runtime: las Lambdas solo usan `boto3` (incluido en el runtime de AWS). El `pip install` es solo para desarrollo |

### Lo que este modelo NO cubre

- Ataques de denegación de servicio a gran escala (no hay WAF, ni shield
  advanced, ni rate limiting por IP).
- Abuso de la API por un actor que ya tiene la IP del administrador.
- Compromiso de la cuenta AWS: con `AdministratorAccess` el radio de acción es
  toda la cuenta, no solo este proyecto.

---

## 3. Controles implementados

### 3.1 IAM de mínimo privilegio (4 roles)

| Rol | Permisos | Lo que **no** puede hacer |
|---|---|---|
| `academia-olimpo-lambda-role` | `logs:CreateLogStream/PutLogEvents` en `/aws/lambda/academia-olimpo-api:*` · `dynamodb:PutItem/GetItem/Scan/Query/UpdateItem/DeleteItem` **solo** en `academia-olimpo-votos` · `dynamodb:GetItem/Scan/Query` **solo** en `academia-olimpo-catalogo` · `cloudwatch:PutMetricData` con condición `cloudwatch:namespace = EncuestaCloud` | No puede escribir en el catálogo, ni tocar el bucket, ni crear recursos, ni publicar métricas en otros namespaces |
| `academia-olimpo-catalogo-role` | logs propios · `s3:GetObject` **solo** en `academia-olimpo-frontend/subidas/*` · `dynamodb:PutItem/UpdateItem` **solo** en `academia-olimpo-catalogo` | No puede leer el frontend, ni la tabla de votos, ni otros prefijos del bucket |
| `academia-olimpo-ec2-role` | **solo** logs en `/aws/academia/ec2-pruebas` | No accede a DynamoDB, ni a S3, ni a Secrets Manager, ni a la API |
| `academia-olimpo-oac-role` | `s3:GetObject` en `academia-olimpo-frontend/*`; la *trust policy* exige `aws:SourceAccount = 914800441079` | No puede escribir en el bucket |

Verificación:

```bash
aws iam list-roles --query 'Roles[?contains(RoleName,`academia-olimpo`)].RoleName' --output text
aws iam get-role-policy --role-name academia-olimpo-lambda-role --policy-name AccesoApiEncuesta \
  --query 'PolicyDocument' --output json
```

La única llamada con `Resource: "*"` es `cloudwatch:PutMetricData`, y lleva la
condición `cloudwatch:namespace = EncuestaCloud`.

### 3.2 Bucket privado + Origin Access Control

```bash
aws s3api get-public-access-block --bucket academia-olimpo-frontend --query 'PublicAccessBlockConfiguration' --output json
aws s3api get-bucket-policy --bucket academia-olimpo-frontend --query 'Policy' --output text
```

| Bandera | Valor |
|---|---|
| `BlockPublicAcls` | `true` |
| `IgnorePublicAcls` | `true` |
| `BlockPublicPolicy` | `true` |
| `RestrictPublicBuckets` | `true` |

El bucket **no** es accesible por `https://academia-olimpo-frontend.s3.us-east-1.amazonaws.com/index.html`
(responde `403`). El acceso real es CloudFront → S3 con OAC
(`E3T8HDFGD4OJ3W`) y una política que solo permite `s3:GetObject` al servicio de
CloudFront y solo para esa distribución:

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

Además: versionado habilitado (se puede restaurar la versión anterior del
frontend) y cifrado en reposo SSE-S3.

### 3.3 HTTPS en el edge

- CloudFront con `ViewerProtocolPolicy: redirect-to-https`: cualquier petición
  por HTTP se responde con una redirección 301 a HTTPS.
- `MinimumProtocolVersion: TLSv1.2_2021` en el certificado ACM del dominio
  propio (cuando se emita, ver `../07-aws/despliegue.md` §8).
- La API Gateway también sirve solo por HTTPS (`https://…execute-api…`).
- La CSP del frontend fija `default-src 'self'`, sin CDN ni recursos externos.

### 3.4 CORS restringido

Configurado en el API Gateway (no en el código), con condición de origen:

```bash
aws apigatewayv2 get-api --api-id xhkf9qyfo7 --query 'CorsConfiguration' --output json
```

| Propiedad | Valor |
|---|---|
| `AllowOrigins` | `https://app.academia-olimpo.app` · `http://localhost:8000` · `http://localhost:8099` |
| `AllowMethods` | `GET`, `POST`, `OPTIONS` |
| `AllowHeaders` | `content-type`, `authorization` |
| `MaxAge` | `3600` |

Los dos orígenes `localhost` son **solo para desarrollo** y se pueden quitar
cuando la aplicación se use únicamente desde el dominio propio.

El bucket tiene además su propia regla CORS: `AllowedOrigins` =
`https://app.academia-olimpo.app`, `AllowedMethods` = `GET, HEAD`.

### 3.5 Security group de la EC2

```bash
aws ec2 describe-security-groups \
  --filters "Name=group-name,Values=academia-olimpo-sg-bot" \
  --query 'SecurityGroups[0].{Ingress:IpPermissions,Egress:IpPermissionsEgress}' --output json
```

| Regla | Origen | Propósito |
|---|---|---|
| ingress `22/tcp` | `190.68.203.61/32` (una sola IP) | SSH del administrador |
| ingress | — | No hay ningún otro puerto abierto |
| egress `443/tcp` | `0.0.0.0/0` | HTTPS (descargar AWS CLI, llamar a la API) |
| egress `22/tcp` | `190.68.203.61/32` | SSH de vuelta al administrador |
| egress `all` | `0.0.0.0/0` | Salida general (el script de arranque lo deja así por comodidad) |

El SG de la Lambda (`academia-olimpo-sg-lambda`) **no tiene ningún ingress**, y
el de base de datos (`academia-olimpo-sg-db`) está reservado para un RDS
futuro.

Además, la instancia se deja **apagada** (`stopped`) al terminar el
despliegue: mientras está apagada no es accesible ni por SSH.

### 3.6 Sin secretos en el código

- Ningún archivo del repositorio contiene claves, tokens, contraseñas ni
  `access_key`. La configuración de AWS se toma del perfil de credenciales del
  operador (`~/.aws/credentials`), fuera del repositorio.
- Las variables de entorno de las Lambdas solo llevan **nombres de recursos**
  (`TABLA_VOTOS`, `TABLA_CATALOGO`, `CW_NAMESPACE`, `BUCKET_CATALOGOS`), que no
  son secretos.
- El frontend no tiene tokens ni claves embebidos; la única URL que contiene es
  la de API Gateway, que es pública por definición.
- Las Lambdas no usan `AWS_SECRETS_MANAGER` ni `SSM Parameter Store`: no hay
  secretos que gestionar.

### 3.7 Sin datos personales en los logs

Lo que **sí** se registra:

| Componente | Registro |
|---|---|
| Lambda de la API | `request method=POST path=/votos requestId=req-1` · `voto registrado votoId=<32 hex> producto=<texto>` · `voto almacenado votoId=<32 hex>` · `validacion fallida path=/votos motivo=<mensaje de validación>` |
| Lambda de catálogo | `procesando objeto key=subidas/productos.csv` · `catalogo actualizado productos=2 key=...` · `no se pudo leer el objeto key=...` (con *traceback* en el log, nunca en la respuesta) |

Lo que **no** se registra nunca: el `comentario` del voto, la IP del visitante, la
cabecera `Authorization` ni el cuerpo completo de la petición. En el error
interno el detalle se queda en el log y la respuesta al cliente es siempre
`{"error": "Error interno. Intente nuevamente.", "status": 500}`.

El `producto` sí aparece en el log: es un texto libre elegido por el votante y,
en el uso previsto de la encuesta, el nombre de un producto, no un dato
personal identificable. Si el caso de uso cambiara, conviene dejar de loguearlo.

### 3.8 CSP en el frontend

`frontend/index.html` declara, en la cabecera:

```html
<meta http-equiv="Content-Security-Policy"
      content="default-src 'self'; script-src 'self'; style-src 'self';
               img-src 'self' data:; font-src 'self';
               connect-src 'self' https://*.execute-api.us-east-1.amazonaws.com;
               object-src 'none'; base-uri 'none'; form-action 'self'" />
```

| Directiva | Efecto |
|---|---|
| `default-src 'self'` | Nada se carga de terceros por defecto |
| `script-src 'self'` | **Sin scripts en línea** (por eso los scripts van en archivos aparte y el CSS también) |
| `style-src 'self'` | Sin estilos en línea ni CDNs de frameworks |
| `connect-src 'self' https://*.execute-api.us-east-1.amazonaws.com` | El navegador solo puede llamar a la API |
| `object-src 'none'` · `base-uri 'none'` · `form-action 'self'` | Sin `<object>`, sin `<base>` inyectado, sin envío de formularios a terceros |

Complementos en el código del frontend:

- El contenido del servidor se inserta **solo** con `textContent`, nunca con
  `innerHTML` (evita XSSDOM).
- No hay CDN ni framework: todo es local y auditable.

> `frame-ancestors` no está en la política porque el navegador descarta esa
> directiva cuando la CSP llega por `<meta>`; para impedir el *framing* hay que
> enviar la cabecera en la respuesta de CloudFront (`ResponseHeadersPolicy`).

### 3.9 `sessionStorage` y no `localStorage`

El cliente HTTP (`frontend/js/api.js`) guarda la sesión **solo** en
`sessionStorage`:

| Clave | Contenido | Vida |
|---|---|---|
| `encuesta-productos.token` | Token de sesión | Se borra al cerrar la pestaña |
| `encuesta-productos.usuario` | Nombre de usuario | Se borra al cerrar la pestaña |

`localStorage` **no se usa**: el token no sobrevive al cierre del navegador ni
queda en disco de forma persistente. Además las peticiones se hacen con
`credentials: "omit"` (sin cookies) y `cache: "no-store"`.

---

## 4. Limitaciones conocidas (y honestas)

Estas limitaciones **no** están resueltas y se documentan a propósito.

### 4.1 La API es pública: no hay autenticación de usuarios

**Qué pasa.** Las 5 rutas de `academia-olimpo-http-api` son públicas: cualquiera
con la URL puede leer el catálogo, leer los votos, leer el ranking y registrar
votos. No hay token, ni API key, ni Cognito, ni login en el backend.

**Por qué.** El caso de uso es una encuesta anónima: el requisito del PDF es
recoger la valoración de un producto, no autenticar a una persona. Pedirle a un
visitante que se registre para opinar destruiría la tasa de participación, y el
backend no guarda datos personales (ver §5), así que no hay información que
proteger de forma individual.

**Consecuencias asumidas.**

| Consecuencia | Mitigación actual | Recomendación si hiciera falta |
|---|---|---|
| Un tercero puede enviar votos sin identidad | Métrica `VotosFallidos` y alarma `VotosFallidos` (>20 rechazos en 5 min) | AWS WAF con regla de *rate limiting* por IP |
| Un tercero puede automatizar votos válidos | Ninguna: hoy `POST /votos` no tiene límite por origen | AWS WAF (`rate-based` rule) o un *token* de sesión de un solo uso emitido por el frontend |
| Cualquiera puede leer todos los votos | Los votos son anónimos y públicos por diseño (no hay PII) | Si en el futuro el voto fuera privado, habría que añadir autenticación y DynamoDB Streams |
| La API se puede usar como servicio público | Throttling a nivel de cuenta de API Gateway | Cuota por cuenta (`aws apigatewayv2 update-api --default-route-settings`) |

### 4.2 El antiabuso está planteado, pero no implementado

El diseño contempla WAF + *rate limiting* como control de antiabuso (el
frontend ya normaliza la respuesta `429` a un mensaje "has hecho demasiadas
solicitudes"), pero **no hay ni un AWS WAF ni una regla de cuota por IP
creados en la cuenta**. Lo único que hoy limita el abuso es:

- el *throttling* por defecto de API Gateway a nivel de cuenta (decenas de
  peticiones por segundo), y
- el coste: cada voto escribe en DynamoDB, así que el abuso se paga.

Si el proyecto se expone a internet de forma permanente, el orden de trabajo
recomendado es:

```bash
# 1. Crear la Web ACL y asociarla a la etapa de API Gateway
aws wafv2 create-web-acl --region us-east-1 --name academia-olimpo-waf \
  --scope REGIONAL --default-action "Allow" \
  --visibility-config "SampledRequestsEnabled=true,CloudWatchMetricsEnabled=true,MetricName=academia-olimpo-waf"

# 2. Regla de rate limiting por IP (ejemplo: 20 votos por minuto)
aws wafv2 create-rate-based-rule --region us-east-1 \
  --name LimiteDeVotos --web-acl-arn <ARN_DE_LA_WEB_ACL> \
  --limit 20 --evaluation-window-sec 60 \
  --statement "RateBasedStatement" \
  --action-config "Block" \
  --visibility-config "SampledRequestsEnabled=true,CloudWatchMetricsEnabled=true,MetricName=LimiteDeVotos"
```

### 4.3 El diálogo de sesión del frontend no tiene backend

`frontend/js/app.js` incluye un diálogo "Iniciar sesión" que llama a
`POST /auth` (cliente `iniciarSesion` de `frontend/js/api.js`). **Esa ruta no
existe en el backend**: la API actual responde `404` y el frontend informa
"Ese recurso no existe en el servicio". El estado por defecto de la interfaz es
"Participación anónima", que es el modo operativo. El código de sesión está
preparado (token en `sessionStorage`, reintento único tras un `401`) para cuando
se añada autenticación.

### 4.4 Otras limitaciones

| Limitación | Detalle |
|---|---|
| El bucket de los CSV es el mismo que sirve el frontend | El prefijo `subidas/` no está separado del sitio; un CSV subido queda accesible por CloudFront (`GET /subidas/productos.csv`). Hoy no contiene datos sensibles; si los hubiera, el CSV debe ir a otro bucket |
| El `comentario` es texto libre y se muestra en el frontend | Puede contener datos personales si el votante escribe de más. No se filtra ni se sanitiza el texto en el servidor |
| `GET /votos` y `GET /resultados` leen con `Scan` | Con volúmenes grandes el costo y la latencia crecen; no hay paginación por cursor |
| El usuario de AWS tiene `AdministratorAccess` | Todo el proyecto se apoya en una sola credencial muy privilegiada. Lo correcto sería un rol por persona y políticas de despliegue acotadas |
| La IP del administrador está fijada en el código | `190.68.203.61/32` está en `common.sh` y en el SG: si cambia la IP de salida, hay que actualizar el SG |
| El dominio `academia-olimpo.app` no está registrado | El certificado ACM sigue `PENDING_VALIDATION` y el alias propio no se activa (ver `../07-aws/despliegue.md` §8) |
| El topic SNS de alarmas no tiene suscriptores | Las alarmas se ven en la consola, pero no llega ningún correo |

---

## 5. Cumplimiento de la Ley 1581 de 2012 (datos personales en Colombia)

### 5.1 Qué se almacena

| Campo | Tipo | ¿Dato personal? | Justificación |
|---|---|---|---|
| `votoId` | UUID aleatorio de 32 caracteres (hex) | No | Identificador técnico generado por el servidor, sin relación con ninguna persona |
| `producto` | Texto (2–80 caracteres) | No | Es el nombre de un producto, no un dato de una persona |
| `puntaje` | Entero 1–5 | No | Valoración numérica |
| `comentario` | Texto opcional (≤300 caracteres) | **Potencialmente sí** | Es texto libre: una persona *podría* escribir su nombre, su correo o su teléfono. El sistema no lo comprueba ni lo registra |
| `fecha` | Marca de tiempo ISO-8601 UTC | No en sí misma | Momento de la votacion; sin identificador de persona no es un dato personal identificable |

**No se almacenan** nombre, correo, teléfono, documento de identidad, dirección IP
ni ningún otro identificador directo o indirecto de la persona que vota. No hay
tablas de usuarios, ni cookies, ni tokens emitidos por el backend.

### 5.2 Consecuencias

| Obligación de la Ley 1581 | Estado en el proyecto |
|---|---|
| Aviso de privacidad y consentimiento | **No aplica al dato almacenado**: el backend no trata ningun dato personal. Pero el `comentario` es texto libre: el frontend debe avisar al votante de que no escriba datos personales. Esa advertencia debe estar visible en el formulario |
| finalidad | La finalidad es la agregación de resultados de la encuesta; el único uso es la agregación por producto |
| Seguridad del dato | Cifrado en reposo en DynamoDB (AWS), tránsito por HTTPS, bucket privado, acceso por IAM mínimo privilegio, logs sin datos personales |
| Conservación | Los logs se conservan 14 días. Los votos en DynamoDB se conservan **indefinidamente**: no hay política de caducidad implementada. Para una encuesta académica basta con borrar la tabla al cerrar el proyecto |
| Derechos del titular | **No aplican** mientras no haya datos personales identificables. Si un votante escribe datos personales en el `comentario`, el ejercicio de esos derechos se hace borrando ese comentario (el voto no se puede identificar, así que no hay forma de corregirlo de forma selectiva) |
| Transferencias a terceros | Ninguna: no se integran herramientas de analítica, publicidad ni terceros. El único proveedor es AWS (encargado) |
| Encargado (tratamiento de datos personales) | El proyecto no es una empresa de datos: es un ejercicio académico |

### 5.3 Qué pasaría si se añadiera un campo de nombre o correo

Si en el futuro se añadiera al voto un `nombre`, un `correo` o cualquier otro
identificador, el proyecto dejaria de tratar datos personales y aplicarian las obligaciones
que hoy no estan cubiertas:

1. **Aviso de privacidad** visible en el formulario, con la finalidad, la base
   jurídica (consentimiento) y los derechos.
2. **Consentimiento explícito** y checkbox no marcado por defecto, con
   justificación de la finalidad.
3. **Registro de la base de datos de datos personales**: quién es el responsable
   y el encargado (la universidad), dónde se guardan los datos (región de AWS,
   cuenta) y durante cuánto tiempo.
4. **Política de retención y supresión** implementada de verdad: por ejemplo,
   borrar los votos con `nombre` al cerrar la encuesta.
5. **Derechos de los titulares**: acceso, rectificación, supresión y
   oposición, con un canal de contacto y un plazo de respuesta
   razonable.
6. **Cifrado en tránsito y en reposo** (ya está) y control de acceso más
   estricto: con autenticación real, solo lectura agregada para el público y
   acceso individual únicamente a un rol autorizado.
7. **Registro de auditoría** de acceso a los datos (CloudTrail ya graba las
   llamadas a la API).
8. **Seguridad del dato**: los datos no deben salir de la región ni pasar por
   herramientas de terceros.
9. **Derecho de supresión**: capacidad de borrar los datos de un titular
   concreto, lo que exige poder identificar el voto → una tabla de relación
   voter-voto, que es justo lo que hoy no existe.

> Nota: el texto anterior es una guía técnica de proyecto, no una asesoría
> jurídica. Para un tratamiento real de datos personales hay que contar con la
> asesoría jurídica de la universidad y con la política de tratamiento de datos
> personales de la UdeA.

---

## 6. Lista de comprobación de seguridad

| Control | Cómo se comprueba | Estado (28/11/2026) |
|---|---|---|
| Bucket con acceso público bloqueado | `aws s3api get-public-access-block --bucket academia-olimpo-frontend` | Correcto (4 banderas en `true`) |
| Bucket no accesible directamente | `curl -I https://academia-olimpo-frontend.s3.us-east-1.amazonaws.com/index.html` | `403` |
| Roles IAM con mínimo privilegio | `aws iam get-role-policy --role-name ... --query 'PolicyDocument'` | Correcto (permisos por ARN) |
| CORS restringido a los orígenes propios | `aws apigatewayv2 get-api --api-id xhkf9qyfo7 --query 'CorsConfiguration'` | Correcto |
| HTTPS obligatorio en el edge | `aws cloudfront get-distribution --id EOQV8TMHG9KP3 --query 'Distribution.DistributionConfig.DefaultCacheBehavior.ViewerProtocolPolicy'` | `redirect-to-https` |
| SSH restringido a la IP del admin | `aws ec2 describe-security-groups --filters Name=group-name,Values=academia-olimpo-sg-bot` | Correcto (`190.68.203.61/32`) |
| Sin secretos en el repositorio | `grep -rniE "aws_secret_access_key\|password\|api[_-]?key" --include='*' .` (sin `.venv`) | Sin coincidencias |
| Logs sin datos personales | `aws logs tail /aws/lambda/academia-olimpo-api --since 30m` | Correcto: no hay comentarios ni IPs |
| CSP en el frontend | `grep -n "Content-Security-Policy" frontend/index.html` | Correcto |
| Sesión en `sessionStorage`, no en `localStorage` | `grep -rn "localStorage" frontend/` | Solo aparece en comentarios que explican que **no** se usa |
| VM apagada | `aws ec2 describe-instances --instance-ids i-0e7aaac6695fb936f --query 'Reservations[].Instances[].State.Name'` | `stopped` |
| Rotación de logs | `aws logs describe-log-groups --query 'logGroups[?contains(logGroupName,`academia-olimpo`)].retentionInDays'` | 14 días |
| WAF / rate limiting | `aws wafv2 list-web-acls` | **No implementado** (ver §4.2) |
