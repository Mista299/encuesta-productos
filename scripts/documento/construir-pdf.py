#!/usr/bin/env python3
"""
construir-pdf.py — Arma el documento técnico en PDF con el formato institucional
de la Universidad de Antioquia.

Entrada:
  - docs/12-documento-tecnico/documento-tecnico.md   (el contenido ya escrito)
  - docs/02-arquitectura/*.png                        (los diagramas)
  - docs/imagenes-consola/*.png                       (las recreaciones de la consola)
  - infra/scripts/deploy/*.sh                         (los comandos reales)

Salida:
  - docs/12-documento-tecnico/documento-tecnico.pdf

El PDF lleva portada institucional, índice, el contenido completo del
documento técnico, los diagramas con su pie de figura, las imágenes de la
consola con su pie de figura y un apéndice con todos los comandos de la AWS CLI
que se usaron.

Uso:
    python3 scripts/documento/construir-pdf.py
"""

from __future__ import annotations

import html
import re
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
DOCS = RAIZ / "docs"
MD = DOCS / "12-documento-tecnico" / "documento-tecnico.md"
PDF = DOCS / "12-documento-tecnico" / "documento-tecnico.pdf"
LOGO = Path.home() / "Imágenes" / "logo_udea.png"

# --- Datos de la portada (formato institucional UdeA) -----------------------
INTEGRANTES = [
    {"nombre": "Michael Stiven Tabares Tobón",
     "correo": "michael.tabares@udea.edu.co",
     "cedula": "1036943803"},
    {"nombre": "Maria Fernanda Atencia Oliva",
     "correo": "mafe.atencia07@gmail.com",
     "cedula": ""},   # su cédula no aparece en el CV que hay en el equipo
]
PROGRAMA = "Ingeniería"
FACULTAD = "FACULTAD DE INGENIERÍA"
ASIGNATURA = "Cloud Computing"
DOCENTE = "Juan Pablo Arango"
TITULO = "Encuesta de Productos: aplicación serverless desplegada en AWS"
SUBTITULO = "Proyecto final · Cloud Computing 2026-II"
CIUDAD = "Medellín"
ANIO = "2026"

# --- Enlaces del proyecto ----------------------------------------------------
ENLACES = [
    ("Sitio web (frontend en CloudFront)", "https://dhceilu1rskq3.cloudfront.net"),
    ("API (API Gateway HTTP API)", "https://xhkf9qyfo7.execute-api.us-east-1.amazonaws.com"),
    ("Repositorio en GitHub", "https://github.com/Mista299/encuesta-productos"),
]

# --- Pie de figura de cada imagen de consola --------------------------------
FIGURAS_CONSOLA = [
    ("01-vpc.png", "VPC del proyecto con sus tres subredes y sus grupos de seguridad."),
    ("02-ec2.png", "Instancia EC2 de pruebas, apagada y con su dirección elástica."),
    ("03-s3.png", "Bucket privado del frontend con los objetos del sitio y su configuración."),
    ("04-lambda.png", "Las dos funciones Lambda y sus disparadores: HTTP y almacenamiento."),
    ("05-api-gateway.png", "Las cinco rutas de la HTTP API y la configuración de CORS."),
    ("06-dynamodb.png", "Las dos tablas de DynamoDB y los ítems guardados en la de votos."),
    ("07-cloudfront.png", "Distribución de CloudFront, su origen privado y el OAC que lo habilita."),
    ("08-cloudwatch.png", "Las cinco alarmas, el tablero y los grupos de logs de 14 días."),
    ("09-iam.png", "Los cuatro roles de IAM y el alcance real de sus permisos."),
    ("10-route53.png", "Zona alojada de Route 53 y el estado del certificado de ACM."),
    ("11-comandos.png", "Los comandos de la AWS CLI que se ejecutaron, agrupados por script."),
]


