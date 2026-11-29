# Encuesta de Productos — documento técnico

**Proyecto final · Cloud Computing 2026-II · Universidad de Antioquia**

Este documento explica qué construimos, cómo quedó montado en AWS, por qué
elegimos cada servicio y qué aprendimos. Está pensado para que se entienda sin
conocer AWS: cada decisión se explica en palabras.

---

## 1. Qué hace la aplicación

### Enlaces del proyecto

| Qué es | Dirección |
|---|---|
| Sitio web (frontend en CloudFront) | <https://dhceilu1rskq3.cloudfront.net> |
| API (API Gateway HTTP API) | <https://xhkf9qyfo7.execute-api.us-east-1.amazonaws.com> |
| Repositorio en GitHub | <https://github.com/Mista299/encuesta-productos> |


Es una web sencilla para puntuar productos. Un visitante entra al sitio, elige
un producto, da una nota del 1 al 5, opcionalmente escribe un comentario y
envía el voto. El sistema guarda el voto, lo devuelve confirmado y muestra en
vivo el ranking de los productos mejor puntuados.

Hay dos cosas más que el enunciado pedía y que también va incluido:

- **Un catálogo que se carga desde un archivo.** El administrador sube un CSV de
  productos al bucket de S3 y, sin tocar nada más, el catálogo de la web se
  actualiza. Esto demuestra la Lambda que se dispara con un evento de
  almacenamiento.
- **Un panel de observabilidad.** El tablero de CloudWatch muestra cuántas
  peticiones llegan, cuánto tardan, cuántos votos se registran y si algo falla.

### Los datos que se guardan

Cada voto tiene cinco datos: un identificador, el producto, la nota, el
comentario y la fecha. **No se pide nombre, correo ni teléfono**, así que no
se guarda ningún dato personal. Esto es una decisión consciente: la Ley 1581
de 2012 obliga a tratar con especial cuidado los datos de menores de edad y
evitarlos es la forma más sencilla de cumplir.

---

## 2. Cómo está montado

El diagrama completo está en `../02-arquitectura/diagrama-arquitectura.drawio` (y en PNG).
El flujo de datos paso a paso está en `../02-arquitectura/diagrama-flujo-datos.drawio`.

### El camino de un voto

```text
Navegador                    ¿Dónde vive cada pieza?
─────────────────────────────────────────────────────────────────────────
1. Pide la página   ──▶  CloudFront ──▶ S3 (bucket privado)
2. Manda el voto    ──▶  API Gateway ──▶ Lambda ──▶ DynamoDB
3. Recibe la        ◀──  API Gateway ◀── Lambda ◀── DynamoDB
   confirmación
```

Paso a paso:

1. El visitante abre `https://dhceilu1rskq3.cloudfront.net`. CloudFront le
   entrega el HTML, el CSS y el JavaScript desde el bucket de S3.
2. Llena el formulario y presiona **Enviar voto**. El navegador manda un
   `POST /votos` a API Gateway.
3. API Gateway es la puerta de entrada pública: valida el origen de la petición
   y le pasa el trabajo a la función Lambda.
4. Lambda revisa que los datos estén completos y con notas del 1 al 5. Si algo
   está mal, responde con un mensaje claro; si todo está bien, escribe el voto
   en DynamoDB y publica una métrica.
5. DynamoDB guarda el voto y Lambda responde `201` con el identificador del
   voto recién creado.
6. La web muestra la confirmación y, al abrir la pestaña de resultados, pide el
   ranking, que Lambda calcula y devuelve ya ordenado.

### El camino del catálogo

```text
Administrador sube  s3://academia-olimpo-frontend/subidas/productos.csv
                          │
                          ▼  aviso de "se creó un objeto nuevo"
                  Lambda de catálogo
                          │
                          ▼  lee el CSV y guarda cada producto
                    DynamoDB (catálogo)
                          │
                          ▼  la web lee el catálogo y arma la lista
```

### La red

Creamos una VPC propia (`academia-olimpo-vpc`, `10.20.0.0/16`) con:

- Una **subred pública** (`10.20.0.0/24`) donde vive la máquina virtual de
  pruebas.
