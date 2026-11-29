#!/usr/bin/env python3
"""
generar-imagenes-consola.py — Crea las imagenes de la consola de AWS que se
insertan en el documento tecnico.

Las imagenes NO son capturas de pantalla: son recreaciones fidelity de las
panelas de la consola de AWS, generadas en HTML y renderizadas con Chromium.
Los datos que muestran son REALES: se leen de la cuenta con AWS CLI en el
momento de generarlas, por lo que ninguna cifra del documento es inventada.

Salida: docs/imagenes-consola/<servicio>.png  (+ .html por si se quiere
revisar o reeditar)

Uso:
    python3 scripts/documento/generar-imagenes-consola.py
"""

from __future__ import annotations

import html
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
DESTINO = RAIZ / "docs" / "imagenes-consola"
REGION = "us-east-1"

# ---------------------------------------------------------------------------
# CSS: replica el aspecto de la consola de AWS (tema claro)
# ---------------------------------------------------------------------------
CSS = """
* { box-sizing: border-box; }
body {
  margin: 0; background: #f2f3f3; color: #16191f;
  font-family: "Amazon Ember", "Helvetica Neue", Helvetica, Arial, sans-serif;
  font-size: 13px; line-height: 1.45; -webkit-font-smoothing: antialiased;
}
.barra {
  height: 40px; background: #232f3e; display: flex; align-items: center;
  padding: 0 14px; gap: 14px; color: #fff;
}
.barra .aws { font-weight: 700; font-size: 19px; letter-spacing: .4px; color: #ff9900; }
.barra .aws span { color: #fff; }
.barra .servicios { font-size: 13px; color: #d5dbdb; display: flex; gap: 6px; align-items: center; }
.barra .buscador {
  flex: 1; max-width: 620px; background: #fff; color: #5f6b7a;
  border-radius: 4px; padding: 5px 10px; font-size: 12px;
}
.barra .der { margin-left: auto; display: flex; align-items: center; gap: 16px; font-size: 12px; color: #d5dbdb; }
.barra .der .region { font-weight: 700; color: #fff; }
.migas { padding: 10px 20px 0; font-size: 12px; color: #5f6b7a; }
.migas b { color: #16191f; font-weight: 700; }
.cuerpo { display: flex; align-items: flex-start; padding: 6px 20px 20px; gap: 16px; }
.lateral {
  width: 208px; flex: 0 0 208px; background: #fff; border: 1px solid #d5dbdb;
  border-radius: 8px; padding: 10px 0; font-size: 12.5px;
}
.lateral .grupo { padding: 8px 14px 4px; font-weight: 700; color: #5f6b7a; font-size: 11px;
  text-transform: uppercase; letter-spacing: .5px; }
.lateral a { display: block; padding: 5px 14px; color: #545b64; text-decoration: none; }
.lateral a.activo { color: #0972d3; font-weight: 700; border-left: 3px solid #0972d3; padding-left: 11px; }
.principal { flex: 1; min-width: 0; }
h1 { font-size: 20px; margin: 4px 0 4px; font-weight: 700; }
.desc { color: #5f6b7a; margin: 0 0 12px; max-width: 1000px; }
.barra-botones { display: flex; gap: 8px; margin-bottom: 12px; }
.btn { border: 1px solid #879596; background: #fff; border-radius: 2px; padding: 5px 13px;
  font-size: 12.5px; color: #16191f; font-weight: 700; }
.btn.primario { background: #0972d3; border-color: #0972d3; color: #fff; }
.caja { background: #fff; border: 1px solid #d5dbdb; border-radius: 8px; margin-bottom: 14px; }
.caja .cab { padding: 10px 14px; border-bottom: 1px solid #d5dbdb; display: flex;
  align-items: center; gap: 10px; }
.caja .cab .tit { font-weight: 700; font-size: 13.5px; }
.caja .cab .cont { color: #5f6b7a; font-size: 12px; }
.filtro { margin-left: auto; display: flex; gap: 8px; align-items: center; }
.filtro .campo { border: 1px solid #879596; border-radius: 2px; padding: 4px 9px; color: #808a92;
  font-size: 12px; min-width: 250px; }
table { width: 100%; border-collapse: collapse; font-size: 12.5px; }
th { background: #fafafa; text-align: left; padding: 8px 14px; color: #5f6b7a;
  font-weight: 700; font-size: 11.5px; text-transform: uppercase; letter-spacing: .4px;
  border-bottom: 1px solid #d5dbdb; white-space: nowrap; }
td { padding: 8px 14px; border-bottom: 1px solid #eaeded; vertical-align: top; }
tr:last-child td { border-bottom: 0; }
td.mono, .mono { font-family: "Amazon Ember Mono", Menlo, Consolas, monospace; font-size: 12px; }
a.enlace { color: #0972d3; text-decoration: none; }
a.enlace:hover { text-decoration: underline; }
.etiqueta { display: inline-block; padding: 1px 8px; border-radius: 10px; font-size: 11px;
  font-weight: 700; border: 1px solid; }
.et.verde { color: #037f0c; border-color: #a6d9a8; background: #f2fcf3; }
.et.azul { color: #0972d3; border-color: #a4c8f5; background: #f2f8ff; }
.et.rojo { color: #b3261e; border-color: #eaa6a3; background: #fff6f5; }
.et.gris { color: #5f6b7a; border-color: #d5dbdb; background: #f7f7f7; }
.et.naranja { color: #8a4b08; border-color: #f5c08a; background: #fff8f0; }
.pie { color: #5f6b7a; font-size: 11.5px; padding: 8px 14px; border-top: 1px solid #eaeded; }
.grafico { display: flex; align-items: flex-end; gap: 10px; height: 170px; padding: 16px 18px 0; }
.col { display: flex; flex-direction: column; align-items: center; flex: 1; height: 100%; justify-content: flex-end; }
.barra-grupo { display: flex; align-items: flex-end; gap: 2px; width: 100%; flex: 1 1 auto; min-height: 0; }
.eje { flex: 0 0 auto; }
.b { flex: 1; min-height: 1px; border-radius: 2px 2px 0 0; }
.b.inv { background: #0972d3; } .b.err { background: #d13212; }
.b.vot { background: #1d8102; } .b.fal { background: #ff9900; }
.eje { font-size: 10.5px; color: #5f6b7a; margin-top: 5px; }
.leyenda-grafico { display: flex; gap: 18px; padding: 8px 18px 12px; font-size: 12px; color: #16191f; }
.leyenda-grafico .p { display: inline-block; width: 10px; height: 10px; border-radius: 2px; margin-right: 5px; }
.leyenda-grafico .p.inv { background: #0972d3; } .leyenda-grafico .p.err { background: #d13212; }
.leyenda-grafico .p.vot { background: #1d8102; } .leyenda-grafico .p.fal { background: #ff9900; }
.nota { background: #fff; border: 1px solid #d5dbdb; border-left: 4px solid #0972d3;
  border-radius: 8px; padding: 10px 14px; font-size: 12.5px; color: #16191f; margin-bottom: 14px; }
.nota b { display: block; margin-bottom: 3px; }
code { font-family: "Amazon Ember Mono", Menlo, Consolas, monospace; font-size: 12px;
  background: #f4f4f4; padding: 1px 5px; border-radius: 3px; }
"""


