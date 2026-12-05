"""Cuadra las cifras de las cuentas anuales del cliente con el saldo auditado del expediente.

    python cuadrar_ccaa.py --estructura trabajo/estructura.json \
        --ejercicios trabajo/ejercicios.json --cuentas trabajo/cuentas.json \
        --ajustes trabajo/ajustes.json --cifras trabajo/cifras_ccaa.json \
        --ir-t 12500 --salida trabajo/cuadre.json

Lee lo que el MCP exporto del expediente y lo que el modelo transcribio del PDF
(`cifras_ccaa.json`), compara y deja el resultado en `cuadre.json`, que es lo que
generar_papel.py convierte en el apartado «Incorrecciones» y su anexo.

Salidas:
  0  cuadre hecho, sin avisos
  1  cuadre hecho, con avisos que hay que contar al auditor
  2  el expediente no permite cuadrar: cuadre.json lo dice y el papel lo recoge
  3  la transcripcion no vale: corrigela y repite. No se escribe nada
"""

from __future__ import annotations

import argparse
import errno
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib_cuadre import (  # noqa: E402
    CUADRA,
    DIFERENCIA,
    SIGNO,
    SIN_DATO,
    TranscripcionInvalida,
    a_float,
    cuadrar,
    euros,
    filas_de,
    leer_json,
    observaciones,
    rotulo,
    salida_utf8,
)

# Cuantas lineas de cada lista se imprimen. Lo justo para releer en el PDF las que difieren;
# el resto esta en cuadre.json y en el papel.
MAX_LISTA = 40


def _linea_estado(x: dict) -> str:
    obs = observaciones(x)
    return (f"  {x['anio']} · {rotulo(x)} (p. {x['pagina']}): PDF {euros(x['pdf'])}"
            f" · Gesia {euros(x['gesia'])} · diferencia {euros(x['diferencia'])}"
            + (f" [{obs}]" if obs else ""))


def _linea_cuadro(x: dict) -> str:
    obs = observaciones(x)
    return (f"  Nota {x['nota']} (p. {x['pagina']}) · {x['cuadro']} · {x['concepto']} · {x['anio']}: "
            f"memoria {euros(x['pdf'])} · Gesia {euros(x['gesia'])} ({x['referencia']}) · "
            f"diferencia {euros(x['diferencia'])}" + (f" [{obs}]" if obs else ""))


def _imprimir(titulo: str, lista: list, fmt) -> None:
    if not lista:
        return
    print(f"\n{titulo} ({len(lista)}):")
    for x in lista[:MAX_LISTA]:
        print(fmt(x))
    if len(lista) > MAX_LISTA:
        print(f"  … y {len(lista) - MAX_LISTA} más, en cuadre.json")


def main() -> int:
    salida_utf8()
    p = argparse.ArgumentParser(description=__doc__)
    for nombre in ("estructura", "ejercicios", "cuentas", "ajustes", "cifras", "salida"):
        p.add_argument("--" + nombre, required=True)
    p.add_argument("--ir-t", default="", help="importancia relativa de trabajo, de contexto_expediente")
    a = p.parse_args()

    ir_t = a_float(a.ir_t) if a.ir_t.strip() else None
    try:
        res = cuadrar(filas_de(leer_json(a.estructura)), filas_de(leer_json(a.ejercicios)),
                      filas_de(leer_json(a.cuentas)), filas_de(leer_json(a.ajustes)),
                      leer_json(a.cifras), ir_t)
    except TranscripcionInvalida as e:
        print("CORRIGE LA TRANSCRIPCIÓN y repite. No se ha escrito nada:", file=sys.stderr)
        for err in e.errores[:MAX_LISTA]:
            print("  - " + err, file=sys.stderr)
        if len(e.errores) > MAX_LISTA:
            print(f"  … y {len(e.errores) - MAX_LISTA} más", file=sys.stderr)
        return 3

    salida = Path(a.salida)
    salida.parent.mkdir(parents=True, exist_ok=True)
    salida.write_text(json.dumps(res, ensure_ascii=False, indent=1, allow_nan=False), encoding="utf-8")

    codigo = 2 if res["estado"] != "realizado" else (1 if res.get("avisos") else 0)
    try:
        _informe(salida, res)
        sys.stdout.flush()
    except OSError as exc:
        # Quien leia la pantalla cerro la tuberia antes de tiempo (`| head`). cuadre.json ya esta
        # escrito y el resultado no cambia: sin traceback, que se leia como un fallo del cuadre y
        # obligo a repetirlo (registro del 05/12/2026). En Windows la misma situacion llega como
        # EINVAL, no como EPIPE. Lo que quede por vaciar va a devnull, para que el cierre del
        # interprete no vuelva a fallar al escribirlo.
        if not isinstance(exc, BrokenPipeError) and exc.errno not in (errno.EPIPE, errno.EINVAL):
            raise
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
    return codigo