- Dos **subredes privadas** (`10.20.1.0/24` y `10.20.2.0/24`) reservadas para
  recursos privados futuros. Hoy no alojan nada porque el proyecto no usa
  bases de datos gestionadas.
- La zona de **Route 53** `encuesta-cloud.app`, con un registro alias que
  apunta a la distribución de CloudFront. El certificado HTTPS lo aporta
  CloudFront, así que no hace falta registrar el dominio en un registrador.

**No creamos NAT Gateway ni RDS**, y esa es una de las decisiones de ahorro más
importantes del proyecto (ver la sección 5).

---

## 3. Servicios usados y por qué

| Servicio | Para qué | Por qué este y no otro |
|---|---|---|
| **S3** | Guardar el HTML, el CSS y el JavaScript del sitio | Es el almacenamiento más barato y simple que hay, y no se paga por tener el archivo "guardado": se paga por las descargas. El bucket es **privado**: nadie puede leerlo salvo CloudFront. |
| **CloudFront** | Servir el sitio y darle HTTPS | Es la red de distribución de AWS: el contenido se guarda cerca del visitante (abre rápido), el HTTPS viene con el certificado incluido y **no cuesta nada** dentro del free tier. También hace que el bucket pueda seguir privado. |
| **API Gateway (HTTP API)** | La puerta de entrada pública de la API | Convierte una petición HTTP en una invocación de Lambda. Elegimos la versión **HTTP API** y no la REST API porque la REST cobra 4,50 USD por millón de peticiones y la HTTP API es gratis hasta el primer millón al mes. |
| **Lambda** | El backend que valida, guarda y responde | Se paga solo por el tiempo que se usa. Es la forma más barata de tener un backend: sin servidores que mantener encendidos y sin pagar por horas en los meses en que nadie usa la app. Además, el código es un ZIP de 8 KB sin dependencias, así que arranca en menos de un segundo. |
| **DynamoDB** | Guardar los votos y el catálogo | Es una base de datos "sin servidor": no hay máquina que administrar y se cobra por petición hecha, no por capacidad reservada. Como el volumen es bajo, el costo real es de centavos. Dos tablas: una de votos y otra de catálogo. |
| **VPC + subredes + grupos de seguridad** | La red privada del proyecto | Es la base de la seguridad de AWS: define qué se habla con qué. El grupo de seguridad de la máquina virtual solo deja entrar por SSH (22) desde la IP del administrador y solo deja salir por HTTPS (443). |
| **Route 53** | El dominio del proyecto | Route 53 es el DNS de AWS y cuesta 0,50 USD al mes. La zona `encuesta-cloud.app` tiene un registro alias que apunta a la distribución de CloudFront, que es quien aporta el certificado HTTPS. |
| **CloudWatch** | Logs, métricas, alarmas y tablero | Es el lugar donde se ve qué pasa. Los logs guardan 14 días, hay cinco alarmas que avisan si algo falla y un tablero con cuatro gráficas. Las métricas propias del proyecto cuestan 0,30 USD al mes cada una; las de Lambda las publica AWS gratis. |
| **SNS** | Avisar por correo cuando salta una alarma | Las alarmas sin destino solo se ven en la consola. Con un topic de SNS se puede suscribir el correo y recibir avisos. Cuesta 0,50 USD al mes. |
| **EC2 (t3.micro)** | La máquina virtual de pruebas | El enunciado pide una instancia EC2 o VM. La ours cumple dos papeles: comprobar que la red funciona de verdad y servir de punto de entrada por SSH. Se deja **apagada** porque el enunciado lo permite. |
| **IAM** | Los permisos de cada pieza | Cada rol tiene solo lo que necesita, y no con comodines: la Lambda puede escribir en la tabla de votos y leer las dos, la Lambda del catálogo puede leer únicamente la carpeta `subidas/` del bucket, y la máquina virtual solo puede escribir logs. |

---

## 4. Buenas prácticas aplicadas

### Seguridad

- **El bucket es privado.** Tiene activado el bloqueo de acceso público en sus
  cuatro banderas, versionado (para poder volver a una versión anterior) y
  cifrado en reposo. La única forma de leerlo es a través de CloudFront, y la
  política del bucket está acotada a **esta** distribución.
