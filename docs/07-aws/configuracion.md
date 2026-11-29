# Guía de configuración

Qué se puede cambiar del proyecto y cómo. Cada sección dice **dónde** tocar y
**qué efecto tiene**.

---

## 1. La URL de la API (frontend)

**Dónde:** `frontend/js/config.js`

```javascript
export const API_BASE = "https://xhkf9qyfo7.execute-api.us-east-1.amazonaws.com";
```

Es el único lugar del frontend donde vive esa dirección. El script
`09-frontend.sh` la escribe automáticamente al desplegar, así que no hay que
tocarla a mano salvo que cambies de API.

**Si la cambias a mano**, recuerda dos cosas:

1. **CORS.** API Gateway solo acepta peticiones del origen que tenga permitido.
   Si cambias la URL del frontend, tienes que añadir el nuevo origen:

   ```bash
   aws apigatewayv2 update-api --region us-east-1 --api-id xhkf9qyfo7 \
     --cors-configuration '{
       "AllowOrigins": ["https://dhceilu1rskq3.cloudfront.net", "http://localhost:8099"],
       "AllowMethods": ["GET", "POST", "OPTIONS"],
       "AllowHeaders": ["Content-Type", "Authorization"],
       "MaxAge": 3600
     }'
   ```

   Si te lo saltas, el sitio carga pero la lista de productos **no aparece** y
   la consola del navegador muestra un error de CORS.

2. **El CSP.** La política de seguridad de `frontend/index.html` permite
   conectar solo con `https://*.execute-api.us-east-1.amazonaws.com`. Si
   cambiaras de región, habría que ampliar esa regla.

---

## 2. Los catálogos de productos

**Dónde:** `frontend/subidas/productos.csv` (o cualquier CSV que subas)

Formato, con encabezado opcional:

```csv
productoId,nombre
lap-14,Laptop Pro 14 pulgadas
tec-mec,Teclado mecanico
```

Reglas que aplica la Lambda:

- Cada fila es un producto. La primera columna es el identificador (máx. 120
  caracteres), la segunda es el nombre que ve el usuario.
- Si el CSV no tiene encabezado, la primera fila se trata como un producto más.
- Si una fila tiene una sola columna, esa columna se usa como nombre también.
- El nombre se recorta a 120 caracteres.
- Subir un CSV **vuelve a cargar** el catálogo: los productos con el mismo
  `productoId` se actualizan.

**Para subirlo:**

```bash
aws s3 cp frontend/subidas/productos.csv \
  "s3://academia-olimpo-frontend/subidas/productos.csv" --content-type "text/csv"
```

La Lambda se dispara sola. Para ver que pasó:

```bash
aws logs tail /aws/lambda/academia-olimpo-catalogo --since 2m
```

Deberás ver: `catalogo actualizado productos=N`.

---

## 3. Los límites de la validación

**Dónde:** `backend/lambda_api/lib/validacion.py` (el servidor manda) y
`frontend/js/config.js` (el navegador los replica)

| Campo | Regla | Dónde |
|---|---|---|
| `producto` | obligatorio, entre 2 y 80 caracteres | `validacion.py` · `PRODUCTO_MIN/MAX` en `config.js` |
| `puntaje` | entero de 1 a 5 (un `5.5` se rechaza) | `validacion.py` · `PUNTAJE_MIN/MAX` en `config.js` |
| `comentario` | opcional, hasta 300 caracteres | `validacion.py` · `COMENTARIO_MAX` en `config.js` |

**Importante:** el backend es el que manda. El frontend replica los límites
para avisar al usuario antes de enviar la petición, pero si alguien llama la
API directamente, es el backend el que rechaza.

---

## 4. Los colores y el tipo de letra del panel

**Dónde:** `frontend/css/styles.css`

Todo sale de variables CSS declaradas al principio del archivo:

```css
--verde: ...;    /* color principal */
--papel: ...;    /* fondo */
--linea: ...;    /* bordes */
```

Cambiar esas cuatro variables cambia el aspecto completo del panel sin tocar
nada más.

---

## 5. Las variables de entorno del backend

**Dónde:** las variables de cada Lambda, en la consola de AWS

| Lambda | Variable | Valor actual |
|---|---|---|
| `academia-olimpo-api` | `TABLA_VOTOS` | `academia-olimpo-votos` |
| `academia-olimpo-api` | `TABLA_CATALOGO` | `academia-olimpo-catalogo` |
| `academia-olimpo-api` | `CW_NAMESPACE` | `EncuestaCloud` |
| `academia-olimpo-catalogo` | `BUCKET_CATALOGOS` | `academia-olimpo-frontend` |
| `academia-olimpo-catalogo` | `TABLA_CATALOGO` | `academia-olimpo-catalogo` |

