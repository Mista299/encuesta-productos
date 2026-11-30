#!/usr/bin/env python3
"""
libreto-a-pdf.py — Genera el libreto del video: SOLO lo que se dice.

Extrae la columna de texto del desglose del guion y lo ordena asi:
    Persona A (todos sus parlamentos, en orden)
    Persona B (todos sus parlamentos, en orden)

El PDF no lleva portada, indice ni notas de produccion: es la hoja que se
lee en voz alta mientras se graba.

Entrada:  docs/11-academico/guion-video.md
Salidas: docs/11-academico/libreto-video.md
         docs/11-academico/guion-video.pdf  (el libreto, con el mismo formato)

Uso:
    python3 scripts/documento/libreto-a-pdf.py
"""

from __future__ import annotations

import html
import re
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
GUION = RAIZ / "docs" / "11-academico" / "guion-video.md"
LIBRETO_MD = RAIZ / "docs" / "11-academico" / "libreto-video.md"
PDF = RAIZ / "docs" / "11-academico" / "guion-video.pdf"

# CSS sobrio: solo texto grande y legible, sin adornos.
CSS = """
@page {
  size: Letter; margin: 2.2cm 2cm;
  @bottom-center { content: counter(page) " / " counter(pages);
    font-family: "Times New Roman", serif; font-size: 9pt; color: #444; }
}
body { font-family: "Times New Roman", Times, serif; font-size: 12.5pt;
  line-height: 1.5; color: #000; margin: 0; }
h1 { font-size: 17pt; margin: 0 0 4pt; }
h2 { font-size: 14pt; margin: 18pt 0 8pt; padding-bottom: 3pt;
  border-bottom: 1pt solid #000; }
ol { margin: 0 0 10pt; padding-left: 22pt; }
li { margin-bottom: 9pt; }
.who { font-family: "Times New Roman", serif; font-size: 12.5pt; }
"""


def extraer() -> dict[str, list[str]]:
    """Saca los parlamentos del desglose, agrupados por persona."""
    texto = GUION.read_text(encoding="utf-8")
    bloque = texto[texto.index("## 4. Desglose"):texto.index("## 5. Ajustes")]
    filas = [l for l in bloque.splitlines() if re.match(r"^\|\s*\d+\s*\|", l)]

    parlamentos: dict[str, list[str]] = {"A": [], "B": []}
    for f in filas:
        celdas = [c.strip() for c in f.strip().strip("|").split("|")]
        if len(celdas) < 6:
            continue
        quien = celdas[4]
        dicho = celdas[5]
        # el texto hablado va entre comillas; puede haber dos citas en la celda
        citas = re.findall(r'"([^"]+)"', dicho)
        if not citas:
            continue
        texto_hablado = " ".join(c.strip() for c in citas)
        if quien in parlamentos:
            parlamentos[quien].append(texto_hablado)
    return parlamentos


def main() -> int:
    if not GUION.exists():
        print(f"No existe {GUION}")
        return 1

    p = extraer()
    a, b = p["A"], p["B"]
    if not a or not b:
        print("No se pudieron extraer los parlamentos")
        return 1

    # --- Markdown del libreto ---
    md = ["# Libreto del video — lo que se dice", "",
          "## Persona A", ""]
    md += [f"{i}. {t}" for i, t in enumerate(a, 1)]
    md += ["", "## Persona B", ""]
    md += [f"{i}. {t}" for i, t in enumerate(b, 1)]
    LIBRETO_MD.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"  [OK] {LIBRETO_MD.relative_to(RAIZ)}  ({len(a)} parlamentos de A, {len(b)} de B)")

    # --- PDF: solo el texto, A primero y luego B ---
    def bloque(nombre: str, lineas: list[str]) -> str:
        items = "".join(f"<li>{html.escape(t)}</li>" for t in lineas)
        return f"<h2>{nombre}</h2><ol>{items}</ol>"

    doc = f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8">
<title>Libreto del video — Encuesta de Productos</title>
<style>{CSS}</style></head>
<body>
<h1>Libreto del video — Encuesta de Productos</h1>
<p style="margin:0 0 4pt;font-size:11pt;color:#555">Lo que dice cada persona, en orden.
Primero todo Persona A y después todo Persona B.</p>
{bloque("Persona A", a)}
{bloque("Persona B", b)}
</body></html>"""

    tmp = RAIZ / "docs" / ".libreto.html"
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
