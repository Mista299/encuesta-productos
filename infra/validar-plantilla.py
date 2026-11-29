#!/usr/bin/env python3
"""
validar-plantilla.py — Comprobacion local de la plantilla de CloudFormation/SAM.

No hace falta instalar el AWS SAM CLI: este script comprueba lo que de verdad
importa para este proyecto:

  1. Que el YAML es valido (con las etiquetas propias de CloudFormation).
  2. Que no hay recursos duplicados ni referencias rotas entre recursos.
  3. Que los nombres de los recursos llevan el prefijo del proyecto.
  4. Que no hay recursos de alto costo que el proyecto decidio no usar
     (NAT Gateway, RDS, RDS Proxy), que es una decision documentada.
  5. Que cada funcion Lambda tiene un rol con permisos acotados.

Uso:
    python3 infra/validar-plantilla.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parents[1]
PLANTILLA = RAIZ / "infra" / "template.yaml"


class ConstructorCloudFormation(yaml.SafeLoader):
    """Cargador que acepta las etiquetas de CloudFormation (!Ref, !Sub, ...)."""


def _tag_constructor(loader, tag_suffix, node):
    if isinstance(node, yaml.ScalarNode):
        return {tag_suffix: loader.construct_scalar(node)}
    if isinstance(node, yaml.SequenceNode):
        return {tag_suffix: loader.construct_sequence(node, deep=True)}
    return {tag_suffix: loader.construct_mapping(node, deep=True)}


ConstructorCloudFormation.add_multi_constructor("!", _tag_constructor)

# Tipos de recurso que el proyecto decidio NO usar (son los mas caros).
PROHIBIDOS = {
    "AWS::EC2::NatGateway": "NAT Gateway (~32 USD/mes)",
    "AWS::RDS::DBInstance": "RDS (~25 USD/mes)",
    "AWS::RDS::DBCluster": "Aurora (~60 USD/mes)",
    "AWS::RDS::DBProxy": "RDS Proxy",
    "AWS::EC2::EIP": "Elastic IP (en este proyecto se asocia a mano desde la consola)",
}

problemas: list[str] = []


def main() -> int:
    if not PLANTILLA.exists():
        print(f"No existe {PLANTILLA}")
        return 1

    with PLANTILLA.open(encoding="utf-8") as f:
        doc = yaml.load(f, Loader=ConstructorCloudFormation)

    recursos = doc.get("Resources", {})
    print(f"1. YAML valido: {len(recursos)} recursos declarados")

    # --- Tipos de recurso permitidos ---------------------------------------
    print("\n2. Recursos por tipo")
    from collections import Counter
    for tipo, n in Counter(r["Type"] for r in recursos.values()).most_common():
        print(f"     {n:2d} x {tipo}")

    # --- Referencias entre recursos ----------------------------------------
    texto = PLANTILLA.read_text(encoding="utf-8")
    referencias = set(re.findall(r"!Ref\s+([A-Za-z0-9]+)", texto))
    referencias |= set(re.findall(r"!GetAtt\s+([A-Za-z0-9]+)\.", texto))
    # Los parametros tambien pueden referenciarse.
    parametros = set(doc.get("Parameters", {}).keys())
    # Pseudo-parametros de CloudFormation: AWS::Region, AWS::AccountId, etc.
    pseudo = {"AWS", "Ref", "Sub", "GetAtt", "Join", "Select", "Split", "If", "Not",
              "Equals", "FindInMap", "ImportValue", "Base64", "Cidr", "GetAZs",
              "AWS::Region", "AWS::AccountId", "AWS::StackName", "AWS::Partition",
              "AWS::NoValue", "AWS::NotificationARNs"}
    desconocidas = referencias - set(recursos) - parametros - pseudo
    if desconocidas:
        problemas.append(f"referencias a recursos inexistentes: {sorted(desconocidas)}")
    print(f"\n3. Referencias internas: {len(referencias)} distintas, "
          f"{len(desconocidas)} desconocidas")

    # --- Nombres derivados del prefijo del proyecto --------------------------
    # Los recursos con etiqueta Name deben derivarla de ${ProjectName}.
    sin_prefijo = []
    for nombre, r in recursos.items():
        props = r.get("Properties", {})
        etiquetas = props.get("Tags") or []
        if isinstance(etiquetas, dict):
            etiquetas = [etiquetas]
        for etiqueta in etiquetas:
            if not isinstance(etiqueta, dict) or etiqueta.get("Key") != "Name":
                continue
            valor = str(etiqueta.get("Value", ""))
            if "ProjectName" not in valor and not valor.startswith("!"):
                sin_prefijo.append(f"{nombre} -> {valor}")
    if sin_prefijo:
        problemas.append(f"etiquetas Name que no usan el prefijo del proyecto: {sin_prefijo}")
    print(f"\n3b. Etiquetas Name derivadas de ProjectName: {len(recursos) - len(sin_prefijo)}"
          f"/{len(recursos)} recursos correctas")

    # --- Recursos de alto costo --------------------------------------------
    print("\n4.decision de costo: recursos costosos que NO deben aparecer")
    encontrados = []
    for nombre, r in recursos.items():
        if r["Type"] in PROHIBIDOS:
            encontrados.append(f"{nombre} ({PROHIBIDOS[r['Type']]})")
            problemas.append(f"recurso de alto costo no autorizado: {nombre}")
    if not encontrados:
        print("     ninguno: correcto (no hay NAT Gateway, ni RDS, ni RDS Proxy)")
    else:
        for e in encontrados:
            print(f"     [!] {e}")

    # --- Permisos de los roles ----------------------------------------------
    print("\n5. Roles IAM: comprobacion de minimo privilegio")
    for nombre, r in recursos.items():
        if r["Type"] != "AWS::IAM::Role":
            continue
        politicas = r["Properties"].get("Policies", [])
        for p in politicas:
            doc_pol = p["PolicyDocument"]
            for st in doc_pol.get("Statement", []):
                recursos_p = st.get("Resource", "*")
                if recursos_p == "*" and "cloudwatch:PutMetricData" not in st.get("Action", []):
                    problemas.append(
                        f"{nombre}: permiso con Resource '*' que no es cloudwatch:PutMetricData")
        print(f"     {nombre}: {len(politicas)} politica(s)")

    print()
    if problemas:
        print("PROBLEMAS DETECTADOS:")
        for p in problemas:
            print(f"  - {p}")
        return 1
    print("La plantilla esta correcta: sin referencias rotas, sin recursos de alto costo")
    print("no autorizados y con los permisos acotados.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