Para cambiarlas:

```bash
aws lambda update-function-configuration --region us-east-1 \
  --function-name academia-olimpo-api \
  --environment "Variables={TABLA_VOTOS=academia-olimpo-votos,TABLA_CATALOGO=academia-olimpo-catalogo,CW_NAMESPACE=EncuestaCloud,PYTHONUNBUFFERED=1}"
```

> Si cambias el nombre de una tabla, también hay que actualizar los permisos
> IAM del rol correspondiente (la política está en `infra/scripts/deploy/02-iam.sh`
> y en `infra/template.yaml`).

---

## 6. El dominio propio

**Dónde:** `infra/scripts/deploy/06-edge.sh` y los parámetros de
`infra/template.yaml`

Hoy el sitio se publica en `https://dhceilu1rskq3.cloudfront.net` porque el
dominio `academia-olimpo.app` **no está registrado en un registrador**, y AWS
no puede emitir un certificado para un dominio que no existe en el DNS público.

Para activarlo:

1. Registra `academia-olimpo.app` (o un dominio que ya tengas) en un
   registrador.
2. Apunta ese dominio a los nameservers de Route 53. Los tienes en:

   ```bash
   aws route53 list-hosted-zones-by-name --dns-name "academia-olimpo.app." \
     --query 'HostedZones[0].DelegationSet.NameServers' --output text
   ```

3. Espera a que el certificado ACM pase a `ISSUED` (automático: el registro de
   validación DNS ya quedó creado en el paso `06.5`):

   ```bash
   aws acm describe-certificate --region us-east-1 \
     --certificate-arn <ARN_DEL_CERTIFICADO> --query 'Certificate.Status' --output text
   ```

4. Vuelve a ejecutar el script: él solo añade el alias a la distribución y crea
   el registro A de Route 53.

   ```bash
   bash infra/scripts/deploy/06-edge.sh
   ```

---

## 7. Los logs y su retención

**Dónde:** `infra/scripts/deploy/07-monitoreo.sh`

Hoy los tres grupos de logs guardan **14 días**. Para cambiarlos:

```bash
aws logs put-retention-policy --region us-east-1 \
  --log-group-name /aws/lambda/academia-olimpo-api --retention-in-days 30
```

Los valores posibles van de 1 día a 365, o `0` para no borrar nunca (pero
entonces se paga el almacenamiento indefinido).

---

## 8. Los umbrales de las alarmas

**Dónde:** `infra/scripts/deploy/07-monitoreo.sh`

| Alarma | Qué mide | Umbral actual |
|---|---|---|
| `LambdaErrores` | Errores de la API | 1 en 5 min |
| `LambdaThrottles` | La Lambda está saturada | 1 en 5 min |
| `LambdaLatenciaAlta` | Percentil 95 de duración | 3 000 ms |
| `CatalogoErrores` | Errores de la Lambda del catálogo | 1 en 5 min |
| `VotosFallidos` | Votos rechazados | 20 en 5 min |

Para cambiar uno:

```bash
aws cloudwatch put-metric-alarm --region us-east-1 \
  --alarm-name VotosFallidos --alarm-description "..." \
  --namespace EncuestaCloud --metric-name VotosFallidos \
  --dimensions "Name=Servicio,Value=encuesta-api" \
  --statistic Sum --period 300 --evaluation-periods 1 --threshold 50 \
  --comparison-operator GreaterThanOrEqualToThreshold \
  --treat-missing-data notBreaching
```

---

## 9. Los notificaciones de las alarmas

**Dónde:** el topic de SNS `academia-olimpo-alarmas`

Las alarmas cambian de estado, pero **no avisan a nadie** hasta que alguien se
suscriba. Para recibir el aviso por correo:

```bash
aws sns subscribe --region us-east-1 \
  --topic-arn arn:aws:sns:us-east-1:914800441079:academia-olimpo-alarmas \
  --protocol email --notification-endpoint tu-correo@ejemplo.com
```

Amazon manda un correo de confirmación: hay que abrirlo y pulsar *Confirmar*.
Solo entonces empiezan a llegar los avisos.

> El topic cuesta 0,50 USD al mes. Si no quieres recibir correos, borra el
> topic y las alarmas seguirán funcionando (solo se verá el cambio de estado
> en la consola).
