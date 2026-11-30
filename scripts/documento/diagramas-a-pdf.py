#!/usr/bin/env python3
"""
diagramas-a-pdf.py — Genera el PDF de los diagramas de arquitectura.

El PDF lleva los dos diagramas, cada uno en su pagina, en version vectorial
(texto seleccionable, se ve nitido al imprimir y al proyectar).

Fuentes:
    docs/02-arquitectura/diagrama-arquitectura.svg   (diagram 1, arquitectura)
    docs/02-arquitectura/diagrama-flujo-datos.svg    (diagram 2, flujo de datos)

Salida:
    docs/02-arquitectura/diagramas.pdf

Uso:
    python3 scripts/documento/diagramas-a-pdf.py
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
DIR = RAIZ / "docs" / "02-arquitectura"
PDF = DIR / "diagramas.pdf"

DIAGRAMAS = [
    ("diagrama-arquitectura.svg", "Figura 1. Arquitectura de Encuesta de Productos en AWS",
     "Usuarios, red (VPC con subred pública y privadas), funciones (API Gateway y dos Lambda), "
     "almacenamiento (S3 y DynamoDB) y el recorrido numerado de los nueve pasos."),
    ("diagrama-flujo-datos.svg", "Figura 2. Flujo de datos del sistema",
     "El recorrido de un voto desde el navegador hasta la respuesta, y el camino alterno del "
     "catálogo que se dispara con la subida de un archivo a S3."),
]

CSS = """
@page {
  size: A4 landscape;
  margin: 1.1cm 1.2cm 0.9cm 1.2cm;
  @bottom-center { content: counter(page) " / " counter(pages);
    font-family: "Times New Roman", serif; font-size: 9pt; color: #444; }
  @bottom-right  { content: "Encuesta de Productos · UdeA 2026-II";
    font-family: "Times New Roman", serif; font-size: 8pt; color: #777; }
}
body { font-family: "Times New Roman", Times, serif; color: #000; margin: 0; }
section { page-break-after: always; }
section:last-of-type { page-break-after: auto; }
h1 { font-size: 14pt; margin: 0 0 1pt; }
.sub { font-size: 10pt; color: #555; margin: 0 0 5pt; }
figure { margin: 0; }
figure img { display: block; width: auto; height: auto; max-width: 100%;
  max-height: 15.6cm; margin: 0 auto; }
figcaption { font-size: 9.5pt; margin-top: 4pt; text-align: center; }
figcaption b { font-weight: bold; }
"""


def main() -> int:
    faltantes = [svg for svg, _, _ in DIAGRAMAS if not (DIR / svg).exists()]
    if faltantes:
        print(f"  [X] faltan los SVG: {faltantes}")
        return 1

    paginas = []
    for svg, titulo, pie in DIAGRAMAS:
        paginas.append(f"""
<section>
  <h1>{titulo}</h1>
  <p class="sub">Encuesta de Productos · Proyecto final de Cloud Computing 2026-II · Universidad de Antioquia</p>
  <figure>
    <img src="{(DIR / svg).as_uri()}" alt="{titulo}">
    <figcaption><b>{titulo}</b><br>{pie}</figcaption>
  </figure>
</section>""")

    doc = f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8">
<title>Diagramas de arquitectura — Encuesta de Productos</title>
<style>{CSS}</style></head>
<body>
{"".join(paginas)}
</body></html>"""

    tmp = DIR / ".diagramas.html"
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