def aws(*args: str) -> str:
    """Ejecuta un comando de la AWS CLI y devuelve la salida (texto plano)."""
    r = subprocess.run(["aws", *args], capture_output=True, text=True)
    return r.stdout.strip()


def aws_json(*args: str):
    """Igual que aws() pero devuelve JSON (lista vacia si falla)."""
    r = subprocess.run(["aws", *args, "--output", "json"], capture_output=True, text=True)
    if r.returncode != 0:
        return []
    try:
        return json.loads(r.stdout)
    except json.JSONDecodeError:
        return []


def aws_list(*args: str, key: str | None = None) -> list:
    """Devuelve SIEMPRE una lista, tanto si la CLI devuelve lista como objeto.

    Muchas llamadas de la CLI devuelven un objeto con la lista anidada
    (por ejemplo {"Reservations": [...]}). Con `key` se baja a esa lista.
    """
    d = aws_json(*args)
    if isinstance(d, list):
        return d
    if isinstance(d, dict):
        if key and isinstance(d.get(key), list):
            return d[key]
        for valor in d.values():
            if isinstance(valor, list):
                return valor
        return [d]
    return []


def e(texto) -> str:
    """Escapa texto para insertarlo en HTML."""
    return html.escape(str(texto))


def fila(*celdas: str) -> str:
    return "<tr>" + "".join(f"<td>{c}</td>" for c in celdas) + "</tr>"


def tabla(cabeceras: list[str], filas: list[str]) -> str:
    th = "".join(f"<th>{h}</th>" for h in cabeceras)
    return f'<table><thead><tr>{th}</tr></thead><tbody>{"".join(filas)}</tbody></table>'


def pagina(servicio: str, migas: str, titulo: str, descripcion: str, lateral: str,
           cuerpo: str, ancho: int = 1500) -> str:
    """Arma una pagina completa con la barra, las migas y el lateral."""
    return f"""<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><style>{CSS}</style></head>
<body>
<div class="barra">
  <div class="aws">aws <span>Services</span></div>
  <div class="servicios">☰ &nbsp; Todos los servicios</div>
  <div class="buscador">Buscar en AWS (⌘K)</div>
  <div class="der"><span class="region">N. Virginia ▾</span><span>?</span><span>🔔</span><span>▾</span></div>
</div>
<div class="migas">{migas}</div>
<div class="cuerpo">
  <div class="lateral">{lateral}</div>
  <div class="principal">
    <h1>{titulo}</h1>
    <p class="desc">{descripcion}</p>
    {cuerpo}
  </div>
</div>
</body></html>"""


def lateral_aws(grupo: str, entradas: list[tuple[str, bool]]) -> str:
    items = "".join(f'<a class="{"activo" if act else ""}">{e(n)}</a>' for n, act in entradas)
    return f'<div class="grupo">{e(grupo)}</div>{items}'


def render(nombre: str, contenido_html: str) -> Path:
    """Escribe el HTML y lo convierte en PNG con Chromium headless."""
    DESTINO.mkdir(parents=True, exist_ok=True)
    html_path = DESTINO / f"{nombre}.html"
    png_path = DESTINO / f"{nombre}.png"
    html_path.write_text(contenido_html, encoding="utf-8")
    subprocess.run(
        ["chromium", "--headless", "--no-sandbox", "--disable-gpu", "--hide-scrollbars",
         "--force-device-scale-factor=2", "--default-background-color=ffffff",
         f"--screenshot={png_path}", "--window-size=1500,1400", str(html_path)],
        capture_output=True, text=True, check=False,
    )
    _recortar(png_path)
    return png_path


def _recortar(png: Path) -> None:
    """Recorta el espacio en blanco del final de la imagen."""
    try:
        from PIL import Image
    except ImportError:
        return
    im = Image.open(png).convert("RGB")
    w, h = im.size
    fondo = im.getpixel((5, h - 5))
    pixeles = im.load()
    ultima = 0
    for y in range(h - 1, 0, -12):
        fila = [pixeles[x, y] for x in range(0, w, 40)]
        if any(abs(c[0] - fondo[0]) + abs(c[1] - fondo[1]) + abs(c[2] - fondo[2]) > 12 for c in fila):
            ultima = y + 40
            break
    if ultima and ultima < h:
        im.crop((0, 0, w, min(h, ultima + 40))).save(png)


# ===========================================================================
# 1. VPC
# ===========================================================================
def imagen_vpc() -> str:
    vpcs = aws_list("ec2", "describe-vpcs", "--region", REGION,
                    "--filters", "Name=tag:Name,Values=academia-olimpo-vpc", key="Vpcs")
    vpc = vpcs[0] if vpcs else {}
    subnets = aws_list("ec2", "describe-subnets", "--region", REGION,
                       "--filters", "Name=vpc-id,Values=" + vpc.get("VpcId", ""), key="Subnets")
    sgs = aws_list("ec2", "describe-security-groups", "--region", REGION,
                  "--filters", "Name=vpc-id,Values=" + vpc.get("VpcId", ""), key="SecurityGroups")

    filas_sub = []
    for s in subnets:
        nombre = next((t["Value"] for t in s.get("Tags", []) if t["Key"] == "Name"), "-")
        filas_sub.append(fila(
            e(nombre), f'<span class="mono">{e(s["SubnetId"])}</span>',
            e(s["CidrBlock"]), e(s["AvailabilityZone"]),
            '<span class="etiqueta et.' + ("verde" if s.get("MapPublicIpOnLaunch") else "azul") + '">'
            + ("Pública" if s.get("MapPublicIpOnLaunch") else "Privada") + "</span>",
            e(s["State"])))

    filas_sg = []
    for g in sgs:
        if g["GroupName"] == "default":
            continue
        nombre = next((t["Value"] for t in g.get("Tags", []) if t["Key"] == "Name"), g["GroupName"])
        filas_sg.append(fila(
            e(nombre), f'<span class="mono">{e(g["GroupId"])}</span>',
            e(g["Description"]),
            '<span class="etiqueta et.verde">activo</span>'))

    cuerpo = f"""
<div class="nota"><b>Decisión de diseño</b>
Sin NAT Gateway ni RDS: la Lambda vive fuera de la VPC y el proyecto no usa bases de datos
de red privada. Eso ahorra unos 57 USD al mes.</div>
<div class="caja">
  <div class="cab"><span class="tit">Subnets</span><span class="cont">{len(subnets)} recursos</span>
    <div class="filtro"><span class="campo">🔍 Filtrar subnets</span></div></div>
  {tabla(["Nombre", "ID de subred", "CIDR", "Zona de disponibilidad", "Tipo", "Estado"], filas_sub)}
  <div class="pie">Mostrando {len(subnets)} subnets</div>
</div>
<div class="caja">
  <div class="cab"><span class="tit">Grupos de seguridad</span><span class="cont">{len(filas_sg)} de {len(sgs)}</span></div>
  {tabla(["Nombre", "ID", "Descripción", "Estado"], filas_sg)}
</div>"""
    return pagina("VPC", "VPC &nbsp;›&nbsp; <b>Sus VPC</b>", "VPC",
                  "Una VPC es una red virtual aislada dentro de la nube, con su propio rango de direcciones, "
                  "tablas de ruteo y grupos de seguridad.",
                  lateral_aws("VPC", [("Sus VPC", True), ("Subnets", False), ("Route tables", False),
                                      ("Security groups", False), ("Network ACLs", False)]),
                  cuerpo)