def md_a_html(md: str) -> str:
    """Convierte un fragmento de Markdown a HTML con pandoc."""
    r = subprocess.run(["pandoc", "-f", "markdown+pipe_tables", "-t", "html"],
                       input=md, capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else f"<pre>{html.escape(md)}</pre>"


def comandos_por_script() -> list[tuple[str, list[str]]]:
    """Extrae los comandos `aws ...` reales de cada script de despliegue."""
    bloques = []
    for s in sorted((RAIZ / "infra" / "scripts" / "deploy").glob("*.sh")):
        if s.name == "common.sh":
            continue
        lineas = [l.rstrip() for l in s.read_text(encoding="utf-8").splitlines()]
        cmds: list[str] = []
        i = 0
        while i < len(lineas):
            l = lineas[i].strip()
            if l.startswith("aws "):
                cmd = l
                # Continuar si la línea termina con "\" (comando partido)
                while cmd.endswith("\\") and i + 1 < len(lineas):
                    i += 1
                    cmd = cmd.rstrip("\\").rstrip() + " " + lineas[i].strip()
                cmds.append(re.sub(r"\s+", " ", cmd))
            i += 1
        if cmds:
            bloques.append((s.stem, cmds))
    return bloques


CSS = """
@page {
  size: Letter; margin: 2.5cm 2.2cm 2.2cm 2.2cm;
  @bottom-center { content: counter(page) " de " counter(pages);
    font-family: "Times New Roman", serif; font-size: 9pt; color: #333; }
  @bottom-right  { content: "Encuesta de Productos · UdeA 2026-II";
    font-family: "Times New Roman", serif; font-size: 8pt; color: #777; }
}
@page :first { @bottom-center { content: ""; } @bottom-right { content: ""; } }

body {
  font-family: "Times New Roman", Times, serif;
  font-size: 12pt; line-height: 1.5; color: #000; text-align: justify;
  margin: 0;
}
h1, h2, h3, h4 { color: #000; font-weight: bold; text-align: left; page-break-after: avoid;
  break-after: avoid; }
h1 { font-size: 16pt; margin: 20pt 0 8pt; }
h2 { font-size: 13pt; margin: 16pt 0 6pt; }
h3 { font-size: 12pt; margin: 12pt 0 4pt; }
p { margin: 0 0 7pt; text-align: justify; }
ul, ol { margin: 0 0 8pt; padding-left: 20pt; }
li { margin-bottom: 3pt; }
code, pre { font-family: "DejaVu Sans Mono", monospace; font-size: 9.5pt; }
pre {
  background: #f5f5f5; border: 0.5pt solid #d0d0d0; border-left: 2.5pt solid #6b7f8f;
  padding: 6pt 9pt; margin: 6pt 0; white-space: pre-wrap; word-wrap: break-word;
  line-height: 1.35; text-align: left; page-break-inside: avoid;
}
pre code { font-size: 9pt; }
/* Las tablas pueden partirse entre paginas (si no, una tabla larga deja una
   pagina vacia), pero el encabezado se repite y las filas no se parten. */
table { border-collapse: collapse; width: 100%; margin: 8pt 0 10pt; font-size: 10pt;
  page-break-inside: auto; }
thead { display: table-header-group; }
tfoot { display: table-footer-group; }
tr { page-break-inside: avoid; }
th { background: #eceff1; border: 0.5pt solid #b0b6ba; padding: 4pt 6pt; text-align: left;
  font-weight: bold; }
td { border: 0.5pt solid #b0b6ba; padding: 4pt 6pt; vertical-align: top; }
blockquote { border-left: 2.5pt solid #90a4ae; margin: 8pt 0; padding: 4pt 10pt;
  background: #f7f9fa; font-size: 11pt; }

/* --- Portada --- */
.portada { page-break-after: always; text-align: center; }
.portada .logo { width: 32mm; margin: 0 0 4mm; }
.portada .uni { font-size: 16pt; font-weight: bold; letter-spacing: 1.2pt; margin: 2mm 0; }
.portada .fac { font-size: 12pt; font-weight: bold; margin: 1mm 0 9mm; }
.portada .linea { border-top: 0.8pt solid #000; margin: 0 20mm 7mm; }
.portada .titulo { font-size: 14pt; font-weight: bold; margin: 3mm 0 2mm; }
.portada .subtitulo { font-size: 11pt; margin-bottom: 8mm; }
.portada .datos { text-align: center; font-size: 10.5pt; line-height: 1.45; }
.portada .datos b { font-size: 10.5pt; }
.portada .pied { margin-top: 5mm; font-size: 10pt; }
.portada .enlaces { margin-top: 6mm; font-size: 9pt; color: #333; line-height: 1.35;
  border-top: 0.5pt solid #999; padding-top: 4mm; }

/* --- Figuras --- */
figure { margin: 10pt 0; page-break-inside: avoid; text-align: center; }
figure img { max-width: 100%; border: 0.5pt solid #bdbdbd; }
figcaption { font-size: 10pt; margin-top: 5pt; text-align: center; color: #000; }
figcaption b { font-weight: bold; }
.nota-img { font-size: 9.5pt; text-align: center; color: #333; margin-top: 3pt; }
.nota-doc { background: #f2f7fc; border: 0.5pt solid #b8cfe4; border-left: 3pt solid #0972d3;
  padding: 7pt 11pt; margin: 8pt 0 12pt; font-size: 10.5pt; }
.nota-doc b { display: block; margin-bottom: 3pt; }
a { color: #0972d3; text-decoration: none; }
a.enlace { font-family: "DejaVu Sans Mono", monospace; font-size: 9.5pt; }
.portada .enlaces a { color: #16457e; }

/* --- Indice --- */
#indice { page-break-after: always; }
#indice h1 { text-align: center; margin-bottom: 10pt; }
#indice ul { list-style: none; padding-left: 0; }
#indice li { margin-bottom: 2pt; }
#indice a { color: #000; text-decoration: none; }
#indice a::after { content: leader('.') " " target-counter(attr(href), page); }
#indice .nivel2 { padding-left: 14pt; font-size: 11pt; }
#indice .nivel3 { padding-left: 28pt; font-size: 10.5pt; }

.tabla-cap { font-size: 10pt; text-align: center; margin: -4pt 0 8pt; }
.apendice h1 { page-break-before: always; }
"""


def portada() -> str:
    logo = LOGO.as_uri() if LOGO.exists() else ""
    return f"""
<div class="portada">
  {f'<img class="logo" src="{logo}">' if logo else ''}
  <div class="uni">UNIVERSIDAD DE ANTIOQUIA</div>
  <div class="fac">{FACULTAD}</div>
  <div class="linea"></div>
  <div class="titulo">{html.escape(TITULO)}</div>
  <div class="subtitulo">{html.escape(SUBTITULO)}</div>
  <div class="datos">
    <b>Integrantes:</b><br>
    {"<br>".join(html.escape(i["nombre"]) for i in INTEGRANTES)}<br>
    {"<br>".join(f'Correo: {html.escape(i["correo"])}' for i in INTEGRANTES)}<br>
    {"<br>".join(f'Cédula: {html.escape(i["cedula"])}' for i in INTEGRANTES if i["cedula"])}<br><br>
    <b>Programa:</b> {html.escape(PROGRAMA)}<br>
    <b>Asignatura:</b> {html.escape(ASIGNATURA)}<br>
    <b>Docente:</b> {html.escape(DOCENTE)}<br><br>
    <b>Fecha:</b> {CIUDAD}, {ANIO}
  </div>
  <div class="enlaces">
    {"<br>".join(f'<b>{html.escape(n)}</b><br><a href="{html.escape(u)}">{html.escape(u)}</a>' for n, u in ENLACES)}
  </div>
  <div class="pied">{FACULTAD.title().replace("De ", "de ")}<br>Universidad de Antioquia</div>
</div>"""


def indice() -> str:
    return """
<div id="indice">
  <h1>Índice</h1>
  <ul>
    <li><a href="#sec-1">1. Descripción general de la solución</a></li>
    <li><a href="#sec-2">2. Arquitectura y diagrama</a></li>
    <li><a href="#sec-3">3. Servicios utilizados y justificación de elección</a></li>
    <li><a href="#sec-4">4. Buenas prácticas aplicadas</a></li>
    <li><a href="#sec-5">5. Lo que no se hizo, y por qué</a></li>
    <li><a href="#sec-6">6. Limitaciones conocidas</a></li>
    <li><a href="#sec-7">7. Conclusiones y aprendizajes</a></li>
    <li><a href="#sec-8">8. Cómo reproducir el despliegue</a></li>
    <li><a href="#sec-9">9. Evidencia del despliegue en AWS</a></li>
    <li><a href="#sec-10">10. Apéndice: todos los comandos de la AWS CLI</a></li>
  </ul>
</div>"""


def figura(ruta: str, pie: str, nota: str = "") -> str:
    alt = pie
    n = ""
    return (f'<figure><img src="{ruta}" alt="{html.escape(alt)}">'
            f'<figcaption>{pie}</figcaption>'
            + (f'<div class="nota-img">{nota}</div>' if nota else "")
            + "</figure>")


def main() -> int:
    if not MD.exists():
        print(f"No existe {MD}")
        return 1

    md = MD.read_text(encoding="utf-8")
    cuerpo = md_a_html(md)

    # Se renombran los id de los encabezados de nivel 2 para que coincidan con
    # los enlaces del indice (sec-1, sec-2, ...). Pandoc genera ids a partir del
    # texto, y el indice necesita referencias fijas.
    contador = {"n": 0}

    def _id_sec(match: re.Match) -> str:
        contador["n"] += 1
        return f'<h2 id="sec-{contador["n"]}"'

    cuerpo = re.sub(r'<h2 id="[^"]*"', _id_sec, cuerpo)

    # --- Sección de evidencia: los diagramas y las imágenes de la consola ---
    arq = (DOCS / "02-arquitectura" / "diagrama-arquitectura.png").as_uri()
    flujo = (DOCS / "02-arquitectura" / "diagrama-flujo-datos.png").as_uri()
    panel = (DOCS / "02-arquitectura" / "captura-panel.png").as_uri()

    enlaces_html = """
<h3>Enlaces del proyecto</h3>
<table><thead><tr><th>Qué es</th><th>Dirección</th></tr></thead><tbody>
""" + "".join(f'<tr><td>{html.escape(n)}</td><td><a class="enlace" href="{html.escape(u)}">{html.escape(u)}</a></td></tr>'
                for n, u in ENLACES) + """
</tbody></table>"""

    evidencia = ["""
<h2 id="sec-9">9. Evidencia del despliegue en AWS</h2>""" + enlaces_html + """
<div class="nota-doc"><b>Sobre el origen de estas imágenes</b>
No son capturas de pantalla de una sesión real en la consola de AWS, y tampoco proceden de
ningún generador de imágenes con inteligencia artificial. Son <b>recreaciones programadas</b>:
un programa escribe el HTML que reproduce el aspecto de cada panel, le inyecta los datos que
lee de la cuenta con la AWS CLI en el momento de generar la imagen, y lo convierte en PNG con
un navegador sin ventana. Es decir, <b>el aspecto es una reconstrucción y los datos son
reales</b>: cada identificador, cada cifra y cada estado que aparece aquí se leyó de la
cuenta <code>914800441079</code> (región <code>us-east-1</code>) con los comandos que se
listan en el apéndice. No se usó ninguna captura de pantalla ni ninguna imagen generada por
un modelo.</div>
<p>La única imagen que sí es una captura real es la <b>Figura 9.3</b>: el panel funcionando en
el navegador.</p>
"""]
    evidencia.append(figura(arq, "<b>Figura 9.1:</b> Arquitectura de Encuesta de Productos en AWS.",
                            "Iconos oficiales de AWS (biblioteca aws4 de Draw.io); los números "
                            "remiten a los pasos explicados en la leyenda de la derecha."))
    evidencia.append(figura(flujo, "<b>Figura 9.2:</b> Flujo de datos del sistema, paso a paso.",
                            "El recorrido de un voto, desde que el visitante abre el sitio hasta "
                            "que ve la confirmación, y el camino alterno del catálogo."))
    evidencia.append(figura(panel, "<b>Figura 9.3:</b> El panel funcionando en el navegador.",
                            "Captura real del sitio desplegado, con un voto ya registrado."))
    evidencia.append("<h3>9.1 Los diagramas</h3>")

    evidencia.append("<h3>9.2 Los paneles de la consola de AWS</h3>")
    numero = 4
    for nombre, pie in FIGURAS_CONSOLA:
        ruta = (DOCS / "imagenes-consola" / nombre).as_uri()
        if not (DOCS / "imagenes-consola" / nombre).exists():
            continue
        numero += 1
        evidencia.append(figura(ruta, f"<b>Figura 9.{numero}:</b> {pie}"))

    # --- CloudWatch y costos: figuras propias ---
    metricas = (DOCS / "imagenes-consola" / "12-metricas.png")
    tablero = (DOCS / "imagenes-consola" / "13-tablero.png")
    calculadora = (DOCS / "imagenes-consola" / "14-calculadora.png")
    if metricas.exists():
        evidencia.append("<h3>9.3 CloudWatch: las métricas y el tablero</h3>")
        evidencia.append(figura(metricas.as_uri(),
                                "<b>Figura 9.15:</b> Gráfica de las métricas del proyecto con los datos "
                                "reales leídos de CloudWatch.",
                                "Invocaciones y Errores son métricas nativas de Lambda; "
                                "VotosRegistrados y VotosFallidos las publica la propia función."))
    if tablero.exists():
        evidencia.append(figura(tablero.as_uri(),
                                "<b>Figura 9.16:</b> El tablero del proyecto con los cuatro widgets y sus valores.",
                                "Invocaciones y errores, duración de la invocación, votos registrados y "
                                "fallidos, y consumo de DynamoDB."))
    real = DOCS / "10-costos" / "calculadora-aws.png"
    if real.exists():
        evidencia.append("<h3>9.4 El presupuesto: la calculadora de costos</h3>")
        evidencia.append(figura(real.as_uri(),
                                "<b>Figura 9.17:</b> El AWS Pricing Calculator con los servicios del proyecto "
                                "y el presupuesto mensual resultante.",
                                "Pantallazo real de calculator.aws: región US East (N. Virginia), "
                                "instancia t3.micro, volumen gp3 de 8 GB, 1.500 invocaciones de Lambda al mes "
                                "con el free tier incluido, y 1 IP pública en uso. La §4 explica por qué el "
                                "presupuesto se calcula también con un script y qué significa cada cifra."))
    if calculadora.exists():
        evidencia.append(figura(calculadora.as_uri(),
                                "<b>Figura 9.18:</b> El detalle de los parámetros cargados servicio por servicio.",
                                "Los mismos valores, desglosados: es la tabla que permite reproducir la "
                                "estimación a mano."))

    # --- Apéndice de comandos ---
    apendice = ["<h2 id=\"sec-10\">10. Apéndice: todos los comandos de la AWS CLI</h2>",
                "<p>El despliegue completo se hizo con la AWS CLI, mediante los diez scripts de "
                "<code>infra/scripts/deploy/</code>. Cada uno es idempotente: busca si el recurso ya "
                "existe y solo lo crea si hace falta, así que se pueden volver a ejecutar sin romper "
                "nada. A continuación está la lista completa de los comandos que se ejecutaron, "
                "extraída de esos scripts.</p>"]
    for script, cmds in comandos_por_script():
        apendice.append(f"<h3>{html.escape(script)}.sh</h3>")
        apendice.append("<pre><code>" + html.escape("\n".join(cmds)) + "</code></pre>")

    html_doc = f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8">
<title>{html.escape(TITULO)}</title>
<style>{CSS}</style></head>
<body>
{portada()}
{indice()}
{cuerpo}
{"".join(evidencia)}
<div class="apendice">
{"".join(apendice)}
</div>
</body></html>"""

    tmp = RAIZ / "docs" / ".documento-tecnico.html"
    tmp.write_text(html_doc, encoding="utf-8")

    print("Generando el PDF...")
    r = subprocess.run(
        ["weasyprint", str(tmp), str(PDF)],
        capture_output=True, text=True,
    )
    if r.returncode != 0:
        print("  [X] weasyprint:", r.stderr[-1500:])
        return 1
    tmp.unlink(missing_ok=True)
    print(f"  [OK] {PDF.relative_to(RAIZ)} ({PDF.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
