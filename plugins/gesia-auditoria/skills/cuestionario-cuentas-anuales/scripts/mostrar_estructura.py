"""Las lineas del balance y la cuenta de perdidas y ganancias de Gesia, SIN importes.

    python mostrar_estructura.py --estructura trabajo/estructura.json
    python mostrar_estructura.py --estructura trabajo/estructura.json --estado PyG

Es la lista de la que se copia el `codigo` de cada linea al transcribir las cuentas anuales
(paso 5 bis del SKILL.md). Va sin cifras a proposito: quien transcribe un escaneo sabiendo la
cifra que espera tiende a leer esa, y una diferencia real se queda sin ver. Solo dice que
lineas tienen saldo en el expediente, que es lo que ayuda a no saltarse ninguna.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Los modulos hermanos se buscan junto a este fichero: con `python -I` la carpeta del script
# no entra en sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib_cuadre import (  # noqa: E402
    ESTADO_BALANCE,
    ESTADOS,
    Estructura,
    a_float,
    es_si,
    filas_de,
    leer_json,
    salida_utf8,
    texto,
)


def main() -> int:
    salida_utf8()
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--estructura", required=True)
    p.add_argument("--estado", choices=ESTADOS, help="solo el balance o solo la PyG")
    a = p.parse_args()

    est = Estructura(filas_de(leer_json(a.estructura)))
    if not est.filas:
        print("ERROR: la estructura está vacía. Revisa la exportación del paso 4.", file=sys.stderr)
        return 2
    ancho = max(len(texto(f.get("CodigoCCAA"))) for f in est.filas)
    bloque = None
    for f in est.filas:
        estado = texto(f.get("Estado"))
        if a.estado and estado != a.estado:
            continue
        cab = (estado.upper() + (" — " + texto(f.get("Activo_Pasivo")) if estado == ESTADO_BALANCE else ""))
        if cab != bloque:
            print(("\n" if bloque else "") + cab)
            bloque = cab
        concepto = " ".join(texto(f.get("Concepto")).split())
        mostrar = texto(f.get("CodigoAMostrar"))
        if mostrar and not concepto.startswith(mostrar):
            concepto = mostrar + " " + concepto
        if Estructura.es_cabecera(f):
            print(f"  {'(cabecera)'.ljust(ancho)}  {concepto}  · no es una línea: no se transcribe")
            continue
        con_saldo = any(abs(a_float(f.get(f"SaldoAuditoria{i}"))) > 0.005 for i in (1, 2))
        marcas = []
        if con_saldo:
            marcas.append("con saldo")
        if not es_si(f.get("CuentasAsignables")):
            marcas.append("total")
        print(f"  {texto(f.get('CodigoCCAA')).ljust(ancho)}  {concepto}"
              + ("  · " + ", ".join(marcas) if marcas else ""))
    print("\nCopia el código de la primera columna tal cual en «codigo». «con saldo»: la línea tiene "
          "importe en el expediente en alguno de los dos últimos ejercicios. «total»: no admite "
          "cuentas, suma otras líneas.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