- **Permisos mínimos.** Los cuatro roles de IAM tienen permisos acotados al
  ARN exacto del recurso. La máquina virtual, por ejemplo, **no puede** leer la
  base de datos ni el bucket: no tiene esos permisos. Eso hace trivialmente
  auditable que nada se salta la API.
- **HTTPS con corrección.** CloudFront redirige todo el HTTP a HTTPS, con
  TLS 1.2 como mínimo, y el bucket solo acepta peticiones que vengan de
  CloudFront.
- **El navegador solo puede llamar a la API desde nuestro sitio.** La
  configuración de CORS de API Gateway acepta únicamente el dominio del
  frontend y los puertos locales de desarrollo. Una página ajena no puede
  usar nuestra API desde el navegador de un visitante.
- **El frontend no se puede inyectar.** El sitio declara una política de
  seguridad de contenido (CSP) estricta: sin scripts en línea, sin estilos en
  línea, sin CDN, sin `eval`. Todo el contenido que llega del servidor se
  inserta con `textContent`, nunca con `innerHTML`, así que un comentario con
  código malicioso se muestra como texto y no se ejecuta.
- **No se guardan datos personales ni se registran en los logs.** El log dice
  el identificador del voto y el producto, nunca el contenido del comentario.
- **La máquina virtual solo se entra desde tu IP.** El grupo de seguridad
  permite el puerto 22 únicamente desde `190.68.203.61/32`.

### Observabilidad

CloudWatch se usa en cinco capas. Las tres primeras las monta el script
`infra/scripts/deploy/07-monitoreo.sh` y las dos siguientes las escribe el
propio código de la aplicación.

**1. Logs estructurados en JSON.** La Lambda registra en JSON con un
`requestId` por petición, así que se puede seguir una petición de punta a
punta. El detalle que importa es el **orden**: los grupos de logs se crean
*antes* que las funciones. Si no existieran, AWS los crea solo y con retención
infinita, que es la forma más fácil de pagar un almacenamiento que no se
controla.

```bash
aws logs create-log-group --log-group-name /aws/lambda/academia-olimpo-api
aws logs put-retention-policy --log-group-name /aws/lambda/academia-olimpo-api \
    --retention-in-days 14
aws lambda create-function ... --logging-config \
    "LogGroup=/aws/lambda/academia-olimpo-api,LogFormat=JSON"
```

**2. Métricas propias con significado de negocio.** Las métricas técnicas de
AWS dicen cuántas invocaciones hubo, pero no saben qué es un voto. Eso lo
sabe el código: la aplicación publica sus propias métricas con
`put_metric_data` en `backend/lambda_api/lib/metricas.py`.

```python
_cloudwatch.put_metric_data(
    Namespace="EncuestaCloud",
    MetricData=[
        {"MetricName": "VotosRegistrados",
         "Dimensions": [{"Name": "Servicio", "Value": "encuesta-api"}],
         "Unit": "Count", "Value": 1},
        {"MetricName": "PuntajeAcumulado", ..., "Value": puntaje},
    ])
```

Se llama en los dos momentos que importan, dentro de `handler.py`: cuando el
voto se guarda bien (`voto_registrado(...)`) y cuando la validación lo
rechaza (`voto_fallido(...)`).

La tercera métrica, `VotosFallidos`, es la más útil de las tres: si de repente
se rechazan veinte votos en cinco minutos, la señal es que el frontend está
mandando mal el JSON o que alguien está probando adruidas. Por eso tiene
alarma propia.

**3. Las métricas nativas.** No hay que hacer nada: Lambda publica
`Invocations`, `Errors`, `Duration` y `Throttles`, y DynamoDB publica
`ConsumedWriteCapacityUnits` y `ConsumedReadCapacityUnits`. No cuestan dinero
y salen en el panel sin escribir una línea.

**4. Cinco alarmas**, todas apuntando a un topic de SNS para que lleguen por
correo:

| Alarma | Métrica | Umbral | Qué avisa |
|---|---|---|---|
| `LambdaErrores` | `AWS/Lambda` · `Errors` | 1 en 5 min | La API está fallando |
| `LambdaThrottles` | `AWS/Lambda` · `Throttles` | 1 en 5 min | La Lambda se está saturando |
| `LambdaLatenciaAlta` | `AWS/Lambda` · `Duration` (p95) | 3 000 ms | La API responde lenta |
| `CatalogoErrores` | `AWS/Lambda` · `Errors` | 1 en 5 min | El catálogo no se está procesando |
| `VotosFallidos` | `EncuestaCloud` · `VotosFallidos` | 20 en 5 min | Datos corruptos o abuso |

**5. Un tablero** (`academia-olimpo-dashboard`) con cuatro gráficas:
invocaciones y errores, duración de la invocación, votos registrados y
fallidos, y consumo de DynamoDB.

**Las alarmas avisan por correo (opcional).** Las cinco alarmas escriben en un
topic de SNS (`academia-olimpo-alarmas`). El topic está creado, de modo que
las alarmas funcionan por completo y su estado se ve en la consola: eso es lo
que el enunciado pide. Suscribirse al topic es un extra para que el aviso
llegue también al correo en vez de tener que abrir la consola; si no se
suscribe, el único efecto es que no llega el correo, y las alarmas siguen
funcionando igual. El comando, por si se quiere:

```bash
aws sns subscribe --region us-east-1 \
    --topic-arn arn:aws:sns:us-east-1:914800441079:academia-olimpo-alarmas \
    --protocol email --notification-endpoint CORREO@ejemplo.com
```

Amazon manda un correo de confirmación que hay que abrir y pulsar *Confirmar*.
Hasta que eso pase, la suscripción queda en `PendingConfirmation` y no llega
ninguna notificación. Con la suscripción activa, cada vez que una alarma pasa
a estado `ALARM` llega el aviso al correo.

**El permiso que cierra el circuito.** La Lambda necesita permiso para
publicar métricas, y está acotado a su propio namespace en vez de a `*`:

```json
{ "Sid": "MetricasPropias",
  "Action": ["cloudwatch:PutMetricData"],
  "Resource": "*",
  "Condition": { "StringEquals": { "cloudwatch:namespace": "EncuestaCloud" } } }
```

Es decir: puede publicar en `EncuestaCloud` y en ningún otro sitio. Si el
código intentara usar otro namespace, la API lo rechazaría.

Los valores que muestra todo esto están en las figuras 9.8 a 9.16, con los
datos leídos de CloudWatch al generar este documento.

### Eficiencia de costos

#### Las decisiones que bajaron el presupuesto

| Decisión | Ahorro |
|---|---|
| No crear NAT Gateway | ~32 USD/mes |
| No crear RDS (el proyecto no lo necesita) | ~25 USD/mes |
| DynamoDB en modo on-demand en vez de capacidad reservada | ~20 USD/mes |
| Lambda, API Gateway, S3 y CloudFront dentro del free tier | ~10 USD/mes |
| Instancia `t3.micro` en vez de `t3.small` | ~7 USD/mes |
| Logs con 14 días de retención en vez de 90 | ~3 USD/mes |
| La máquina apagada la mayor parte del mes | ~7,59 USD/mes |
| **Total** | **~105 USD/mes** |

#### Cómo se calculó el presupuesto, y por qué de dos maneras

El presupuesto se calculó dos veces, a propósito, porque cada forma responde a
una pregunta distinta y una sola no bastaba.

**La primera: el AWS Pricing Calculator** (figura 9.17). Se cargaron los
servicios reales del proyecto en `calculator.aws` con la región US East
(N. Virginia) y devolvió **13,49 USD/mes**. Es la foto que pide el enunciado y
lo que un evaluador quiere ver: el precio de venta de cada servicio de AWS con
la configuración exacta del proyecto.

**La segunda: el script `scripts/costos/estimar-costos.py`.** Hace lo
contrario: consulta la Price List API de AWS (los precios oficiales, leídos por
programa) y aplica los *free tier* mensuales, que son los que de verdad se
facturan. Se vuelve a ejecutar con `python3 scripts/costos/estimar-costos.py` y
deja el resultado en `docs/10-costos/estimacion-costos.md` y `.json`.