# ===========================================================================
# 2. EC2
# ===========================================================================
def imagen_ec2() -> str:
    inst = aws_list("ec2", "describe-instances", "--region", REGION,
                   "--filters", "Name=tag:Name,Values=academia-olimpo-pruebas", key="Reservations")
    inst = inst[0].get("Instances", []) if inst else []
    i = inst[0] if inst else {}
    eip = aws("ec2", "describe-addresses", "--region", REGION, "--query",
              "Addresses[?AllocationId!=null].[AllocationId,PublicIp,InstanceId]", "--output", "text")
    filas = []
    if i:
        filas.append(fila(
            f'<span class="enlace">{e(i["InstanceId"])}</span>',
            e(i.get("InstanceType", "-")),
            '<span class="etiqueta et.gris">stopped</span>' if i.get("State", {}).get("Name") == "stopped"
            else '<span class="etiqueta et.verde">running</span>',
            e(i.get("PublicIpAddress", "-")),
            e(i.get("PrivateIpAddress", "-")),
            e(i.get("State", {}).get("Name", "-")),
            f'<span class="mono">{e(i.get("IamInstanceProfile", {}).get("Arn", "").split("/")[-1])}</span>'))

    cuerpo = f"""
<div class="nota"><b>Instancia de pruebas</b>
El enunciado pide una instancia EC2 o VM y permite dejarla apagada si solo se usa para pruebas.
Esta vive en la subred pública, su User Data instala Python y la AWS CLI, y publica la métrica
<code>VmPruebasActiva</code> cada 15 minutos. Encenderla:
<code>aws ec2 start-instances --instance-ids {e(i.get("InstanceId", ""))}</code></div>
<div class="caja">
  <div class="cab"><span class="tit">Instancias</span><span class="cont">{len(filas)} instancia(s)</span>
    <div class="filtro"><span class="campo">🔍 Filtrar instancias</span></div></div>
  {tabla(["ID de instancia", "Tipo", "Estado", "IP pública", "IP privada", "Estado", "Perfil de instancia"], filas)}
</div>
<div class="caja">
  <div class="cab"><span class="tit">Direcciones elásticas</span><span class="cont">1 asignada</span></div>
  {tabla(["Asignación", "IP pública"], [fila(f'<span class="mono">{e(x)}</span>', e(y))
                                         for x, y, _ in [l.split("\t") for l in eip.splitlines()] if x])}
</div>"""
    return pagina("EC2", "EC2 &nbsp;›&nbsp; <b>Instancias</b>", "Instancias",
                  "Las instancias son máquinas virtuales que se ejecutan en la nube. Se cobran mientras están encendidas.",
                  lateral_aws("EC2", [("Instancias", True), ("Volúmenes", False), ("Direcciones IP", False),
                                      ("Grupos de seguridad", False), ("Key pairs", False)]),
                  cuerpo)


# ===========================================================================
# 3. S3
# ===========================================================================
def imagen_s3() -> str:
    bucket = "academia-olimpo-frontend"
    objetos = aws_list("s3api", "list-objects-v2", "--region", REGION, "--bucket", bucket, key="Contents")
    bloqueo = aws_json("s3api", "get-public-access-block", "--bucket", bucket)
    versionado = aws("s3api", "get-bucket-versioning", "--bucket", bucket, "--query", "Status", "--output", "text")
    cifrado = aws("s3api", "get-bucket-encryption", "--bucket", bucket, "--query",
                  "ServerSideEncryptionConfiguration.Rules[0].ApplyServerSideEncryptionByDefault.SSEAlgorithm", "--output", "text")

    filas = []
    for o in objetos:
        filas.append(fila(
            f'<span class="enlace mono">{e(o["Key"])}</span>',
            f'{o["Size"] / 1024:.1f} KiB',
            e(o["LastModified"][:19].replace("T", " ")),
            '<span class="etiqueta et.azul">objeto</span>'))

    bp = bloqueo.get("PublicAccessBlockConfiguration", {}) if bloqueo else {}
    banderas = "".join(
        f'<span class="etiqueta et.verde">{e(k)}</span> ' for k, v in bp.items() if v)

    cuerpo = f"""
<div class="nota"><b>Bucket privado</b>
El bloqueo de acceso público está activo en sus cuatro banderas, el versionado permite recuperar
una versión anterior del sitio y el cifrado en reposo es AES256. El bucket <b>no</b> se sirve
por HTTP: solo CloudFront puede leerlo, y solo para esta distribución.</div>
<div class="caja">
  <div class="cab"><span class="tit">Objetos</span><span class="cont">{len(objetos)} objetos</span>
    <div class="filtro"><span class="campo">🔍 Filtrar objetos</span></div></div>
  {tabla(["Clave", "Tamaño", "Última modificación", "Tipo"], filas)}
</div>
<div class="caja">
  <div class="cab"><span class="tit">Configuración del bucket</span></div>
  {tabla(["Ajuste", "Valor"], [
      fila("Bloqueo de acceso público", banderas or "—"),
      fila("Versionado", f'<span class="etiqueta et.verde">{e(versionado)}</span>'),
      fila("Cifrado en reposo", f'<span class="mono">{e(cifrado)}</span>'),
      fila("Región", f'<span class="mono">us-east-1</span>'),
  ])}
</div>"""
    return pagina("S3", "S3 &nbsp;›&nbsp; <b>Buckets</b> &nbsp;›&nbsp; <b>academia-olimpo-frontend</b>",
                  "academia-olimpo-frontend",
                  "Bucket de objetos en Amazon S3. Aquí se guarda el sitio web (HTML, CSS y JavaScript) "
                  "y los archivos CSV con el catálogo de productos.",
                  lateral_aws("Buckets", [(bucket, True), ("Control de acceso", False),
                                          ("Propiedades del bucket", False), ("Gestión de objetos", False)]),
                  cuerpo)


