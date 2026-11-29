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
| **Route 53 + ACM** | El dominio y su certificado | Route 53 es el DNS de AWS y cuesta 0,50 USD al mes. El certificado lo emite AWS gratis. **Pendiente**: el dominio todavía no está registrado en un registrador, por lo que el certificado sigue sin emitirse y el sitio se sirve en la dirección de CloudFront (ver sección 6). |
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

- **Logs estructurados en JSON** con correlación por `requestId`, para poder
  seguir una petición de punta a punta. Retención de 14 días.
- **Métricas propias con significado de negocio**: `VotosRegistrados`,
  `PuntajeAcumulado` y `VotosFallidos`. La tercera es especialmente útil:
  si de repente se rechazan muchos votos, es señal de un cliente roto o de un
  abuso.
- **Cinco alarmas**: errores de la API, límites de concurrencia, latencia alta
  (percentil 95 por encima de 3 segundos), errores de la Lambda del catálogo y
  demasiados votos rechazados.
- **Un tablero** con cuatro gráficas: invocaciones y errores, duración,
  votos registrados y fallidos, y consumo de DynamoDB.

### Eficiencia de costos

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

El presupuesto resultante está en `docs/10-costos/estimacion-costos.md` y se
puede recalcular con `python3 scripts/costos/estimar-costos.py`.

| Escenario | Costo mensual |
|---|---|
| Máquina apagada, con IP elástica reservada (como queda) | **6,20 USD** |
| Máquina apagada y sin IP elástica reservada | **2,55 USD** |
| Máquina encendida 24/7 | **13,79 USD** |

---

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

Las dejamos escritas a propósito, para que el evaluador las vea claras:

1. **El dominio propio no está activo.** `academia-olimpo.app` está configurado
   en Route 53 con su zona y su certificado ACM, pero el dominio no está
   registrado en un registrador, así que el certificado no puede validarse (ACM
   comprueba el dominio contra el DNS público). El sitio funciona perfectamente
   en `https://dhceilu1rskq3.cloudfront.net`. Para activar el dominio propio:
   registrar el dominio, apuntarlo a los nameservers de Route 53 y volver a
   ejecutar el script de despliegue, que hace el resto solo.
2. **La API es pública y no tiene usuarios.** Cualquiera puede votar. Para una
   encuesta abierta es lo correcto, pero un despliegue real necesitaría
  _controlar el abuso (AWS WAF con reglas de tasa, por ejemplo) y,
   posiblemente, pedir un correo o usar un captcha.
3. **No hay backups automáticos de DynamoDB.** Las tablas son de datos que se
   pueden volver a crear, pero si se perdieran habría que reconstruirlos.
4. **El ranking se calcula leyendo la tabla entera.** Con miles de votos esto
   se vuelve lento; la solución sería un índice o un materialized view. Con el
   volumen del proyecto no lo hace falta.
5. **Los archivos del catálogo no se borran.** Cada CSV subido se queda en el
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
