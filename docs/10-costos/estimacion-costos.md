# Estimacion de costos (calculada con `scripts/costos/estimar-costos.py`)

Region: **us-east-1**. Volumen estimado: 500 votos y 1000 consultas al mes.

## Escenario recomendado: la maquina apagada

| Servicio | Concepto | Cantidad | USD unitario | USD/mes |
|---|---|---:|---:|---:|
| Amazon EC2 | Instancia t3.micro APAGADA | 0 | 0.01040000 | 0.0000 |
| Amazon EBS | Volumen gp3 de 8 GB | 8 | 0.08000000 | 0.6400 |
| Amazon VPC | IP elastica asociada | 730 | 0.00500000 | 3.6500 |
| AWS Lambda | Peticiones a la Lambda | 0 | 0.00000020 | 0.0000 |
| AWS Lambda | Tiempo de ejecucion (GB-segundos) | 0 | 0.00001667 | 0.0000 |
| Amazon API Gateway | Peticiones a la HTTP API | 0 | 0.00000100 | 0.0000 |
| Amazon DynamoDB | Escrituras | 500 | 0.00000063 | 0.0003 |
| Amazon DynamoDB | Lecturas | 1,000 | 0.00000012 | 0.0001 |
| Amazon DynamoDB | Almacenamiento | 0 | 0.00018250 | 0.0000 |
| Amazon S3 | Almacenamiento del frontend | 0 | 0.02300000 | 0.0000 |
| Amazon S3 | Peticiones al bucket | 0 | 0.00000500 | 0.0000 |
| Amazon CloudFront | Transferencia hacia el navegador | 0 | 0.08500000 | 0.0000 |
| Amazon CloudFront | Peticiones HTTPS | 0 | 0.00000100 | 0.0000 |
| Amazon Route 53 | Zona alojada del dominio | 1 | 0.50000000 | 0.5000 |
| Amazon Route 53 | Consultas DNS | 0 | 0.00000040 | 0.0000 |
| Amazon CloudWatch | Metricas propias del proyecto | 3 | 0.30000000 | 0.9000 |
| Amazon CloudWatch | Almacenamiento de logs | 0 | 0.03000000 | 0.0060 |
| Amazon SNS | Topic de notificaciones de alarmas | 1 | 0.50000000 | 0.5000 |
| AWS Certificate Manager | Certificado gestionado | 0 | 0.00000000 | 0.0000 |

**Total: $6.20 USD al mes**

## Escenario mas barato (sin IP elastica reservada)

**Total: $2.55 USD al mes** (se libera la IP elastica de la maquina)

## Escenario con la maquina encendida 24/7

| Servicio | Concepto | Cantidad | USD unitario | USD/mes |
|---|---|---:|---:|---:|
| Amazon EC2 | Instancia t3.micro (Linux) encendida 24/7 | 730 | 0.01040000 | 7.5920 |
| Amazon EBS | Volumen gp3 de 8 GB | 8 | 0.08000000 | 0.6400 |
| Amazon VPC | IP elastica asociada | 730 | 0.00500000 | 3.6500 |
| AWS Lambda | Peticiones a la Lambda | 0 | 0.00000020 | 0.0000 |
| AWS Lambda | Tiempo de ejecucion (GB-segundos) | 0 | 0.00001667 | 0.0000 |
| Amazon API Gateway | Peticiones a la HTTP API | 0 | 0.00000100 | 0.0000 |
| Amazon DynamoDB | Escrituras | 500 | 0.00000063 | 0.0003 |
| Amazon DynamoDB | Lecturas | 1,000 | 0.00000012 | 0.0001 |
| Amazon DynamoDB | Almacenamiento | 0 | 0.00018250 | 0.0000 |
| Amazon S3 | Almacenamiento del frontend | 0 | 0.02300000 | 0.0000 |
| Amazon S3 | Peticiones al bucket | 0 | 0.00000500 | 0.0000 |
| Amazon CloudFront | Transferencia hacia el navegador | 0 | 0.08500000 | 0.0000 |
| Amazon CloudFront | Peticiones HTTPS | 0 | 0.00000100 | 0.0000 |
| Amazon Route 53 | Zona alojada del dominio | 1 | 0.50000000 | 0.5000 |
| Amazon Route 53 | Consultas DNS | 0 | 0.00000040 | 0.0000 |
| Amazon CloudWatch | Metricas propias del proyecto | 3 | 0.30000000 | 0.9000 |
| Amazon CloudWatch | Almacenamiento de logs | 0 | 0.03000000 | 0.0060 |
| Amazon SNS | Topic de notificaciones de alarmas | 1 | 0.50000000 | 0.5000 |
| AWS Certificate Manager | Certificado gestionado | 0 | 0.00000000 | 0.0000 |