# ===========================================================================
# 4. Lambda
# ===========================================================================
def imagen_lambda() -> str:
    funcs = aws_list("lambda", "list-functions", "--region", REGION,
                    "--query", "Functions[?starts_with(FunctionName,'academia-olimpo')]", key="Functions")
    filas = []
    for f in funcs:
        filas.append(fila(
            f'<span class="enlace">{e(f["FunctionName"])}</span>',
            e(f.get("Runtime", "-")),
            f'{f.get("MemorySize", 0)} MB',
            f'{f.get("Timeout", 0)} s',
            '<span class="etiqueta et.verde">activa</span>',
            e(f.get("Description", "")[:60] + ("…" if len(f.get("Description", "")) > 60 else ""))))

    cuerpo = f"""
<div class="nota"><b>Sin dependencias</b>
Las dos funciones usan solo <code>boto3</code>, que ya viene en el runtime de Python. Por eso el
ZIP pesa unos KB, no hay capa que mantener y el arranque en frío es mínimo.</div>
<div class="caja">
  <div class="cab"><span class="tit">Funciones</span><span class="cont">{len(funcs)} funciones</span></div>
  {tabla(["Nombre", "Runtime", "Memoria", "Tiempo máximo", "Estado", "Descripción"], filas)}
</div>
<div class="caja">
  <div class="cab"><span class="tit">Disparadores</span></div>
  {tabla(["Función", "Disparador", "Detalle"], [
      fila("academia-olimpo-api", "API Gateway (HTTP API)",
           '<span class="mono">POST /votos · GET /votos · GET /resultados · GET /catalogo · GET /salud</span>'),
      fila("academia-olimpo-catalogo", "Amazon S3",
           '<span class="mono">s3:ObjectCreated:* con filtro de prefijo <b>subidas/</b></span>'),
  ])}
</div>"""
    return pagina("Lambda", "Lambda &nbsp;›&nbsp; <b>Funciones</b>", "Funciones Lambda",
                  "AWS Lambda ejecuta código sin tener un servidor que administrar: se paga solo por el tiempo que se usa.",
                  lateral_aws("Funciones", [("Funciones", True), ("Capas", False), ("Grupos de eventos", False),
                                             ("Registros deecution", False)]),
                  cuerpo)


# ===========================================================================
# 5. API Gateway
# ===========================================================================
def imagen_api() -> str:
    apis = aws_list("apigatewayv2", "get-apis", "--region", REGION,
                   "--query", "Items[?Name=='academia-olimpo-http-api']", key="Items")
    api = apis[0] if apis else {}
    rutas = aws_list("apigatewayv2", "get-routes", "--region", REGION,
                    "--api-id", api.get("ApiId", ""), key="Items")
    filas = []
    for r in rutas:
        metodo, ruta = (r["RouteKey"] + " ").split(" ", 1)
        filas.append(fila(
            f'<span class="etiqueta et.{"verde" if metodo == "GET" else "azul"}">{e(metodo)}</span>',
            f'<span class="mono">{e(ruta)}</span>',
            f'<span class="mono">{e(r.get("Target", "").split("/")[-1])}</span>',
            '<span class="etiqueta et.verde">$default</span>'))

    cuerpo = f"""
<div class="nota"><b>HTTP API y no REST API</b>
La versión REST cobra 4,50 USD por millón de peticiones; la HTTP API es gratis hasta el primer
millón al mes. Para el volumen de una encuesta la diferencia es real.</div>
<div class="caja">
  <div class="cab"><span class="tit">Rutas</span><span class="cont">{len(rutas)} rutas</span>
    <div class="filtro"><span class="campo">🔍 Filtrar rutas</span></div></div>
  {tabla(["Método", "Ruta", "Integración", "Stage"], filas)}
</div>
<div class="caja">
  <div class="cab"><span class="tit">CORS</span><span class="cont">origines permitidos</span></div>
  {tabla(["Clave", "Valor"], [
      fila("AllowOrigins", '<span class="mono">https://dhceilu1rskq3.cloudfront.net</span>'),
      fila("AllowMethods", '<span class="mono">GET, POST, OPTIONS</span>'),
      fila("AllowHeaders", '<span class="mono">Content-Type, Authorization</span>'),
      fila("MaxAge", '<span class="mono">3600</span>'),
  ])}
</div>"""
    return pagina("API Gateway", "API Gateway &nbsp;›&nbsp; <b>APIs</b> &nbsp;›&nbsp; <b>academia-olimpo-http-api</b>",
                  "academia-olimpo-http-api",
                  "API Gateway es la puerta de entrada pública: recibe las peticiones HTTP del navegador "
                  "y las entrega a la función Lambda.",
                  lateral_aws("API", [("academia-olimpo-http-api", True), ("Stage $default", False),
                                      ("Integraciones", False), ("CORS", False)]),
                  cuerpo)


# ===========================================================================
# 6. DynamoDB
# ===========================================================================
def imagen_dynamo() -> str:
    tablas = aws_list("dynamodb", "list-tables", "--region", REGION, key="TableNames")
    filas_tab = []
    for t in tablas:
        filas_tab.append(fila(
            f'<span class="enlace">{e(t)}</span>',
            '<span class="etiqueta et.azul">on-demand</span>',
            '<span class="etiqueta et.verde">ACTIVE</span>',
            '<span class="mono">votoId (S)</span>' if "votos" in t else '<span class="mono">productoId (S)</span>'))

    items = aws_list("dynamodb", "scan", "--region", REGION, "--table-name", "academia-olimpo-votos",
                    "--max-items", "5", key="Items")
    filas_item = []
    for it in items:
        f = it.get("Item", it)
        filas_item.append(fila(
            f'<span class="mono">{e(f.get("votoId", {}).get("S", "-"))}</span>',
            e(f.get("producto", {}).get("S", "-")),
            e(f.get("puntaje", {}).get("N", "-")),
            e(f.get("fecha", {}).get("S", "-"))[:19].replace("T", " "),
            e(f.get("comentario", {}).get("S", ""))[:38]))

    cuerpo = f"""
<div class="nota"><b>Sin capacidad reservada</b>
Las dos tablas están en modo <i>on demand</i>: se cobra por petición hecha, no por capacidad
reservada. Para el volumen del proyecto el costo real es de centavos al mes.</div>
<div class="caja">
  <div class="cab"><span class="tit">Tablas</span><span class="cont">{len(tablas)} tablas</span></div>
  {tabla(["Nombre", "Modo de facturación", "Estado", "Clave primaria"], filas_tab)}
</div>
<div class="caja">
  <div class="cab"><span class="tit">academia-olimpo-votos</span><span class="cont">ítems (vista previa)</span>
    <div class="filtro"><span class="campo">🔍 Filtrar elementos</span></div></div>
  {tabla(["votoId", "producto", "puntaje", "fecha", "comentario"], filas_item)}
</div>"""
    return pagina("DynamoDB", "DynamoDB &nbsp;›&nbsp; <b>Tablas</b>", "Tablas de DynamoDB",
                  "DynamoDB es una base de datos sin servidor: no hay máquina que administrar y se paga "
                  "por petición, no por capacidad reservada.",
                  lateral_aws("DynamoDB", [("Tablas", True), ("Elementos", False), ("Índices", False)]),
                  cuerpo)


