# Diagramas de arquitectura

Los dos diagramas del proyecto, con los archivos editables y las imágenes ya
exportadas.

| Archivo | Qué es |
|---|---|
| `diagrama-arquitectura.drawio` | Diagrama principal de arquitectura (editable en Draw.io) |
| `diagrama-arquitectura.png` | El mismo diagrama como imagen (4 502 × 2 385 px) |
| `diagrama-arquitectura.svg` | El mismo diagrama como vector, con el texto como texto |
| `diagrama-flujo-datos.drawio` | Diagrama de secuencia del flujo de datos (editable) |
| `diagrama-flujo-datos.png` | El diagrama de flujo como imagen (4 633 × 2 625 px) |
| `diagrama-flujo-datos.svg` | El diagrama de flujo como vector |
| `captura-panel.png` | Captura del panel funcionando en el navegador |
| **`diagramas.pdf`** | **Los dos diagramas en PDF** (horizontal, una por página, en vector) — el entregable 2 del enunciado |

---

## Diagrama de arquitectura

![Arquitectura de Encuesta de Productos](../02-arquitectura/diagrama-arquitectura.png)

Cubre las cinco cosas que pide el enunciado:

| Lo que pide el enunciado | Dónde está en el diagrama |
|---|---|
| **Usuarios** | Navegador (usuario) y Administrador, a la izquierda, fuera de AWS |
| **Red** | VPC `10.20.0.0/16` con la subred pública y las dos privadas, más los grupos de seguridad |
| **Funciones** | API Gateway, las dos Lambdas, EC2 y Bedrock no aplica (este proyecto no usa IA) |
| **Almacenamiento** | S3 (bucket privado del frontend) y las dos tablas DynamoDB |
| **Flujos** | Las flechas numeradas del 1 al 9 |

Además, en la columna derecha está la **leyenda** con los nueve pasos
numerados, que es lo que hace el diagrama legible de un vistazo: cada número
en el diagrama corresponde a una explicación en la leyenda.

Los iconos son los **oficiales de AWS** (biblioteca `aws4` de Draw.io), y el
estilo sigue el de los diagramas de referencia de AWS: título arriba, etiquetas
de grupo con el color de su categoría y números de paso en teal.

**Para editarlo:** abre `diagrama-arquitectura.drawio` en
[app.diagrams.net](https://app.diagrams.net) (se abre con el botón *Abrir* en
la web) o en la app de escritorio de Draw.io.

---

## Diagrama de flujo de datos

![Flujo de datos](../02-arquitectura/diagrama-flujo-datos.png)

Detalla el recorrido paso a paso, con los tiempos de cada llamada:

1. El visitante pide la página: CloudFront la saca del bucket de S3.
2. Llena el formulario y el navegador manda `POST /votos` a API Gateway.
3. API Gateway valida el origen y le pasa el trabajo a la Lambda.
4. La Lambda revisa los datos y responde `422` si algo no cuadra.
5. Si todo está bien, escribe el voto en DynamoDB.
6. Devuelve `201` con el identificador del voto y la web lo muestra.
7. En paralelo, el administrador sube el CSV de productos a S3.
8. El evento `ObjectCreated` dispara la Lambda del catálogo.
9. Esa Lambda guarda cada producto en DynamoDB y el frontend lo lee.

---

## Cómo se generaron

Los diagramas se escribieron a mano en el formato XML de Draw.io
(`mxfile` → `diagram` → `mxGraphModel`), que es texto plano y se puede versionar
en Git. Por eso el repositorio guarda el `.drawio` y no solo una imagen: el
profesor puede abrirlo y mover las cajas.

Las imágenes se exportaron desde el mismo `.drawio`, de modo que el dibujo
editable y el PNG nunca se contradicen.

**Fuente del contenido:** [`../../ARQUITECTURA.md`](../../ARQUITECTURA.md), que
es la especificación con los nombres reales de los recursos.