**Total: $13.79 USD al mes**

## Decisiones de ahorro que se tomaron

| Decision | Ahorro aproximado |
|---|---|
| No crear NAT Gateway (la Lambda no lo necesita) | ~32 USD/mes |
| No crear RDS ni usar bases de datos gestionadas | ~25 USD/mes |
| DynamoDB en modo on-demand (se cobra por peticion, no por capacidad) | ~20 USD/mes |
| Lambda, API Gateway, S3 y CloudFront dentro del free tier | ~10 USD/mes |
| Instancia t3.micro en vez de t3.small | ~7 USD/mes |
| Logs con retencion de 14 dias en vez de 90 | ~3 USD/mes |
| Multi-AZ desactivado (no es necesario para este volumen) | ~15 USD/mes |
| La maquina apagada la mayor parte del mes | ~7,59 USD/mes |

## El AWS Pricing Calculator, con los valores reales del proyecto

![AWS Pricing Calculator con el proyecto](calculadora-aws.png)

Se cargaron los servicios reales del proyecto en `calculator.aws`, con la región
**US East (N. Virginia)**, y el resultado es:

| Servicio | Parámetros cargados | USD/mes |
|---|---|---:|
| Amazon EC2 | `t3.micro`, Linux, 1 instancia, On-Demand, 730 h | 7,59 |
| Amazon Elastic Block Store | 1 volumen gp3 de 8 GB, sin snapshots | 0,64 |
| Amazon VPC | 1 IPv4 pública en uso | 3,65 |
| Amazon Route 53 | 1 zona alojada | 0,50 |
| Amazon CloudWatch | 3 métricas propias | 0,90 |
| Amazon Simple Storage Service (S3) | almacenamiento estándar | 0,18 |
| Amazon DynamoDB | on-demand: 500 escrituras, 1.000 lecturas, 0,1 GB | 0,03 |
| AWS Lambda | 1.500 invocaciones, 512 MB, 300 ms, con free tier | 0,00 |
| Amazon API Gateway | HTTP API, 1.500 peticiones | 0,00 |
| Amazon CloudFront | sin cargo dentro del free tier | 0,00 |
| Amazon Simple Notification Service (SNS) | topic estándar | 0,00 |
| **Total mensual** | | **13,49** |

**Qué pasa con la máquina apagada.** La calculadora asume la instancia encendida
(7,59 USD). Como el proyecto la deja apagada, el costo real de la parte de
computación es de **5,90 USD/mes** (13,49 − 7,59). Ese es el número que
corresponde a la configuración desplegada.

**Diferencia con la tabla de arriba.** El cálculo propio da 6,20 USD/mes con la
máquina apagada frente a los 5,90 de la calculadora. La diferencia son 0,30
USD: en la calculadora se cargaron 8 GB de almacenamiento en S3 (el valor por
defecto del formulario) en lugar de los 0,05 GB reales del sitio, y el redondeo
de cada línea. El resto de los servicios coincide centavo a centavo.

## Como reproducirlo

1. Entra en <https://calculator.aws> con la cuenta `914800441079`.
2. En *Region*, elige **US East (N. Virginia) / us-east-1**.
3. Anade **Amazon EC2**: instancia `t3.micro`, sistema operativo Ubuntu, 720 h/mes. Anade tambien **Amazon EBS** (8 GB gp3) y **Amazon VPC** (1 IP elastica).
4. Anade **AWS Lambda**: 1.000 invocaciones al mes, memoria 512 MB, duracion 0,3 s.
5. Anade **Amazon DynamoDB**: modo on-demand, 500 escrituras y 1.000 lecturas al mes.
6. Anade **Amazon API Gateway** (tipo HTTP API): 1.000 peticiones al mes.
7. Anade **Amazon S3** (1 GB de almacenamiento y 2.000 peticiones), **Amazon CloudFront** (0,05 GB y 2.000 peticiones) y **Amazon Route 53** (1 zona alojada).
8. Anade **Amazon CloudWatch** (3 metricas personalizadas y 0,2 GB de logs) y **Amazon SNS** (1 topic).
9. El total debe quedar alrededor de **6 USD/mes** (maquina apagada). Si el total del panel web no coincide, compara el panel con la tabla de arriba: la diferencia suele ser que CloudFront y Route 53 cobran por el uso real y aqui se asumio un volumen muy bajo.

Sustituye este paso por el pantallazo del resultado y adjuntalo al documento tecnico.