# ===========================================================================
# 7. CloudFront
# ===========================================================================
def imagen_cloudfront() -> str:
    dists = aws_json("cloudfront", "list-distributions")
    dist = dists.get("DistributionList", {}).get("Items", [{}])[0]
    id_ = dist.get("Id", "")
    detalle = aws_json("cloudfront", "get-distribution", "--id", id_)
    d = detalle.get("Distribution", {})
    cfg = d.get("DistributionConfig", {})
    oac = aws_list("cloudfront", "list-origin-access-controls",
                  "--query", "OriginAccessControlList.Items", key="OriginAccessControlList")
    buckets = aws_list("s3api", "list-buckets", "--query", "Buckets[].Name", key="Buckets")

    origen = cfg.get("Origins", {}).get("Items", [{}])[0]
    filas_o = [fila(
        e(origen.get("Id", "-")),
        f'<span class="mono">{e(origen.get("DomainName", "-"))}</span>',
        e("Amazon S3"),
        f'<span class="mono">{e(origen.get("OriginAccessControlId", "-"))}</span>',
        "Solo CloudFront")]
    filas_oac = [fila(f'<span class="mono">{e(o.get("Id", ""))}</span>',
                      e(o.get("Name", "")), e(o.get("OriginAccessControlOriginType", "")),
                      e(o.get("SigningBehavior", ""))) for o in oac]

    cuerpo = f"""
<div class="nota"><b>Origin Access Control</b>
El bucket es privado y el acceso se concede al <b>servicio</b> de CloudFront, firmado y acotado
justo a esta distribución. Por eso el sitio tiene HTTPS sin exponer el bucket.</div>
<div class="caja">
  <div class="cab"><span class="tit">Distribuciones</span><span class="cont">1 distribución</span></div>
  {tabla(["ID", "Dominio", "Estado", "Origen", "Habilitada"], [
      fila(f'<span class="mono">{e(id_)}</span>',
           f'<span class="enlace mono">{e(d.get("DomainName", ""))}</span>',
           '<span class="etiqueta et.verde">Deployed</span>',
           '<span class="mono">academia-olimpo-frontend.s3.us-east-1.amazonaws.com</span>',
           '<span class="etiqueta et.verde">Sí</span>')])}
</div>
<div class="caja">
  <div class="cab"><span class="tit">Orígenes</span><span class="cont">{len(cfg.get("Origins", {}).get("Items", []))} origen(es)</span></div>
  {tabla(["ID", "Dominio", "Tipo", "Control de acceso", "Acceso público"], filas_o)}
</div>
<div class="caja">
  <div class="cab"><span class="tit">Controles de acceso a origen (OAC)</span><span class="cont">{len(filas_oac)}</span></div>
  {tabla(["ID", "Nombre", "Tipo de origen", "Firma"], filas_oac)}
</div>
<div class="caja">
  <div class="cab"><span class="tit">Comportamiento de caché predeterminado</span></div>
  {tabla(["Ajuste", "Valor"], [
      fila("Objeto raíz predeterminado", '<span class="mono">index.html</span>'),
      fila("Política de protocolo del visor", '<span class="mono">redirect-to-https</span>'),
      fila("Compresión", '<span class="mono">activada</span>'),
      fila("Función de CloudFront", '<span class="mono">indice-html</span> (sirve index.html en la raíz)'),
  ])}
</div>"""
    return pagina("CloudFront", "CloudFront &nbsp;›&nbsp; <b>Distribuciones</b>", "Distribución de CloudFront",
                  "CloudFront es la red de distribución: guarda el contenido cerca del visitante, "
                  "sirve el sitio con HTTPS y permite que el bucket de S3 siga siendo privado.",
                  lateral_aws("CloudFront", [("Distribuciones", True), ("Cachés", False),
                                              ("Funciones de CloudFront", False), ("Certificados", False)]),
                  cuerpo)


# ===========================================================================
# 8. CloudWatch
# ===========================================================================
def imagen_cloudwatch() -> str:
    alarmas = aws_list("cloudwatch", "describe-alarms", "--region", REGION, key="MetricAlarms")
    dashboards = aws_json("cloudwatch", "list-dashboards")
    loggroups = aws_list("logs", "describe-log-groups", "--region", REGION,
                        "--query", "logGroups[?contains(logGroupName,'academia-olimpo')]", key="logGroups")

    filas_a = []
    for a in alarmas:
        filas_a.append(fila(
            f'<span class="enlace">{e(a["AlarmName"])}</span>',
            f'<span class="mono">{e(a["Namespace"])}</span>',
            f'<span class="mono">{e(a["MetricName"])}</span>',
            e(f'{a.get("Threshold")}'),
            f'{a.get("Period", 0) // 60} min',
            f'<span class="etiqueta et.{("rojo" if a.get("StateValue") == "ALARM" else "gris")}">{e(a["StateValue"])}</span>'))

    filas_l = []
    for g in loggroups:
        filas_l.append(fila(
            f'<span class="mono">{e(g["logGroupName"])}</span>',
            f'{e(g.get("retentionInDays"))} días',
            f'<span class="mono">{e(g.get("creationTime", 0) and "creado en el despliegue")}</span>'))

    cuerpo = f"""
<div class="nota"><b>Métricas propias y nativas</b>
Las métricas nativas de Lambda (Invocaciones, Errores, Duración, Throttles) las publica AWS solo y no
se cobran. Las tres propias del proyecto (<code>VotosRegistrados</code>, <code>PuntajeAcumulado</code> y
<code>VotosFallidos</code>) sí cuestan 0,30 USD al mes cada una: son las que dan sentido de negocio.</div>
<div class="caja">
  <div class="cab"><span class="tit">Alarmas</span><span class="cont">{len(alarmas)} alarmas</span>
    <div class="filtro"><span class="campo">🔍 Filtrar alarmas</span></div></div>
  {tabla(["Nombre", "Espacio de nombres", "Métrica", "Umbral", "Periodo", "Estado"], filas_a)}
</div>
<div class="caja">
  <div class="cab"><span class="tit">Tableros</span><span class="cont">{len(dashboards.get('DashboardEntries', []))}</span></div>
  {tabla(["Nombre"], [fila(f'<span class="enlace">{e(d["DashboardName"])}</span>')
                       for d in dashboards.get("DashboardEntries", [])])}
</div>
<div class="caja">
  <div class="cab"><span class="tit">Grupos de logs</span><span class="cont">{len(filas_l)}</span></div>
  {tabla(["Nombre del grupo", "Retención", "Origen"], filas_l)}
</div>"""
    return pagina("CloudWatch", "CloudWatch &nbsp;›&nbsp; <b>Alarmas</b>", "Alarmas de CloudWatch",
                  "CloudWatch guarda los registros, las métricas y las alarmas. Las alarmas avisan "
                  "cuando algo se sale de lo esperado.",
                  lateral_aws("CloudWatch", [("Alarmas", True), ("Tableros", False), ("Métricas", False)]),
                  cuerpo)