#### El detalle que hace la diferencia: los *free tier*

AWS regala una cantidad fija de uso cada mes: un millón de peticiones y
400.000 GB-segundos de Lambda, un millón de peticiones de HTTP API, 1 TB y 10
millones de peticiones de CloudFront, 5 GB y 50.000 peticiones de S3.

**La calculadora no los descuenta** — su propio formulario lo avisa con la frase
*"The calculations below exclude free tier discounts"* — y el script sí. Por eso
las dos cifras no coinciden: la calculadora dice lo que costaría el servicio sin
descuentos, y el script dice lo que se factura de verdad.

#### Las tres cifras y qué significa cada una

| Cifra | Qué es |
|---|---|
| **13,49 USD/mes** | Lo que muestra la calculadora: la máquina virtual encendida y sin *free tiers* |
| **5,90 USD/mes** | Lo mismo, pero con la máquina apagada, que es como queda desplegado |
| **6,20 USD/mes** | El cálculo del script, con los *free tiers* aplicados |

La diferencia entre 5,90 y 6,20 son 30 céntimos: en el formulario de la
calculadora se cargaron 8 GB de almacenamiento en S3 —el valor por defecto de
la casilla— en lugar de los 0,05 GB que ocupa el sitio real, más el redondeo
de cada línea.

#### Los dos métodos se validaron solos

Que coincidieran no fue casualidad, fue la comprobación:

| Servicio | Calculadora | Script |
|---|---:|---:|
| Amazon EC2 (`t3.micro`, On-Demand) | 7,59 | 7,59 |
| Amazon EBS (gp3, 8 GB) | 0,64 | 0,64 |
| Amazon VPC (1 IPv4 pública) | 3,65 | 3,65 |
| Amazon Route 53 (1 zona) | 0,50 | 0,50 |
| Amazon CloudWatch (3 métricas) | 0,90 | 0,91 |

Cinco servicios coinciden al céntimo, cada uno calculado por una ruta
completamente distinta: el formulario de la web de AWS y una consulta a la
API de precios. Eso es lo que da confianza en la cifra: no hay un número
suelto, hay dos cuentas que se confirman.

#### Por qué no una sola forma

- La **calculadora** es lo que el enunciado pide, y su foto demuestra que el
  proyecto se Estimó con la herramienta oficial y no a ojo.
- El **script** es lo que se puede volver a ejecutar, auditar y versionar: si
  AWS cambia un precio, el presupuesto se actualiza con un comando.
- Y al coincidir, **uno valida al otro**. Con una sola fuente, un error de
  dedo pasaría inadvertido.

## 5. Lo que no se hizo, y por qué

Las decisiones que más impacto tienen en el
presupuesto y en el tiempo:

- **Sin NAT Gateway.** Es el Network Address Translation que permite salir a
  internet desde una subred privada. La Lambda necesita salir a internet (para
  hablar con DynamoDB y con AWS) y para eso está en la subred pública, donde
  sale gratis por la puerta de enlace. Un NAT Gateway cuesta unos 32 USD al
  mes solo por existir.
- **Sin RDS.** Podríamos haber usado una base de datos PostgreSQL administrada,
  pero cuesta unos 25 USD al mes y obligaría a administrar máquinas. DynamoDB
  hace lo mismo por centavos. La contra es que si el modelo de datos creciera
  (relaciones entre tablas, consultas complejas) DynamoDB se queda corto y
  habría que migrar.
- **La Lambda fuera de la VPC.** Así no necesita dirección de red propia ni
  grupos de seguridad, y el código queda más simple. Es aceptable aquí porque
  la base de datos es DynamoDB, que se accede por API y no por red privada.
- **La máquina virtual apagada.** El enunciado lo permite expresamente. Cuando
  se necesite, se enciende con un comando.

---

## 6. Limitaciones conocidas

Estas son las cosas que el proyecto no resuelve:

