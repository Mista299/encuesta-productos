#!/usr/bin/env python3
"""
guion-a-pdf.py — Convierte el guion del video a PDF con el formato institucional
de la Universidad de Antioquia (mismo estilo que el documento técnico).

Entrada:  docs/11-academico/guion-video.md
Salida:   docs/11-academico/guion-video.pdf

Uso:
    python3 scripts/documento/guion-a-pdf.py
"""

from __future__ import annotations

import html
import re
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
MD = RAIZ / "docs" / "11-academico" / "guion-video.md"
PDF = RAIZ / "docs" / "11-academico" / "guion-video.pdf"
LOGO = Path.home() / "Imágenes" / "logo_udea.png"

AUTOR = "Michael Stiven Tabares Tobón"
CORREO = "michael.tabares@udea.edu.co"
CEDULA = "1036943803"
SEGUNDO = "Maria Fernanda Atencia Oliva"
TITULO = "Guion técnico de producción — Video demostrativo"
SUBTITULO = "Encuesta de Productos · Cloud Computing 2026-II"
ENLACES = [
    ("Sitio web (frontend en CloudFront)", "https://dhceilu1rskq3.cloudfront.net"),
    ("API (API Gateway HTTP API)", "https://xhkf9qyfo7.execute-api.us-east-1.amazonaws.com"),
    ("Repositorio en GitHub", "https://github.com/Mista299/encuesta-productos"),
]

# Se reaprovecha el CSS institucional del documento tecnico, para que ambos
# PDF se vean exactamente igual.
_texto_constructor = (Path(__file__).resolve().parent / "construir-pdf.py").read_text(encoding="utf-8")
_match = re.search(r'CSS = """(.*?)"""', _texto_constructor, re.S)
CSS = _match.group(1) if _match else "body{font-family:serif;font-size:12pt}"


def md_a_html(md: str) -> str:
    r = subprocess.run(["pandoc", "-f", "markdown+pipe_tables", "-t", "html"],
                       input=md, capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else f"<pre>{html.escape(md)}</pre>"


def portada() -> str:
    logo = LOGO.as_uri() if LOGO.exists() else ""
    enlaces = "<br>".join(
        f'<b>{html.escape(n)}</b><br><a href="{html.escape(u)}">{html.escape(u)}</a>'
        for n, u in ENLACES)
    return f"""
<div class="portada">
  {f'<img class="logo" src="{logo}">' if logo else ''}
  <div class="uni">UNIVERSIDAD DE ANTIOQUIA</div>
  <div class="fac">FACULTAD DE INGENIERÍA</div>
  <div class="linea"></div>
  <div class="titulo">{html.escape(TITULO)}</div>
  <div class="subtitulo">{html.escape(SUBTITULO)}</div>
  <div class="datos">
    <b>Integrantes:</b><br>
    {html.escape(AUTOR)}<br>{html.escape(SEGUNDO)}<br>
    Correo: {html.escape(CORREO)}<br>
    Cédula: {html.escape(CEDULA)}<br><br>
    <b>Programa:</b> Ingeniería<br>
    <b>Asignatura:</b> Cloud Computing<br>
    <b>Docente:</b> Juan Pablo Arango<br><br>
    <b>Fecha:</b> Medellín, 2026
  </div>
  <div class="enlaces">{enlaces}</div>
</div>"""


def main() -> int:
    if not MD.exists():
        print(f"No existe {MD}")
        return 1

    md = MD.read_text(encoding="utf-8")
    cuerpo = md_a_html(md)

    # ids estables para el indice
    n = {"i": 0}

    def _id(m: re.Match) -> str:
        n["i"] += 1
        return f'<h2 id="sec-{n["i"]}"'

    cuerpo = re.sub(r'<h2 id="[^"]*"', _id, cuerpo)

    # indice: se arma con los encabezados de nivel 2 del propio documento
    secciones = re.findall(r"^## (.+)$", md, re.M)
    items = "".join(f'<li><a href="#sec-{i+1}">{html.escape(s)}</a></li>'
                    for i, s in enumerate(secciones))
    indice = f'<div id="indice"><h1>Índice</h1><ul>{items}</ul></div>'

    doc = f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8">
<title>{html.escape(TITULO)}</title>
<style>{CSS}</style></head>
<body>
{portada()}
{indice}
{cuerpo}
</body></html>"""

    tmp = RAIZ / "docs" / ".guion-video.html"
    tmp.write_text(doc, encoding="utf-8")
    r = subprocess.run(["weasyprint", str(tmp), str(PDF)], capture_output=True, text=True)
    if r.returncode != 0:
        print("  [X] weasyprint:", r.stderr[-1200:])
        return 1
    tmp.unlink(missing_ok=True)
    print(f"  [OK] {PDF.relative_to(RAIZ)} ({PDF.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