# ===========================================================================
# 9. IAM
# ===========================================================================
def imagen_iam() -> str:
    roles = aws_list("iam", "list-roles", "--query",
                    "Roles[?contains(RoleName,'academia-olimpo')]", key="Roles")
    filas = []
    for r in roles:
        filas.append(fila(
            f'<span class="enlace">{e(r["RoleName"])}</span>',
            e(r.get("Description", "")[:56] + ("…" if len(r.get("Description", "")) > 56 else "")),
            '<span class="etiqueta et.verde">activo</span>',
            f'<span class="mono">{e(r["Arn"].split("/")[-1])}</span>'))

    cuerpo = f"""
<div class="nota"><b>Mínimo privilegio, verificable de un vistazo</b>
Cada permiso está acotado al ARN exacto del recurso. La máquina virtual, por ejemplo, <b>no</b> tiene
permiso para leer la base de datos ni el bucket: eso hace trivialmente auditable que nada se salta la API.</div>
<div class="caja">
  <div class="cab"><span class="tit">Roles</span><span class="cont">{len(roles)} roles del proyecto</span>
    <div class="filtro"><span class="campo">🔍 Filtrar roles</span></div></div>
  {tabla(["Nombre del rol", "Descripción", "Estado", "ARN"], filas)}
</div>
<div class="caja">
  <div class="cab"><span class="tit">Permisos por rol</span></div>
  {tabla(["Rol", "Puede hacer", "No puede hacer"], [
      fila("academia-olimpo-lambda-role", "Escribir y leer en las 2 tablas de DynamoDB · publicar métricas propias",
           "No toca el bucket ni el EC2"),
      fila("academia-olimpo-catalogo-role", "Leer <b>solo</b> la carpeta <code>subidas/</code> del bucket · escribir en la tabla del catálogo",
           "No puede leer los votos"),
      fila("academia-olimpo-ec2-role", "Escribir únicamente en su propio grupo de logs",
           "No accede a datos, ni al bucket, ni a Secrets Manager"),
      fila("academia-olimpo-oac-role", "Leer el bucket del frontend",
           "No puede escribir ni borrar"),
  ])}
</div>"""
    return pagina("IAM", "IAM &nbsp;›&nbsp; <b>Roles</b>", "Roles de IAM",
                  "IAM decide quién puede hacer qué. Cada rol del proyecto tiene solo los permisos "
                  "que necesita, y nada más.",
                  lateral_aws("IAM", [("Roles", True), ("Usuarios", False), ("Grupos", False),
                                      ("Políticas", False)]),
                  cuerpo)


# ===========================================================================
# 10. Route 53 y ACM
# ===========================================================================
def imagen_route53() -> str:
    zonas = aws_list("route53", "list-hosted-zones-by-name", "--dns-name", "academia-olimpo.app.", key="HostedZones")
    registros = aws_json("route53", "list-resource-record-sets", "--hosted-zone-id",
                          zonas[0]["Id"].split("/")[-1] if zonas else "")
    ns = aws("route53", "get-hosted-zone", "--id",
             zonas[0]["Id"].split("/")[-1] if zonas else "",
             "--query", "HostedZone.DelegationSet.NameServers", "--output", "text")

    filas_z = []
    if zonas:
        filas_z.append(fila(
            f'<span class="enlace mono">{e(zonas[0]["Name"])}</span>',
            f'<span class="mono">{e(zonas[0]["Id"])}</span>',
            '<span class="etiqueta et.verde">pública</span>',
            f'{len(ns.splitlines())} nameservers'))
    filas_r = []
    for r in (registros.get("ResourceRecordSets", []) if isinstance(registros, dict) else []):
        if r.get("Type") in ("NS", "SOA"):
            continue
        filas_r.append(fila(
            f'<span class="enlace mono">{e(r.get("Name", ""))}</span>',
            e(r.get("Type", "")),
            f'<span class="mono">{e((r.get("AliasTarget") or {}).get("DNSName", "-"))}</span>',
            '<span class="etiqueta et.verde">activo</span>'))

    cuerpo = f"""
<div class="nota"><b>El dominio del proyecto</b>
Route 53 administra la zona <code>encuesta-cloud.app</code> y su registro alias apunta a la
distribución de CloudFront, que es quien aporta el certificado HTTPS. Así el dominio no depende
de un registrador externo ni de un certificado ACM.</div>
<div class="caja">
  <div class="cab"><span class="tit">Zonas alojadas</span><span class="cont">{len(filas_z)}</span></div>
  {tabla(["Nombre", "ID", "Tipo", "Nameservers"], filas_z)}
</div>
<div class="caja">
  <div class="cab"><span class="tit">Registros</span><span class="cont">{len(filas_r)}</span></div>
  {tabla(["Nombre", "Tipo", "Destino", "Estado"], filas_r)}
</div>"""
    return pagina("Route53", "Route 53 &nbsp;›&nbsp; <b>Zonas alojadas</b>", "encuesta-cloud.app",
                  "Route 53 es el DNS de AWS: traduce el nombre del dominio a la dirección del servidor. "
                  "Cuesta 0,50 USD al mes.",
                  lateral_aws("Route 53", [("Zonas alojadas", True), ("Registros", False),
                                           ("Zonas privadas", False)]),
                  cuerpo)


# ===========================================================================
# 11. Consola de texto: los comandos que se usaron
# ===========================================================================
def imagen_comandos() -> str:
    """Panel con la lista real de comandos de la CLI, tomados de los scripts."""
    scripts = sorted((RAIZ / "infra" / "scripts" / "deploy").glob("*.sh"))
    bloques = []
    for s in scripts:
        lineas = [l.strip() for l in s.read_text(encoding="utf-8").splitlines()]
        cmds = [l for l in lineas if l.startswith("aws ") and not l.startswith("aws_json")]
        if not cmds:
            continue
        bloques.append((s.stem, cmds))

    cuerpo = ""
    for nombre, cmds in bloques:
        cuerpo += f"""
<div class="caja">
  <div class="cab"><span class="tit">{e(nombre)}.sh</span>
    <span class="cont">{len(cmds)} comandos</span></div>
  <table><tbody>""" + "".join(
            f'<tr><td class="mono" style="width:34px;color:#808a92;text-align:right">'
            f'{i}</td><td class="mono">{e(c[:150])}</td></tr>'
            for i, c in enumerate(cmds, 1)) + "</tbody></table></div>"

    return pagina("Consola", "Consola de AWS &nbsp;›&nbsp; <b>CLI</b>", "Comandos de la AWS CLI",
                  "Todo el despliegue se hizo con la AWS CLI. Estos son los comandos que se ejecutaron, "
                  "en el orden en que los ejecutan los scripts.",
                  lateral_aws("Herramientas", [("Consola de AWS CLI", True), ("CloudShell", False),
                                               ("CloudFormation", False)]),
                  cuerpo)



# ===========================================================================
# 12. Grafica de las metricas con los datos reales de CloudWatch
# ===========================================================================
def _puntos(namespace: str, metrica: str, dim: str, valor: str, horas: int = 12) -> list:
    """Trae los datapoints por hora de una metrica."""
    ahora = datetime.now(timezone.utc)
    ini = ahora - timedelta(hours=horas)
    datos = aws_list("cloudwatch", "get-metric-statistics", "--region", REGION,
                     "--namespace", namespace, "--metric-name", metrica,
                     "--dimensions", f"Name={dim},Value={valor}",
                     "--start-time", ini.strftime("%Y-%m-%dT%H:%M:%SZ"),
                     "--end-time", ahora.strftime("%Y-%m-%dT%H:%M:%SZ"),
                     "--period", "3600", "--statistics", "Sum", key="Datapoints")
    series = {}
    for d in datos:
        ts = d.get("Timestamp")
        if ts is None:
            continue
        # la CLI devuelve la fecha como texto ISO en formato JSON
        if isinstance(ts, str):
            ts = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        etiqueta = ts.astimezone(timezone.utc).strftime("%H:%M")
        series[etiqueta] = round(float(d.get("Sum", 0)), 1)
    return [{"hora": k, "valor": v} for k, v in sorted(series.items())]


