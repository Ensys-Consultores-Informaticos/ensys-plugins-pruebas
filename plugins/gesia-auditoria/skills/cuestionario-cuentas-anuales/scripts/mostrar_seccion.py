"""Imprime UNA seccion del cuestionario, para que el modelo la conteste.

Existe para que el modelo no abra nunca el JSON completo: son 154 filas y
~94.000 caracteres, y meterlos enteros en contexto es justo lo que el molde del
proyecto prohibe. La seccion mas grande de la memoria PYME son 31 preguntas.

    python mostrar_seccion.py --cuestionario trabajo/cuestionario.json --punto 3
    python mostrar_seccion.py --cuestionario trabajo/cuestionario.json --punto 3 --sin-respuestas
    python mostrar_seccion.py --cuestionario trabajo/cuestionario.json --faltan trabajo/respuestas.json

Sin `--punto` lista el indice de secciones con su tamaño.

`--sin-respuestas` no enseña la respuesta que ya tenia cada pregunta en el expediente.
Es para cuando el auditor elige rehacer el cuestionario: si se ve, la revision ya no es a
ciegas (registro del 03/12/2026, donde hubo que quitarla a mano a partir del punto 4).

`--faltan` dice que preguntas no tienen todavia una respuesta valida en respuestas.json,
antes de generar nada. Sale con 1 si falta alguna. Se prefirio a sacar un esqueleto de
respuestas.json: el modelo escribe las respuestas seccion a seccion, y rellenar a mano un
JSON de 128 entradas es otra forma de dejarse una.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Los modulos hermanos se buscan junto a este fichero: con `python -I` la carpeta
# del script no entra en sys.path y el import fallaba (registro del 20/10/2026).
sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib_cuestionario import (RESPUESTAS, RespuestasInvalidas, cargar_respuestas, entero_o_none,
                              leer_cuestionario, salida_utf8)

# Cuantas preguntas sin respuesta se listan. Lo justo para ir a por ellas; el resto se cuenta.
MAX_LISTA = 40


def limpiar(texto: str) -> str:
    """Deja el texto en una linea. Los saltos vienen del maquetado del master."""
    return " ".join(str(texto or "").split())


def faltan(datos: dict, ruta_respuestas: str) -> list:
    """Las preguntas sin una respuesta 1-4 en respuestas.json, como (orden, punto, texto). Las
    contestadas con una entrada de seccion entera cuentan como contestadas."""
    lista = cargar_respuestas(ruta_respuestas, datos)
    validas = {str(r.get("orden")) for r in lista if entero_o_none(r.get("respuesta")) in RESPUESTAS}
    res = []
    for s in datos["secciones"]:
        for fila in s["preguntas"]:
            if str(fila["CodigoOrden"]) not in validas:
                res.append((str(fila["CodigoOrden"]), f"{s['punto']}.{fila['DesglosePunto']}",
                            limpiar(fila["Descripcion"])))
    return res


def main() -> int:
    salida_utf8()
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cuestionario", required=True)
    p.add_argument("--punto", help="Numero de seccion. Sin el, lista el indice")
    p.add_argument("--sin-respuestas", action="store_true",
                   help="no enseñar la respuesta que ya tenia cada pregunta (rehacer a ciegas)")
    p.add_argument("--faltan", metavar="RESPUESTAS",
                   help="listar las preguntas que aun no tienen respuesta en este respuestas.json")
    args = p.parse_args()

    datos = leer_cuestionario(args.cuestionario)
    secciones = datos["secciones"]

    if args.faltan:
        try:
            sin = faltan(datos, args.faltan)
        except RespuestasInvalidas as e:
            print("ERROR en respuestas.json:")
            for err in e.errores:
                print("  - " + err)
            return 2
        if not sin:
            print(f"Las {datos['n_preguntas']} preguntas tienen respuesta.")
            return 0
        print(f"FALTAN {len(sin)} de {datos['n_preguntas']} preguntas por contestar:")
        for orden, punto, texto in sin[:MAX_LISTA]:
            print(f"  [orden {orden}] {punto}  {texto[:90]}")
        if len(sin) > MAX_LISTA:
            print(f"  … y {len(sin) - MAX_LISTA} más")
        return 1

    if not args.punto:
        print(f"{datos['guia']} — {datos['n_preguntas']} preguntas en {len(secciones)} secciones")
        for s in secciones:
            print(f"  Punto {s['punto']:>2}  {len(s['preguntas']):>3} preguntas  {limpiar(s['titulo'])[:70]}")
        return 0

    seccion = next((s for s in secciones if s["punto"] == str(args.punto)), None)
    if seccion is None:
        print(f"No existe la seccion {args.punto}. Hay: "
              + ", ".join(s["punto"] for s in secciones))
        return 2

    print(f"PUNTO {seccion['punto']} — {limpiar(seccion['titulo'])}")
    print(f"{len(seccion['preguntas'])} preguntas\n")
    for fila in seccion["preguntas"]:
        actual = str(fila.get("Respuesta", "")).strip()
        marca = f"  [ya respondida: {actual}]" if actual and not args.sin_respuestas else ""
        print(f"[orden {fila['CodigoOrden']}] {seccion['punto']}.{fila['DesglosePunto']}{marca}")
        print(f"  {limpiar(fila['Descripcion'])}")
        norma = limpiar(fila.get("Comentario", ""))
        if norma:
            print(f"  Norma: {norma}")
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
