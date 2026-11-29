# Infraestructura como código

Aquí están las dos formas de crear la misma infraestructura.

## Las dos vías

| Vía | Para qué | Estado |
|---|---|---|
| `scripts/deploy/*.sh` | **Es como se desplegó el proyecto.** Diez scripts de AWS CLI, numerados e idempotentes: se ejecutan en orden y se pueden volver a ejecutar sin romper nada. | Es la que se usó |
| `template.yaml` (AWS SAM) | **Es el entregable de IaC del PDF.** Declara los mismos recursos de forma declarativa, para poder recrear la infraestructura en otra cuenta o revisarla como código. | Equivalente al anterior |

> **Por qué las dos.** El enunciado pide un repositorio con "archivos de IaC
> (serverless.yaml, cloudformation.yaml, terraform.tf, etc.)". La plantilla SAM
> cumple ese punto. Y además el proyecto se desplegó con AWS CLI porque así se
> puede ver, paso a paso y en cualquier momento, exactamente qué se creó en la
> cuenta. Las dos vías describen **los mismos recursos con los mismos
> nombres**, de modo que cualquiera de las dos reproduce el despliegue.

## Comprobación local de la plantilla

No hace falta instalar el AWS SAM CLI:

```bash
python3 infra/validar-plantilla.py
```

El script comprueba que el YAML es válido, que no hay referencias rotas entre
recursos, que los nombres llevan el prefijo del proyecto y, sobre todo, que
**no aparecen recursos de alto costo** que el proyecto decidió no usar
(NAT Gateway, RDS ni RDS Proxy). Esa última comprobación es la que
documenta la decisión de costo dentro del propio código.

Si tienes el SAM CLI instalado, también sirve:

```bash
sam validate --template-file infra/template.yaml --region us-east-1
sam build --template-file infra/template.yaml
```

## Los scripts, en orden

| Script | Qué crea |
|---|---|
| `01-vpc.sh` | VPC, subred pública y 2 privadas, tablas de ruteo, grupos de seguridad |
| `02-iam.sh` | Los 4 roles IAM y sus políticas de mínimo privilegio |
| `03-almacenamiento.sh` | Bucket S3 privado (versionado, cifrado, sin acceso público) y las 2 tablas DynamoDB |
| `04-lambda.sh` | Las 2 funciones Lambda, los log groups y la notificación de S3 |
| `05-api-gateway.sh` | La HTTP API, sus 5 rutas y el CORS |
| `06-edge.sh` | OAC, política del bucket, Route 53, certificado ACM y la distribución de CloudFront |
| `07-monitoreo.sh` | Topic SNS, 5 alarmas y el tablero de CloudWatch |
| `08-ec2.sh` | La máquina virtual de pruebas (con IP elástica) y su User Data |
| `09-frontend.sh` | Inyecta la URL de la API, sube el sitio a S3 e invalida la caché |
| `10-verificacion.sh` | Comprueba que las 30 piezas responden (es la evidencia de que todo funciona) |

Cada script se puede volver a ejecutar: primero busca si el recurso ya existe
y solo lo crea si hace falta.

## Deshacer el despliegue

```bash
# Primero, vaciar el bucket (el versionado permite recuperar archivos)
aws s3 rm s3://academia-olimpo-frontend --recursive

# Luego, en este orden (las dependencias mandan)
aws cloudfront delete-distribution --id <ID_DISTRIBUCION> --disable-termination-protection
aws route53 delete-hosted-zone --id <ID_ZONA>
aws s3api delete-bucket --bucket academia-olimpo-frontend
aws apigatewayv2 delete-api --api-id <ID_API>
aws lambda delete-function --function-name academia-olimpo-api
aws lambda delete-function --function-name academia-olimpo-catalogo
aws dynamodb delete-table --table-name academia-olimpo-votos
aws dynamodb delete-table --table-name academia-olimpo-catalogo
aws ec2 terminate-instances --instance-ids <ID_INSTANCIA>
aws ec2 release-address --allocation-id <ID_EIP>
aws ec2 delete-subnet --subnet-id <ID_SUBNET>
aws ec2 delete-route-table --route-table-id <ID_RT>
aws ec2 delete-vpc --vpc-id <ID_VPC>
aws iam delete-role --role-name academia-olimpo-lambda-role
```

> Ojo: borrar la VPC no es instantáneo ni siempre es posible si quedan
> recursos dentro. Si es el caso, se borran primero las subredes y las tablas
> de ruteo.

## Decisiones de costo que están codificadas aquí

- **No hay NAT Gateway.** La Lambda vive fuera de la VPC y el proyecto no usa
  bases de datos de red privada, así que nadie lo necesita. Ahorra ~32 USD/mes.
- **No hay RDS ni RDS Proxy.** DynamoDB en modo *on demand* hace el mismo
  trabajo por centavos. Ahorra ~25 USD/mes.
- **Una sola zona de disponibilidad.** Para una encuesta no hace falta alta
  disponibilidad. Ahorra ~15 USD/mes.
- **La máquina virtual se deja apagada.** El enunciado lo permite. Ahorra
  ~7,59 USD/mes.
- **Los logs se guardan 14 días**, no 90. Ahorra ~3 USD/mes.