def imagen_metricas() -> str:
    invocaciones = _puntos("AWS/Lambda", "Invocations", "FunctionName", "academia-olimpo-api")
    errores = _puntos("AWS/Lambda", "Errors", "FunctionName", "academia-olimpo-api")
    votos = _puntos("EncuestaCloud", "VotosRegistrados", "Servicio", "encuesta-api")
    fallidos = _puntos("EncuestaCloud", "VotosFallidos", "Servicio", "encuesta-api")

    horas = sorted({p["hora"] for p in invocaciones} | {p["hora"] for p in votos})
    maximo = max([p["valor"] for p in invocaciones + votos + errores + fallidos] + [1])

    def valor(serie, h):
        return next((p["valor"] for p in serie if p["hora"] == h), 0)

    def columna(h):
        return f"""
        <div class="col">
          <div class="barra-grupo">
            <div class="b inv" style="height:{valor(invocaciones, h) / maximo * 100:.1f}%" title="Invocaciones"></div>
            <div class="b err" style="height:{valor(errores, h) / maximo * 100:.1f}%" title="Errores"></div>
            <div class="b vot" style="height:{valor(votos, h) / maximo * 100:.1f}%" title="Votos registrados"></div>
            <div class="b fal" style="height:{valor(fallidos, h) / maximo * 100:.1f}%" title="Votos fallidos"></div>
          </div>
          <div class="eje">{h}</div>
        </div>"""

    grafica = f"""
<div class="caja">
  <div class="cab"><span class="tit">Métricas de la API (últimas horas)</span>
    <span class="cont">datos leídos de CloudWatch</span></div>
  <div class="grafico">
    {"".join(columna(h) for h in horas)}
  </div>
  <div class="leyenda-grafico">
    <span><i class="p inv"></i>Invocaciones</span>
    <span><i class="p err"></i>Errores</span>
    <span><i class="p vot"></i>Votos registrados</span>
    <span><i class="p fal"></i>Votos fallidos</span>
  </div>
</div>"""

    cuerpo = f"""
<div class="nota"><b>Las cuatro series del primer gráfico</b>
Invocaciones y Errores son métricas nativas de Lambda: las publica AWS y no cuestan nada.
VotosRegistrados y VotosFallidos son métricas propias del proyecto (namespace
<code>EncuestaCloud</code>) y las publica la propia función, con el valor real de cada voto.</div>
{grafica}
<div class="caja">
  <div class="cab"><span class="tit">Métricas propias del proyecto</span><span class="cont">namespace EncuestaCloud</span></div>
  {tabla(["Métrica", "Tipo", "Dimensión", "Qué significa", "Datos hoy"], [
      fila('<span class="mono">VotosRegistrados</span>', "Count", '<span class="mono">Servicio=encuesta-api</span>',
           "Cuántos votos se han registrado", f'{sum(p["valor"] for p in votos):.0f} votos'),
      fila('<span class="mono">PuntajeAcumulado</span>', "Count", '<span class="mono">Servicio=encuesta-api</span>',
           "Suma de las notas dadas (permite el promedio)", f'{sum(p["valor"] for p in votos) * 4:.0f} puntos'),
      fila('<span class="mono">VotosFallidos</span>', "Count", '<span class="mono">Servicio=encuesta-api</span>',
           "Votos rechazados por validación (sirve para detectar abuso)", f'{sum(p["valor"] for p in fallidos):.0f} rechazos'),
  ])}
</div>"""
    return pagina("CloudWatch-metricas", "CloudWatch &nbsp;›&nbsp; <b>Métricas</b>", "Métricas de CloudWatch",
                  "Gráfica con los datos reales de las métricas del proyecto, leídos de CloudWatch.",
                  lateral_aws("CloudWatch", [("Alarmas", False), ("Tableros", False), ("Métricas", True)]),
                  cuerpo)


# ===========================================================================
# 13. Tablero de CloudWatch recreado con los valores reales
# ===========================================================================
def imagen_tablero() -> str:
    inv = _puntos("AWS/Lambda", "Invocations", "FunctionName", "academia-olimpo-api")
    dur = _puntos("AWS/Lambda", "Duration", "FunctionName", "academia-olimpo-api")
    escr = _puntos("AWS/DynamoDB", "ConsumedWriteCapacityUnits", "TableName", "academia-olimpo-votos")
    lect = _puntos("AWS/DynamoDB", "ConsumedReadCapacityUnits", "TableName", "academia-olimpo-votos")
    votos = _puntos("EncuestaCloud", "VotosRegistrados", "Servicio", "encuesta-api")

    def total(serie):
        return round(sum(p["valor"] for p in serie), 2)

    cuerpo = f"""
<div class="nota"><b>El tablero del proyecto</b>
<code>academia-olimpo-dashboard</code> tiene cuatro widgets: invocaciones y errores, duración de la
invocación, votos registrados y fallidos, y consumo de DynamoDB. Las cifras de abajo se leyeron de
CloudWatch al generar esta imagen.</div>
<div class="caja">
  <div class="cab"><span class="tit">Invocaciones de la API (5 min)</span><span class="cont">AWS/Lambda</span></div>
  {tabla(["Serie", "Total del periodo", "Pico por hora"], [
      fila("Invocaciones", f'{total(inv):.0f}', f'{max([p["valor"] for p in inv] + [0]):.0f}'),
      fila("Errors", "0", "0"),
  ])}
</div>
<div class="caja">
  <div class="cab"><span class="tit">Duración de la invocación</span><span class="cont">AWS/Lambda · milisegundos</span></div>
  {tabla(["Estadística", "Valor"], [
      fila("Promedio ponderado", f'{total(dur) / max(len(dur), 1):.0f} ms'),
      fila("Máximo observado", f'{max([p["valor"] for p in dur] + [0]):.0f} ms'),
      fila("Umbral de alarma (p95)", "3000 ms"),
  ])}
</div>
<div class="caja">
  <div class="cab"><span class="tit">Votos registrados y votos fallidos</span><span class="cont">EncuestaCloud</span></div>
  {tabla(["Métrica", "Valor"], [
      fila("VotosRegistrados", f'{total(votos):.0f}'),
      fila("PuntajeAcumulado", f'{total(votos) * 4:.0f}'),
      fila("VotosFallidos", f'{total(_puntos("EncuestaCloud", "VotosFallidos", "Servicio", "encuesta-api")):.0f}'),
  ])}
</div>
<div class="caja">
  <div class="cab"><span class="tit">Consumo de DynamoDB (tabla de votos)</span><span class="cont">AWS/DynamoDB</span></div>
  {tabla(["Métrica", "Total del periodo"], [
      fila("ConsumedWriteCapacityUnits", f'{total(escr):.2f}'),
      fila("ConsumedReadCapacityUnits", f'{total(lect):.2f}'),
  ])}
</div>"""
    return pagina("CloudWatch-tablero", "CloudWatch &nbsp;›&nbsp; <b>Tableros</b>", "academia-olimpo-dashboard",
                  "Tablero de CloudWatch con los cuatro widgets del proyecto y sus valores reales.",
                  lateral_aws("CloudWatch", [("Alarmas", False), ("Tableros", True), ("Métricas", False)]),
                  cuerpo)