def _informe(salida: Path, res: dict) -> None:
    """Lo que el modelo lee en pantalla: el resumen y las listas acotadas."""
    print(f"Escrito: {salida}")

    if res["estado"] != "realizado":
        print("\nEL CUADRE NO SE PUEDE HACER con este expediente: " + res["motivo"] + ".")
        print("Díselo al auditor tal cual. El papel lo recoge si le pasas este cuadre.json.")
        for av in res.get("avisos", []):
            print("  Aviso: " + av)
        return

    r = res["resumen"]
    e, c = r["estados"], r["cuadros"]
    print(f"\nEstados: {e['comparadas']} cifras comparadas — {e[CUADRA]} cuadran, {e[DIFERENCIA]} "
          f"difieren ({e['cliente']} coinciden con el saldo del cliente antes de ajustes), {e[SIGNO]} "
          f"solo en el signo, {e[SIN_DATO]} sin dato en el expediente.")
    print(f"Cuadros de la memoria: {c['comparadas']} cifras comparadas — {c[CUADRA]} cuadran, "
          f"{c[DIFERENCIA]} difieren, {c[SIN_DATO]} sin dato en el expediente.")
    print(f"Líneas con saldo en Gesia que el PDF no presenta: {r['no_presentadas']}. "
          f"Líneas del PDF sin correspondencia en Gesia: {r['sin_correspondencia']}.")

    _imprimir("DIFERENCIAS EN LOS ESTADOS — relee cada cifra en la imagen del PDF",
              [x for x in res["estados"] if x["clase"] == DIFERENCIA], _linea_estado)
    _imprimir("SOLO DIFIERE EL SIGNO — relee cómo lo presenta el PDF",
              [x for x in res["estados"] if x["clase"] == SIGNO], _linea_estado)
    _imprimir("DIFERENCIAS EN LOS CUADROS DE LA MEMORIA — relee cada cifra y la correspondencia",
              [x for x in res["cuadros"] if x["clase"] == DIFERENCIA], _linea_cuadro)
    _imprimir("CON SALDO EN GESIA Y NO PRESENTADAS EN EL PDF — comprueba que no te las has saltado",
              res["no_presentadas"],
              lambda x: f"  {x['anio']} · {rotulo(x)}: Gesia {euros(x['gesia'])}"
                        + (f" [{observaciones(x)}]" if observaciones(x) else ""))
    _imprimir("SIN CORRESPONDENCIA EN GESIA",
              res["sin_correspondencia"],
              lambda x: f"  {x['estado']} {x['anio']} · {x['texto']} (p. {x['pagina']}): PDF {euros(x['pdf'])}")
    avisos = res.get("avisos", [])
    if avisos:
        print("\nAVISOS (al auditor en la entrega, tal cual):")
        for av in avisos:
            print("  - " + av)


if __name__ == "__main__":
    sys.exit(main())
