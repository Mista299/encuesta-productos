# Libreto del video — lo que se dice

## Persona A

1. Les presento EncuestaCloud: una aplicación web para registrar y comparar opiniones sobre productos.
2. El frontend es una página estática y vive en un bucket de S3 que es privado.
3. CloudFront es el que lo publica, con un Origin Access Control, y el alias de Route 53 lo apunta.
4. Acá está el panel de la encuesta. Voy a registrar un voto de verdad, como lo haría cualquier persona.
5. Elijo un producto, le pongo cinco de cinco y escribo un comentario.
6. Cuando le doy enviar, la petición sale del navegador, entra por API Gateway y la Lambda la guarda en DynamoDB.
7. Y la respuesta vuelve en pantalla: voto registrado correctamente.
8. Ese es el camino completo: formulario, API, almacenamiento y respuesta.
9. Y el ranking lo calcula la misma API, ordenando por promedio de puntaje.
10. El voto que acabamos de hacer ya está acá, con su puntaje y su fecha.
11. Ahora miramos por debajo. En API Gateway está la petición que acabamos de hacer.
12. Se ve el método, la ruta, el código de respuesta y el tiempo que tardó.
13. Y esta es la Lambda que la atendió: Python 3.12, memoria y timeout configurados, y sin dependencias que instalar.
14. En DynamoDB el item ya está creado: identificador, producto, puntaje, comentario y fecha.
15. En CloudWatch publicamos métricas propias de la aplicación, no solo las que genera AWS.
16. Y el dashboard junta invocaciones, errores, duración y los votos en una sola pantalla.
17. La red está en una VPC con una subred pública y dos subredes privadas.
18. Esta es la segunda Lambda, y no está conectada a una API: está conectada a un evento de almacenamiento.
19. Con la subida, AWS dispara el evento solo, sin que nadie llame a la función.
20. La Lambda leyó el CSV y escribió cada producto en la tabla de catálogo.
21. Para cerrar: front-end en S3 publicado con CloudFront, back-end serverless con API Gateway y Lambda, datos en DynamoDB, red y seguridad con VPC e IAM, y monitoreo con métricas, alarmas y dashboard.

## Persona B

1. Todo está montado con servicios de AWS. En dos minutos y medio les muestro el flujo completo, desde el voto hasta el dato guardado.
2. Y la zona de Route 53, con el registro que apunta a la distribución.
3. Vamos a la aplicación por su dirección pública, que es la de CloudFront.
4. Acá está el desglose: cuántos votos tiene cada producto y cómo se reparten entre uno y cinco.
5. La invocación también quedó registrada en los logs, con el método, la ruta y el identificador de la petición.
6. La tabla está en modo on-demand, así que no pagamos capacidad reservada.
7. Y estas son las alarmas: si la Lambda falla o se queda sin capacidad, nos enteramos.
8. La instancia EC2 queda apagada: es la máquina de pruebas y el enunciado la permite apagada.
9. Voy a subir un CSV de productos al bucket.
10. Y en la aplicación el selector ya trae los productos nuevos, sin tocar el código.
11. El presupuesto es de trece dólares con la instancia encendida, y de seis con la apagada, que es como queda. Gracias.