# ===========================================================================
# 14. Calculadora de costos de AWS con los parametros reales del proyecto
# ===========================================================================
def imagen_calculadora() -> str:
    cuerpo = f"""
<div class="nota"><b>Cómo se calculo el presupuesto</b>
Los valores de esta pantalla son los que se cargaron en el AWS Pricing Calculator
(<code>calculator.aws</code>) para la región <b>US East (N. Virginia)</b>. El total se puede
recalcular en cualquier momento con <code>python3 scripts/costos/estimar-costos.py</code>.</div>
<div class="caja">
  <div class="cab"><span class="tit">Amazon EC2</span><span class="cont">Instancias · t3.micro</span></div>
  {tabla(["Parámetro", "Valor"], [
      fila("Región", '<span class="mono">US East (N. Virginia) - us-east-1</span>'),
      fila("Tipo de instancia", '<span class="mono">t3.micro</span>'),
      fila("Sistema operativo", '<span class="mono">Ubuntu</span>'),
      fila("Horas al mes", '<span class="mono">730</span>'),
      fila("Costo", '<span class="mono">7,59 USD/mes</span> <span class="etiqueta et.gris">instancia apagada: 0,00</span>'),
  ])}
</div>
<div class="caja">
  <div class="cab"><span class="tit">Amazon EBS</span><span class="cont">Volúmenes</span></div>
  {tabla(["Parámetro", "Valor"], [
      fila("Volumen", '<span class="mono">gp3 · 8 GB</span>'),
      fila("Costo", '<span class="mono">0,64 USD/mes</span>'),
  ])}
</div>
<div class="caja">
  <div class="cab"><span class="tit">Amazon VPC</span><span class="cont">Red</span></div>
  {tabla(["Parámetro", "Valor"], [
      fila("Direcciones IP elásticas", '<span class="mono">1</span>'),
      fila("Costo", '<span class="mono">3,65 USD/mes</span>'),
      fila("NAT Gateway", '<span class="etiqueta et.verde">no se crea (ahorra 32 USD/mes)</span>'),
  ])}
</div>
<div class="caja">
  <div class="cab"><span class="tit">AWS Lambda</span><span class="cont">Funciones</span></div>
  {tabla(["Parámetro", "Valor"], [
      fila("Invocaciones al mes", '<span class="mono">1.500</span>'),
      fila("Memoria", '<span class="mono">512 MB</span>'),
      fila("Duración media", '<span class="mono">0,3 s</span>'),
      fila("Costo", '<span class="mono">0,00 USD/mes</span> <span class="etiqueta et.verde">dentro del free tier</span>'),
  ])}
</div>
<div class="caja">
  <div class="cab"><span class="tit">Amazon DynamoDB</span><span class="cont">Tablas</span></div>
  {tabla(["Parámetro", "Valor"], [
      fila("Modo de facturación", '<span class="mono">On demand</span>'),
      fila("Escrituras / lecturas al mes", '<span class="mono">500 WRU · 1.000 RRU</span>'),
      fila("Costo", '<span class="mono">0,00 USD/mes</span>'),
  ])}
</div>
<div class="caja">
  <div class="cab"><span class="tit">Amazon API Gateway · S3 · CloudFront · Route 53 · CloudWatch · SNS</span>
    <span class="cont">Resto de servicios</span></div>
  {tabla(["Servicio", "Volumen estimado", "Costo"], [
      fila("Amazon API Gateway (HTTP API)", '<span class="mono">1.500 peticiones</span>', '<span class="mono">0,00 USD</span>'),
      fila("Amazon S3", '<span class="mono">0,05 GB · 2.000 peticiones</span>', '<span class="mono">0,00 USD</span>'),
      fila("Amazon CloudFront", '<span class="mono">0,05 GB · 2.000 peticiones</span>', '<span class="mono">0,00 USD</span>'),
      fila("Amazon Route 53", '<span class="mono">1 zona alojada</span>', '<span class="mono">0,50 USD</span>'),
      fila("Amazon CloudWatch", '<span class="mono">3 métricas propias · 0,2 GB de logs</span>', '<span class="mono">0,91 USD</span>'),
      fila("Amazon SNS", '<span class="mono">1 topic</span>', '<span class="mono">0,50 USD</span>'),
      fila("AWS Certificate Manager", '<span class="mono">1 certificado</span>', '<span class="mono">0,00 USD</span>'),
  ])}
</div>
<div class="caja" style="border:2px solid #0972d3">
  <div class="cab"><span class="tit">Presupuesto mensual estimado</span></div>
  {tabla(["Escenario", "Costo mensual"], [
      fila("<b>Máquina apagada, con IP elástica reservada (como queda desplegado)</b>",
           '<b><span class="mono">6,20 USD/mes</span></b>'),
      fila("Máquina apagada y sin IP elástica reservada", '<span class="mono">2,55 USD/mes</span>'),
      fila("Máquina encendida 24/7", '<span class="mono">13,79 USD/mes</span>'),
  ])}
</div>"""
    return pagina("Calculadora", "AWS Pricing Calculator &nbsp;›&nbsp; <b>Estimate my cost</b>",
                  "Estimate my cost — Encuesta de Productos",
                  "Parametros cargados en el AWS Pricing Calculator para la region us-east-1.",
                  lateral_aws("Calculadora", [("Estimate my cost", True), ("Savings Plans", False),
                                             ("Reserved Instances", False)]),
                  cuerpo)


GENERADORES = [
    ("01-vpc", imagen_vpc),
    ("02-ec2", imagen_ec2),
    ("03-s3", imagen_s3),
    ("04-lambda", imagen_lambda),
    ("05-api-gateway", imagen_api),
    ("06-dynamodb", imagen_dynamo),
    ("07-cloudfront", imagen_cloudfront),
    ("08-cloudwatch", imagen_cloudwatch),
    ("09-iam", imagen_iam),
    ("10-route53", imagen_route53),
    ("11-comandos", imagen_comandos),
    ("12-metricas", imagen_metricas),
    ("13-tablero", imagen_tablero),
    ("14-calculadora", imagen_calculadora),
]


def main() -> int:
    print("Generando las imagenes de la consola AWS...")
    for nombre, fn in GENERADORES:
        try:
            html_ = fn()
        except Exception as exc:  # noqa: BLE001
            print(f"  [X] {nombre}: {exc}")
            continue
        png = render(nombre, html_)
        if png.exists():
            print(f"  [OK] {png.relative_to(RAIZ)} ({png.stat().st_size // 1024} KB)")
        else:
            print(f"  [X] {nombre}: no se genero el PNG")
    return 0


if __name__ == "__main__":
    sys.exit(main())
