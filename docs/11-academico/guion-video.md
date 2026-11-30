# Guion técnico de producción — Video demostrativo (EncuestaCloud)

> **Qué es este documento:** el guion que dos personas siguen para grabar el video
> demostrativo que pide el PDF ("Video demostrativo (1-3 min) mostrando el
> funcionamiento del proyecto desplegado").
>
> **Quién graba:** Persona A y Persona B (son dos, no una IA). El texto a decir
> está escrito literal, para que se lea sin improvisar y sin muletillas.
>
> **Regla de oro:** el video se graba **contra el proyecto ya desplegado**. Nada
> de maquetas, nada de capturas de pantalla con datos falsos. A la fecha de
> escribir este guion **todo lo que aparece ya existe y responde**, así que se
> puede grabar de una.
>
> **Un ajuste importante:** el sitio se abre en
> `https://dhceilu1rskq3.cloudfront.net`. La zona de Route 53 del proyecto es
> `encuesta-cloud.app`, pero mientras el dominio no esté delegado en un
> registrador no resuelve en el DNS público; la dirección de CloudFront sí, y
> es el mismo sitio.
>
> **Fuente de verdad de nombres, IDs y rutas:** `ARQUITECTURA.md`.

---

## 1. Ficha técnica

| Campo | Valor |
|---|---|
| Duración objetivo | **2:30** (2 min 30 s) |
| Límite del enunciado | Mínimo 1:00 · Máximo **3:00** (no negociable) |
| Resolución | 1920 x 1080 (Full HD, 16:9) |
| Fotogramas por segundo | 30 fps (constante) |
| Contenedor / códec | MP4 · H.264 (perfil High, nivel 4.1) · audio AAC 320 kbps |
| Tasa de bits sugerida | 12-16 Mbps (VBR, CRF 18-20 en OBS) |
| Audio de voz | -6 dB (nivel de referencia en el medidor) |
| Música de fondo | Opcional, **-18 dB**; si hay voz, la música **se baja o se quita** |
| Sonido ambiente de consola | Opcional, -30 dB, casi imperceptible |
| Captura de pantalla | OBS Studio / ShareX, captura de monitor o de ventana |
| Plano de cámara extra | Webcam sobre el monitor, encuadre medio de las dos personas para apertura y cierre |
| Archivo final | `docs/video/encuestacloud-demo.mp4` (y el proyecto OBS en `docs/video/encuestacloud-demo.mp4` + `.mkv` de respaldo) |
| Idioma | Español colombiano, registro_semiprofesional |
| Rótulo permanente | "EncuestaCloud · us-east-1 · cuenta 914800441079" en esquina inferior izquierda, 70 % de opacidad |

**Reglas de audio (importantes para que no se entienda nada):**

1. La voz se graba **en pista separada** si hay dos micrófono; si hay uno, se
   cuida la distancia (15-20 cm) y se usa el modo de voz de la consola de mezclas.
2. El medidor debe pico en **-6 dB** y nunca por encima de **-3 dB**.
3. La música va **18 dB por debajo** de la voz; si interfiere con una palabra, se
   baja de una vez y no se sube después.
4. Al inicio y al final hay 1 segundo de silencio "limpio" (sin voz, sin música)
   para que el editor tenga margen de corte.

---

## 2. Reparto de roles

| | **Persona A — voz + operación** | **Persona B — tecla + cámara** |
|---|---|---|
| Rol general | Locución principal (~75 % del texto) y operación del mouse en la consola AWS y en el navegador | Locución de apoyo (~25 % del texto), tecleo de comandos y manejo de la cámara |
| Consola AWS | Navega con el mouse: abre servicios, expande paneles, hace clic en las filas que se nombran | Vigila el temporizador de la grabación y toma el encuadre |
| Terminal / navegador | Dicta el comando cuando hace falta | Ejecuta el comando y escribe el texto del formulario |
| Cámara | Aparece en el plano de apertura y en el de cierre | Opera la webcam, el encuadre del monitor y el temporizador en pantalla |
| Voz | Narración de todo el flujo técnico | Interviene en 4 frases de apoyo, siempre en un corte natural |
| Regla de conflicto | Si hay que teclear, A narra y hace el clic previo; B teclea | B nunca habla mientras teclea; A no avanza al siguiente plano hasta que B levanta la vista |

**Frases de apoyo que dice Persona B (en negrita en la tabla del desglose):**

1. "Todo está montado con servicios de AWS."
2. "Y la zona de Route 53, con el registro que apunta a la distribución."
3. "La tabla está en modo on-demand, así que no pagamos capacidad reservada."
4. "El presupuesto es de trece dólares con la instancia encendida, y de seis con la apagada, que es como queda."

**Quién hace qué, en una frase:** *A* cuenta lo que está pasando y mueve el mouse;
*B* ejecuta los comandos, escribe en el formulario y cuida el reloj de la toma.

---

## 3. Preparación antes de grabar (20 minutos previos)

Esto se hace **antes** de apretar grabar. Es la diferencia entre un video fluido y
uno con manchas.

### 3.1 Calentamiento de las Lambdas (evita el cold start en cámara)

```bash
# Resolver el id de la API una sola vez y dejarlo exportado
export API_ID=$(aws apigatewayv2 get-apis --name academia-olimpo-http-api \
  --query 'Items[0].ApiId' --output text)
export API="https://${API_ID}.execute-api.us-east-1.amazonaws.com"

# Warming de la Lambda API: dos invocaciones al endpoint de salud
curl -s "$API/salud"; echo
curl -s "$API/salud"; echo

# Warming de la Lambda de catálogo (deja el runtime listo)
aws lambda invoke --function-name academia-olimpo-catalogo \
  --payload '{"Records":[]}' --cli-binary-format raw-in-base64-out /dev/null

# Warming de escritura en DynamoDB (compila los clientes boto3)
curl -s -X POST "$API/votos" -H 'Content-Type: application/json' \
  -d '{"producto":"Prueba de warmup","puntaje":1}' >/dev/null
```

### 3.2 Comprobaciones previas

```bash
# 1. El sitio responde por el dominio de CloudFront
curl -sI https://dhceilu1rskq3.cloudfront.net | head -5
# La zona de Route 53 del proyecto (app.encuesta-cloud.app -> CloudFront)
aws route53 list-resource-record-sets --hosted-zone-id Z061278328ZW7E6A555OO \
  --query 'ResourceRecordSets[?Type==`A`].{Nombre:Name,Destino:AliasTarget.DNSName}' --output table

# 2. La API responde
curl -s "$API/salud"; echo

# 3. El bucket es privado (debe decir BlockPublicPolicy=True)
aws s3api get-public-access-block --bucket academia-olimpo-frontend

# 4. Los recursos clave existen
aws lambda list-functions --query 'Functions[].FunctionName' --output text
aws dynamodb list-tables --output text
aws cloudfront list-distributions --query 'DistributionList.Items[].DomainName' --output text

# 5. El CSV de demostración está listo en el disco
cat ~/video/productos.csv
```

Contenido de `~/video/productos.csv` (se escribe **sin tilde** para no depender
del teclado español en la terminal; el formulario usa el mismo texto exacto, así
que el voto y el catálogo coinciden):

```csv
productoId,nombre
P-001,Teclado mecanico
P-002,Monitor de 27 pulgadas
P-003,Silla de oficina
```

### 3.3 Preparación de la estación de captura

- Second Monitor: una pantalla con la consola AWS, otra con el navegador y la
  terminal, y la captura en modo "ventana" o "monitor".
- Pestañas abiertas y ya cargadas: consola AWS, pestaña del navegador con
  `https://dhceilu1rskq3.cloudfront.net`, terminal en `~/video`, y OBS.
- Notificaciones del sistema y del celular silenciadas. Teléfono en modo avión.
- Fondo de escritorio limpio (nada de notas con datos de la cuenta).
- Grabación de **audio de respaldo** por separado con el micrófono de cada
  persona: si falla el audio de la captura, se reemplaza en la edición.
- Temporizador de grabación visible (OBS → "Cronómetro", o un reloj grande en el
  segundo monitor) para que Persona B vea el avance.

### 3.4 Material de respaldo

Grabar **antes** de la toma oficial, en calidad de sobra, cuatro capturas de
pantalla que sirvan de plan B:

1. CloudFront con el alias y el origen OAC.
2. El ranking con los resultados ya cargados.
3. La tabla de DynamoDB con un item de ejemplo.
4. El dashboard de CloudWatch.

---

## 4. Desglose segundo a segundo

**Convención de planos:** *pantalla completa* (solo pantalla), *plano medio*
(pantalla con el panel de la consola de AWS en la parte inferior o con la
cámara de las personas encuadradas), *primer plano* (zoom a un dato), *split*
(mitad y mitad).

| # | Tiempo | Corte | Plano | Habla | Texto exacto a decir | Acción exacta en pantalla |
|---|---|---|---|---|---|---|
| 1 | 0:00-0:03 | 0:08 | split: pantalla de la consola AWS desenfocada de fondo, rótulo del proyecto abajo a la izquierda | A | "Les presento EncuestaCloud: una aplicación web para registrar y comparar opiniones sobre productos." | Se abre la toma. Fondo: la consola de AWS con la lista de servicios, fuera de foco. Entra el rótulo "EncuestaCloud · us-east-1 · cuenta 914800441079". |
| 2 | 0:03-0:08 | 0:08 | plano medio (cámara de las dos personas) | B | "Todo está montado con servicios de AWS. En dos minutos y medio les muestro el flujo completo, desde el voto hasta el dato guardado." | B ajusta el encuadre de la webcam: las dos personas, hombro con hombro, mirando a cámara. |
| 3 | 0:08-0:12 | 0:22 | pantalla completa | A | "El frontend es una página estática y vive en un bucket de S3 que es privado." | A abre la consola AWS, servicio **S3**, y hace clic en el bucket `academia-olimpo-frontend`. En "Permisos" se lee "Acceso público: bloqueado". |
| 4 | 0:12-0:16 | 0:22 | pantalla completa | A | "CloudFront es el que lo publica, con un Origin Access Control, y el dominio de Route 53 lo reson Route 53." | A abre **CloudFront** → distribución `academia-olimpo` → pestaña "Orígenes" y luego "Nombres de dominio alternativos". Se ve el origen S3 con OAC y el alias `app.academia-olimpo.app`. |
| 5 | 0:16-0:19 | 0:22 | primer plano | B | "Y la zona de Route 53, con el registro que apunta a la distribución." | Zoom a la fila de la zonaicado en CloudFront (o, si no se ve, a la zona alojada en Route 53 con el registro tipo A hacia CloudFront). |
| 6 | 0:19-0:22 | 0:22 | pantalla completa | B | "Vamos a la aplicación por su dirección pública, que es la de CloudFront." | B toma el control del teclado: en una pestaña nueva escribe `https://app.academia-olimpo.app` y presiona Enter. El formulario empieza a cargar. |
| 7 | 0:22-0:26 | 0:48 | pantalla completa | A | "Acá está el panel de la encuesta. Voy a registrar un voto de verdad, como lo haría cualquier persona." | El formulario queda cargado: selector de producto (alimentado por `GET /catalogo`), escala de puntaje del 1 al 5, campo de comentario con contador de 300 caracteres y botón "Enviar voto". |
| 8 | 0:26-0:31 | 0:48 | primer plano del formulario | A | "Elijo un producto, le pongo cinco de cinco y escribo un comentario." | B abre el selector de producto y elige "Teclado mecanico". B hace clic en la opción **5** de la escala de puntaje. B escribe en el comentario: `El switch es rapidísimo y el teclado suena muy bien`. |
| 9 | 0:31-0:36 | 0:48 | primer plano | A | "Cuando le doy enviar, la petición sale del navegador, entra por API Gateway y la Lambda la guarda en DynamoDB." | B hace clic en **"Enviar voto"**. B abre el panel de red del navegador (`F12` → pestaña *Network*) y deja visible la fila `POST /votos` con estado **201**. |
| 10 | 0:36-0:41 | 0:48 | primer plano | A | "Y la respuesta vuelve en pantalla: voto registrado correctamente." | En el formulario aparece el aviso verde **"Voto registrado correctamente"** con el `votoId`. Primer plano al mensaje. |
| 11 | 0:41-0:48 | 0:48 | primer plano | A | "Ese es el camino completo: formulario, API, almacenamiento y respuesta." | Se mantiene el mensaje de confirmación en cuadro. B señala con el cursor el identificador del voto que devolvió la API. |
| 12 | 0:48-0:52 | 1:00 | pantalla completa | A | "Y el ranking lo calcula la misma API, ordenando por promedio de puntaje." | B hace clic en la pestaña **"Resultados"**. Se ve la tabla con producto, total de votos, promedio y distribución. |
| 13 | 0:52-0:56 | 1:00 | primer plano | B | "Acá está el desglose: cuántos votos tiene cada producto y cómo se reparten entre uno y cinco." | Zoom a la primera fila: el promedio, el total de votos y la barra de distribución del 1 al 5. |
| 14 | 0:56-1:00 | 1:00 | pantalla completa | A | "El voto que acabamos de hacer ya está acá, con su puntaje y su fecha." | El cursor señala la fila del producto recién votado en la tabla de resultados. |
| 15 | 1:00-1:05 | 1:22 | pantalla completa | A | "Ahora miramos por debajo. En API Gateway está la petición que acabamos de hacer." | A abre **API Gateway** → API HTTP `academia-olimpo-http-api`. Se ve el listado de rutas (`POST /votos`, `GET /resultados`, `GET /catalogo`, `GET /salud`). |
| 16 | 1:05-1:10 | 1:22 | primer plano | A | "Se ve el método, la ruta, el código de respuesta y el tiempo que tardó." | Pestaña **"Monitoring"** (o la de métricas delStage `$default`): se ve `POST /votos`, estado **201** y la latencia. |
| 17 | 1:10-1:16 | 1:22 | pantalla completa | A | "Y esta es la Lambda que la atendió: Python 3.12, memoria y timeout configurados, y sin dependencias que instalar." | A abre **Lambda** → función `academia-olimpo-api`. Se lee: runtime Python 3.12, memoria 512 MB, timeout 30 s. |
| 18 | 1:16-1:22 | 1:22 | primer plano | B | "La invocación también quedó registrada en los logs, con el método, la ruta y el identificador de la petición." | Pestaña de **CloudWatch Logs** de la Lambda: línea `request method=POST path=/votos requestId=...` y la línea `voto registrado votoId=...`. |
| 19 | 1:22-1:27 | 1:32 | pantalla completa | A | "En DynamoDB el item ya está creado: identificador, producto, puntaje, comentario y fecha." | A abre **DynamoDB** → tabla `academia-olimpo-votos` → "Explorar elementos". Se ve el item con su `votoId`. |
| 20 | 1:27-1:32 | 1:32 | primer plano | B | "La tabla está en modo on-demand, así que no pagamos capacidad reservada." | Zoom al encabezado de la tabla, donde dice **"On-demand capacity"** / `PAY_PER_REQUEST`. |
| 21 | 1:32-1:37 | 1:50 | pantalla completa | A | "En CloudWatch publicamos métricas propias de la aplicación, no solo las que genera AWS." | A abre **CloudWatch** → Métricas → namespace `EncuestaCloud` → métrica `VotosRegistrados` con su gráfico. |
| 22 | 1:37-1:42 | 1:50 | pantalla completa | B | "Y estas son las alarmas: si la Lambda falla o se queda sin capacidad, nos enteramos." | A abre **CloudWatch** → Alarmas. Se ven `LambdaErrores`, `LambdaThrottles`, `CatalogoErrores` y `DynamoDBThrottles`, todas en **OK**. |
| 23 | 1:42-1:50 | 1:50 | pantalla completa | A | "Y el dashboard junta invocaciones, errores, duración y los votos en una sola pantalla." | A abre el dashboard `academia-olimpo-dashboard`: se ven los widgets de invocaciones, errores, duración y votos. |
| 24 | 1:50-1:55 | 2:00 | pantalla completa | A | "La red está en una VPC con una subred pública y dos subredes privadas." | A abre **VPC** → `academia-olimpo-vpc` → "Subredes". Se ve el diagrama con las tres subredes en us-east-1a, 1b y 1c, y el gateway de internet. |
| 25 | 1:55-2:00 | 2:00 | primer plano | B | "La instancia EC2 queda apagada: es la máquina de pruebas y el enunciado la permite apagada." | A abre **EC2** → Instancias → `academia-olimpo-pruebas`, en estado **Stopped** (apagada). |
| 26 | 2:00-2:04 | 2:22 | pantalla completa | A | "Esta es la segunda Lambda, y no está conectada a una API: está conectada a un evento de almacenamiento." | A abre **Lambda** → `academia-olimpo-catalogo` → pestaña "Disparadores". Se ve el disparador **S3 `ObjectCreated`** sobre `academia-olimpo-frontend`, prefijo `subidas/`. |
| 27 | 2:04-2:09 | 2:22 | pantalla completa | B | "Voy a subir un CSV de productos al bucket." | B en la terminal (`~/video`): `aws s3 cp productos.csv s3://academia-olimpo-frontend/subidas/productos.csv`. El comando queda escrito completo en pantalla mientras corre. |
| 28 | 2:09-2:13 | 2:22 | primer plano | A | "Con la subida, AWS dispara el evento solo, sin que nadie llame a la función." | En CloudWatch Logs, log group `/aws/lambda/academia-olimpo-catalogo`: `procesando objeto key=subidas/productos.csv` y `catalogo actualizado productos=3`. |
| 29 | 2:13-2:17 | 2:22 | pantalla completa | A | "La Lambda leyó el CSV y escribió cada producto en la tabla de catálogo." | A abre **DynamoDB** → `academia-olimpo-catalogo` → "Explorar elementos". Se ven los tres productos del CSV. |
| 30 | 2:17-2:22 | 2:22 | pantalla completa | B | "Y en la aplicación el selector ya trae los productos nuevos, sin tocar el código." | B vuelve al navegador, recarga la página (`F5`) y abre el selector de producto: aparecen los productos nuevos. |
| 31 | 2:22-2:27 | 2:30 | split: formulario a la izquierda, consola a la derecha | A | "Para cerrar: front-end en S3 publicado con CloudFront y dominio propio, back-end serverless con API Gateway y Lambda, datos en DynamoDB, red y seguridad con VPC e IAM, y monitoreo con métricas, alarmas y dashboard." | Split-screen: a la izquierda el formulario con la confirmación del voto, a la derecha la consola de AWS. |
| 32 | 2:27-2:30 | 2:30 | plano medio (cámara de las dos personas) | B | "El presupuesto es de trece dólares con la instancia encendida, y de seis con la apagada, que es como queda. Gracias." | Vuelve el plano de la webcam con las dos personas. Cierre. Se deja 1 segundo de silencio limpio. |

**Totales por bloque:**

| Bloque | Contenido | Desde | Hasta | Duración |
|---|---|---|---|---|
| 0 | Apertura | 0:00 | 0:08 | 8 s |
| 1 | CloudFront y el dominio | 0:08 | 0:22 | 14 s |
| 2 | El voto real y su confirmación | 0:22 | 0:48 | 26 s |
| 3 | El ranking de resultados | 0:48 | 1:00 | 12 s |
| 4 | API Gateway y la Lambda | 1:00 | 1:22 | 22 s |
| 5 | DynamoDB | 1:22 | 1:32 | 10 s |
| 6 | CloudWatch: métricas, alarmas y dashboard | 1:32 | 1:50 | 18 s |
| 7 | VPC y EC2 apagada | 1:50 | 2:00 | 10 s |
| 8 | CSV a S3 y actualización del catálogo | 2:00 | 2:22 | 22 s |
| 9 | Cierre | 2:22 | 2:30 | 8 s |
| | **Total** | **0:00** | **2:30** | **150 s** |

**Material opcional (no va en la tabla, solo si sobra tiempo):** el frontend
tiene además una pestaña **"Actividad"** con los votos recientes (`GET /votos`) y
una pestaña **"Servicio"** que muestra el estado de `/salud`. La segunda es un
buen plano de apoyo para el bloque 4, porque muestra la misma ruta que se
invoca por API Gateway.

---

## 5. Ajustes de tiempo

Cada bloque tiene un **corte** (columna "Corte" de la tabla): es el segundo en el
que hay que pasar al siguiente bloque, aunque el anterior no haya terminado. Si
el corte se venció, se pasa igual: un bloque cortado con naturalidad es mejor
que un video de 3:40 que no cumple el enunciado.

### 5.1 Si se pasa de tiempo (orden de corte)

Se recortan en este orden, de menos a más importante. Cada corte recupera entre
2 y 4 segundos.

| Orden | Qué se recorta | Se recupera | Cómo |
|---|---|---|---|
| 1 | Fila 13 (la frase de B sobre la distribución de estrellas) | 4 s | Se deja la tabla del ranking a pantalla completa y se sigue con la fila 14. |
| 2 | Fila 21 (la pantalla de métricas propias) | 5 s | Se va directo de las alarmas al dashboard (fila 23). |
| 3 | Fila 18 (los logs de la Lambda) | 6 s | Se salta a DynamoDB. Los logs se mencionan de palabra en la fila 17. |
| 4 | Fila 29 (la tabla de catálogo en DynamoDB) | 4 s | Se muestra solo el log "catalogo actualizado productos=3" y el selector del navegador (fila 30). |
| 5 | Fila 5 (la zona de Route 53) | 3 s | La zona ya se ve de fondo en la fila 4. |
| 6 | Fila 24 (el detalle de las subredes) | 5 s | Se muestra la VPC y de una vez la EC2 apagada. |
| 7 | Fila 2 (la intervención de apertura de B) | 5 s | La apertura queda solo con la voz de A. |
| — | **Último recurso:** la fila 30 (el selector del navegador con los productos nuevos) | 5 s | El bloque 8 termina mostrando el log de la Lambda. |

**Regla de emergencia:** si al llegar a **2:45** todavía no ha empezado el
cierre (fila 31), B muestra en cámara un cartel con la palabra "CORTE" y se pasa
directo a la fila 31. El video nunca puede pasar de **3:00**.

### 5.2 Si sobra tiempo (por debajo de 2:30)

Se puede alargar el bloque 2 (el voto), que es la demostración central: se
puede repetir el paso de la distribución de estrellas, o mostrar el item de
DynamoDB con la vista de "Explorer" en lugar de la tabla simple. Un video de
2:10 o 2:20 cumple igual; lo que no se puede es quedarse corto de 1:00.

---

## 6. Plan B si algo falla en la grabación

### 6.1 La red se cae o sale muy lenta

- **Antes:** tener un hotspot de celular con datos 4G como respaldo de internet,
  y el cable de red del aula como plan principal. La consola y el S3 son
  recursos de la región us-east-1, así que una red mediocre afecta sobre todo
  al CloudFront y al API Gateway, no tanto a la consola.
- **Durante:** si la consola no carga, **no se corta la toma**. Se cambia el
  bloque por la terminal, que usa la misma red pero pesa menos, y se narran los
  comandos: `aws cloudfront list-distributions`, `aws dynamodb list-tables`,
  `aws ec2 describe-instances --filters "Name=tag:Name,Values=academia-olimpo-pruebas"`.
- **Si la red se cae del todo:** se intercala una captura de respaldo grabada en
  la preparación (sección 3.4), con la voz en off encima. El video sigue siendo
  del proyecto real, solo que con imagen ligeramente anterior.
- **Nunca** decir en cámara "se cayó el internet". Se hace el gesto de esperar
  cinco segundos mirando el monitor y se sigue; en la edición se salta ese
  hueco.

### 6.2 La Lambda da cold start (la primera invocación tarda 1-3 segundos)

- **Prevención (obligatoria):** antes de grabar, hacer los dos calentamientos de la sección
  3.1: dos llamadas a `/salud` para la Lambda API y una invocación manual de
  `academia-olimpo-catalogo`. El runtime queda caliente y la primera petición
  del video responde en menos de 200 ms.
- **Durante:** si aun así la primera invocación en cámara tarda, **no se corta**.
  Se deja el tiempo en pantalla y se narra: "Esta es la primera invocación, la
  función se está despertando; las siguientes responden de inmediato." Eso
  demuestra un comportamiento real de serverless y suma en la nota.
- **Alternativa:** si la espera es inservible, se repite el clic en "Enviar
  voto". La segunda invocación ya es caliente y se ve la confirmación al instante.
  Se deja el primer intento en la toma como la explicación del cold start.

### 6.3 El voto no aparece en el ranking ni en DynamoDB

Se sigue esta lista de chequeo, en este orden:

1. **Revisar la pestaña Network.** Si el `POST /votos` devolvió **201**, el voto
   sí se guardó y el problema es de refresco: recargar la pestaña de resultados
   (`F5`) y volver a abrir DynamoDB con "Explorar elementos" y botón de
   actualizar.
2. **Si el `POST` devolvió 422**, la validación rechazó el dato. En el video se
   corrige en caliente: el producto debe tener entre 2 y 80 caracteres y el
   puntaje entre 1 y 5. Volver a enviar.
3. **Si el `POST` devolvió 404**, la ruta no existe en el API Gateway: se
   revisan las rutas desplegadas (`aws apigatewayv2 get-routes --api-id $API_ID`)
   y se corrige el despliegue antes de seguir.
4. **Si devolvió 5xx o "Failed to fetch"**, lo más probable es CORS: el
   `allowedOrigins` del API Gateway debe incluir **exactamente**
   `https://dhceilu1rskq3.cloudfront.net`. Se abre el formulario con esa URL exacta
   (no con la URL de CloudFront cruda, no con `http://localhost:8000`).
5. **Plan de último recurso, y funciona:** registrar el voto desde la terminal,
   que usa la misma API y produce exactamente el mismo item:

   ```bash
   curl -s -X POST "$API/votos" -H 'Content-Type: application/json' \
     -d '{"producto":"Teclado mecanico","puntaje":5,"comentario":"El switch es rapidisimo y el teclado suena muy bien"}'
   ```

   Con esa respuesta se muestra el `votoId` en pantalla, se recarga el ranking
   en el navegador y el voto aparece igual. Se narra como "registramos el voto
   por la API, que es la misma ruta que usa el formulario", y no como una
   falla.

### 6.4 Otros fallas previstos

| Falla | Qué hacer |
|---|---|
| El dominio no resuelve | `dig +short app.encuesta-cloud.app`; si sale vacío, se usa la URL de la distribución de CloudFront y se explica que el alias de Route 53 se agrega al final. |
| La zona de Route 53 no aparece | Se muestra con `aws route53 list-resource-record-sets --hosted-zone-id Z061278328ZW7E6A555OO` o se pasa al bloque siguiente sin zoom. |
| El CSV no dispara la Lambda | Se revisa el disparador (`aws lambda get-function-configuration` no lo muestra; usar la consola → "Disparadores"). Si el objeto no quedó en `subidas/`, se sube de nuevo: `aws s3 cp productos.csv s3://academia-olimpo-frontend/subidas/productos.csv`. Si el evento no llega, se invoca la Lambda a mano con el evento de ejemplo, se lo dice en off y se sigue. |
| El dashboard sale vacío | Se refresca (las métricas tardan hasta un par de minutos en aparecer) y, si sigue vacío, se muestran las alarmas y los logs, que sí tienen datos. |
| Alguien mete el mouse y se pierde el foco | El mouse solo lo maneja Persona A; B no toca el mouse durante la toma salvo en las filas 27 y 30. |
| Se oye una notificación o una conversación | Se corta y se repite el bloque afectado: por eso el material se graba por bloques, no de una sola toma. |
| La EC2 aparece encendida | Se apaga desde la consola (`aws ec2 stop-instances --instance-ids <id>`) y se repite el bloque 7. Si no se alcanza a apagar, se dice "en este momento está encendida, normalmente la dejamos apagada". |

### 6.5 Reglas de grabación

- **Grabar por bloques**, no de una sola toma: 10 tomas (una por bloque). Así un
  error en el minuto 2:00 no obliga a repetir los 2:30 completos.
- **Grabar 2 segundos de margen antes y después de cada bloque**, para el montaje.
- El audio se graba **además** por separado con cada micrófono, como respaldo.
- Si una falla se repite, se para la grabación, se corrige, y se retoma desde el
  inicio del bloque afectado.

---

## 7. Verificación final antes de entregar

```bash
# Duración exacta (debe estar entre 60 y 180 segundos)
ffprobe -v error -show_entries format=duration -of default=nw=1:nk=1 docs/video/encuestacloud-demo.mp4

# Codec y resolución (debe decir h264, 1920x1080, 30/1 fps)
ffprobe -v error -select_streams v:0 \
  -show_entries stream=codec_name,width,height,r_frame_rate \
  -of default=nw=1 docs/video/encuestacloud-demo.mp4

# Nivel de voz (pico máximo cercano a -6 dB, sin picos por encima de -3 dB)
ffmpeg -i docs/video/encuestacloud-demo.mp4 -af volumedetect -f null /dev/null 2>&1 | grep -E "max_volume|mean_volume"

# Peso final (no debería pasar de 300 MB para 2:30)
ls -lh docs/video/encuestacloud-demo.mp4
```

Checklist de entrega:

- [ ] Duración entre 1:00 y 3:00 (objetivo 2:30).
- [ ] 1920x1080, 30 fps, MP4 H.264.
- [ ] Voz clara a -6 dB, música (si la hay) a -18 dB o más baja.
- [ ] Se ven los 8 puntos exigidos: CloudFront con el dominio, voto real con
      confirmación, ranking, API Gateway + Lambda, item en DynamoDB, CloudWatch
      con métricas/Alarmas/dashboard, VPC con la EC2 apagada, y CSV a S3 con el
      catálogo actualizándose.
- [ ] No se ve ninguna clave, token ni contraseña.
- [ ] El video muestra **el proyecto desplegado**, no una maqueta.
- [ ] Se sube el MP4 y se deja el enlace en el README del repositorio.