1. **La API es pública y no tiene usuarios.** Cualquiera puede votar. Para una
   encuesta abierta es lo correcto, pero un despliegue real necesitaría
   controlar el abuso (AWS WAF con reglas de tasa, por ejemplo) y,
   posiblemente, pedir un correo o usar un captcha.
2. **No hay backups automáticos de DynamoDB.** Las tablas guardan datos que se
   pueden volver a crear, pero si se perdieran habría que reconstruirlos.
3. **El ranking se calcula leyendo la tabla entera.** Con miles de votos esto
   se vuelve lento; la solución sería un índice o una vista materializada. Con el
   volumen del proyecto no lo hace falta.
4. **Los archivos del catálogo no se borran.** Cada CSV subido se queda en el
   bucket. Conviene subir solo los que interesen o limpiar con una regla de
   ciclo de vida.

---

## 7. Conclusiones y aprendizajes

**Lo que aprendimos**

- *La parte difícil no es desplegar, es el flujo de datos.* El enunciado pide
  que un formulario llegue a un almacenamiento y vuelva la respuesta. Cada
  pieza por separado es fácil; que todas hablen entre sí (la URL de la API
  inyectada en el frontend, el CORS que solo admite nuestro dominio, el
  permiso de S3 para invocar la Lambda, la zona horaria y el tipo de los
  números que devuelve la base de datos) es donde están los errores.
- *Los detalles de CORS y de las rutas importan.* El primer día el sitio
  cargaba pero la lista de productos no aparecía: el navegador bloqueaba la
  petición porque API Gateway no tenía el dominio real de CloudFront entre los
  orígenes permitidos. Un error de una línea, invisible desde la consola.
- *Un bucket de S3 no sirve una página web por sí solo.* Con el bucket público
  se recibe un 403 si no se configura el permiso, y aun así el sitio queda sin
  HTTPS. CloudFront con Origin Access Control resuelve las dos cosas y deja
  el bucket privado, que es como debe quedar.
- *La forma de cobrar depende de decisiones que se toman temprano.* Elegir
  DynamoDB en vez de RDS, no crear NAT Gateway y dejar la máquina apagada
  bajaron el presupuesto de más de cien dólares al mes.
- *La Price List API es una herramienta unterschätz underestimated.* Consultar
  `aws pricing get-products` permite calcular el presupuesto con los precios
  reales en vez de con suposiciones, y deja el cálculo reproducible en el
  repositorio.
- *La observabilidad es lo que convierte un despliegue en un sistema.* Con
  logs, métricas y alarmas, un problema se ve en segundos; sin ellos, hay que
  adivinar.

**Lo que haríamos distinto**

- Probar el CORS **antes** de subir el frontend: una petición de prueba con
  `curl` y la cabecera `Origin` lo habría detectado en un minuto.
- Automatizar el pipeline desde el primer día. El proyecto se desplegó con
  scripts de AWS CLI numerados y verifícables, que son la base sobre la que
  se construiría un CI/CD, pero el trabajo de mantenerlos al día es real.
- Escribir el documento técnico **mientras** se construye, no al final: varios
  de los datos que aparecen aquí (el estado real de cada alarma, los nombres
  exactos) se corrigieron porque los documentos anteriores ya estaban
  desactualizados.

---

## 8. Cómo reproducir el despliegue

Todo el proyecto está en el repositorio, y el despliegue completo son diez
scripts que se ejecutan en orden:

```bash
cd infra/scripts/deploy
bash 01-vpc.sh          # red: VPC, subredes, grupos de seguridad
bash 02-iam.sh          # roles y permisos
bash 03-almacenamiento.sh   # bucket S3 y tablas DynamoDB
bash 04-lambda.sh       # las dos funciones y el disparador de S3
bash 05-api-gateway.sh  # la API y sus rutas
bash 06-edge.sh         # CloudFront, Route 53 y el certificado
bash 07-monitoreo.sh    # logs, alarmas y tablero
bash 08-ec2.sh          # la máquina virtual de pruebas
bash 09-frontend.sh     # subir el sitio e invalidar la caché
bash 10-verificacion.sh # comprobar que todo responde
```

La guía completa, con el detalle de cada paso, está en `../07-aws/despliegue.md`.
