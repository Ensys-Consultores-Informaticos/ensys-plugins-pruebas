"""Arnes del cuadre de las cuentas anuales con el expediente. No necesita Gesia, ni red, ni PDF.

    python probar_cuadre.py

Un expediente sintetico, coherente en si mismo -el balance cuadra en los dos ejercicios, cada
linea vale la suma de sus cuentas, el saldo auditado es cliente + ajustes, y solo el ajuste
aprobado esta en el saldo-, y una transcripcion de unas cuentas anuales inventadas que traen a
proposito cada caso que el cuadre tiene que ver:

  * el cliente no ha recogido el ajuste de amortizacion aprobado: el inmovilizado material, la
    amortizacion, los subtotales de la PyG, el resultado, el patrimonio neto y los totales
    difieren en lo mismo, y todos coinciden con el saldo del cliente antes de ajustes;
  * una inversion financiera a corto con saldo en Gesia que el PDF mete en el efectivo: una
    linea no presentada y una diferencia que no explica el cliente;
  * los aprovisionamientos sin parentesis: solo difiere el signo;
  * una diferencia de tres euros: probable redondeo, y trivial;
  * una linea del PDF sin equivalente en Gesia;
  * los cuadros de la memoria por cuenta exacta, por prefijo sin cuenta propia, por linea, del
    ejercicio anterior y del de antes, y los que no tienen dato.

Y cada forma en que el expediente o la transcripcion no permiten cuadrar.
"""

from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))

import lib_cuadre as L  # noqa: E402
from lib_cuadre import (  # noqa: E402
    CUADRA,
    DIFERENCIA,
    SIGNO,
    SIN_DATO,
    Estructura,
    Plan,
    TranscripcionInvalida,
    comparar,
    cuadrar,
    euros,
    salida_utf8,
)

IR_T = 10000.0          # trivial: 500


# ── el expediente sintetico ────────────────────────────────────────────────────

def _est(cod, estado, lado, clase, asig, s1, s2, concepto, mostrar="", **extra):
    f = {"CodigoCCAA": cod, "Estado": estado, "Activo_Pasivo": lado, "CodigoClase": clase,
         "CodigoAMostrar": mostrar, "Concepto": concepto, "CuentasAsignables": asig,
         "CodigoSeccion": "", "CodigoEpigrafe": "", "CodigoDesglose": "", "CodigoSubDesglose": "",
         "CodigoOrdenI": None, "SaldoAuditoria1": s1, "SaldoAuditoria2": s2, "SaldoAuditoria3": 0,
         "SaldoAuditoria4": 0, "SaldoAuditoria5": 0}
    f.update(extra)
    return f


def estructura() -> list:
    B, P, A, PA = "Balance", "PyG", "ACTIVO", "PASIVO"
    return [
        _est("Activo A)", B, A, "A", "False", 48750, 44900, "A) ACTIVO NO CORRIENTE", "A)", CodigoSeccion="A"),
        _est("Activo A)I.", B, A, "A", "True", 800, 900, "I. Inmovilizado intangible", "A)I.",
             CodigoSeccion="A", CodigoEpigrafe="1"),
        _est("Activo A)II.", B, A, "A", "True", 47950, 44000, "II. Inmovilizado material", "A)II.",
             CodigoSeccion="A", CodigoEpigrafe="2"),
        _est("Activo A)III.", B, A, "A", "True", 0, 0, "III. Inversiones inmobiliarias", "A)III.",
             CodigoSeccion="A", CodigoEpigrafe="3"),
        _est("Activo B)", B, A, "A", "False", 65000, 56500, "B) ACTIVO CORRIENTE", "B)", CodigoSeccion="B"),
        _est("Activo B)I.", B, A, "A", "True", 30000, 25000, "I. Existencias", "B)I.",
             CodigoSeccion="B", CodigoEpigrafe="1"),
        _est("Activo B)II.", B, A, "A", "False", 25000, 19000, "II. Deudores comerciales", "B)II.",
             CodigoSeccion="B", CodigoEpigrafe="2"),
        _est("Activo B)II.1.", B, A, "A", "True", 20000, 15000, "1. Clientes", "B)II.1.",
             CodigoSeccion="B", CodigoEpigrafe="2", CodigoDesglose="1"),
        _est("Activo B)II.2.", B, A, "A", "True", 5000, 4000, "2. Otros deudores", "B)II.2.",
             CodigoSeccion="B", CodigoEpigrafe="2", CodigoDesglose="2"),
        _est("Activo B)V.", B, A, "A", "True", 1000, 0, "V. Inversiones financieras a corto plazo", "B)V.",
             CodigoSeccion="B", CodigoEpigrafe="5"),
        _est("Activo B)VI.", B, A, "A", "True", 9000, 12500, "VI. Efectivo", "B)VI.",
             CodigoSeccion="B", CodigoEpigrafe="6"),
        _est("Activo TA", B, A, "A", "False", 113750, 101400, "TOTAL ACTIVO (A + B)", "", CodigoSeccion="TG"),
        _est("Pasivo A)", B, PA, "P", "False", -87450, -81400, "A) PATRIMONIO NETO", "A)", CodigoSeccion="A"),
        _est("Pasivo A)I.1.", B, PA, "P", "True", -60000, -60000, "1. Capital escriturado", "A)I.1.",
             CodigoSeccion="A", CodigoEpigrafe="1", CodigoDesglose="1"),
        _est("Pasivo A)I.7.", B, PA, "P", "True", -27450, -21400, "VII. Resultado del ejercicio", "A)I.7.",
             CodigoSeccion="A", CodigoEpigrafe="7"),
        _est("Pasivo C)", B, PA, "P", "False", -26300, -20000, "C) PASIVO CORRIENTE", "C)", CodigoSeccion="C"),
        _est("Pasivo C)V.", B, PA, "P", "True", -26300, -20000, "V. Acreedores comerciales", "C)V.",
             CodigoSeccion="C", CodigoEpigrafe="5"),
        _est("Pasivo TP", B, PA, "P", "False", -113750, -101400, "TOTAL PATRIMONIO NETO Y PASIVO", "",
             CodigoSeccion="TG"),
        _est("PyG 1.", P, "", "I", "True", -100000, -80000, "1. Importe neto de la cifra de negocios", "1.",
             CodigoOrdenI="1"),
        _est("PyG 4.", P, "", "I", "True", 60000, 50000, "4. Aprovisionamientos", "4.", CodigoOrdenI="4"),
        _est("PyG 8.", P, "", "I", "True", 5050, 3000, "8. Amortización del inmovilizado", "8.", CodigoOrdenI="8"),
        _est("PyG A.1)", P, "", "ST", "False", -34950, -27000, "A.1) RESULTADO DE EXPLOTACIÓN", "A.1)",
             CodigoOrdenI="13"),
        _est("PyG 14.", P, "", "I", "True", -500, -400, "14. Ingresos financieros", "14.", CodigoOrdenI="14"),
        _est("PyG A.2)", P, "", "ST", "False", -500, -400, "A.2) RESULTADO FINANCIERO", "A.2)", CodigoOrdenI="18"),
        _est("PyG A.3)", P, "", "T", "False", -35450, -27400, "A.3) RESULTADO ANTES DE IMPUESTOS", "A.3)",
             CodigoOrdenI="19"),
        _est("PyG 19.", P, "", "I", "True", 8000, 6000, "19. Impuestos sobre beneficios", "19.", CodigoOrdenI="20"),
        _est("PyG A.4)", P, "", "T", "False", -27450, -21400, "A.4) RESULTADO DEL EJERCICIO", "A.4)",
             CodigoOrdenI="21"),
    ]


def _cta(ej, cuenta, cod, asig, aud, cli=None, aj=0.0, rec=0.0):
    return {"Cuenta": cuenta, "CodigoAuditoria": ej, "Digitos": str(len(cuenta)), "CodigoCCAA": cod,
            "AsignadaCCAA": "True" if asig else "False", "SaldoAuditoria": aud,
            "SaldoCliente": aud if cli is None else cli, "SaldoAj": aj, "SaldoRec": rec}


def cuentas() -> list:
    e1 = [
        _cta("1", "2", "", False, 48750, 50800, aj=-2050),
        _cta("1", "20", "", False, 1000), _cta("1", "2060", "Activo A)I.", True, 1000),
        _cta("1", "21", "", False, 60000), _cta("1", "211", "", False, 50000),
        _cta("1", "2110", "Activo A)II.", True, 50000), _cta("1", "216", "", False, 10000),
        _cta("1", "2160", "Activo A)II.", True, 10000),
        _cta("1", "21600001", "", False, 6000), _cta("1", "21600002", "", False, 4000),
        _cta("1", "28", "", False, -12250, -10200, aj=-2050),
        _cta("1", "2800", "Activo A)I.", True, -200),
        _cta("1", "281", "", False, -12050, -10000, aj=-2050),
        _cta("1", "2811", "Activo A)II.", True, -12050, -10000, aj=-2050),
        _cta("1", "3000", "Activo B)I.", True, 30000),
        _cta("1", "4300", "Activo B)II.1.", True, 20000), _cta("1", "4400", "Activo B)II.2.", True, 5000),
        _cta("1", "4900", "", False, 0), _cta("1", "5400", "Activo B)V.", True, 1000),
        _cta("1", "5720", "Activo B)VI.", True, 9000),
        _cta("1", "1000", "Pasivo A)I.1.", True, -60000),
        _cta("1", "1290", "Pasivo A)I.7.", True, -27450, -29500, aj=2050),
        _cta("1", "4000", "Pasivo C)V.", True, -26300),
        _cta("1", "7000", "PyG 1.", True, -100000), _cta("1", "6000", "PyG 4.", True, 60000),
        _cta("1", "6810", "PyG 8.", True, 5050, 3000, aj=2050), _cta("1", "6940", "", False, 0),
        _cta("1", "7690", "PyG 14.", True, -500), _cta("1", "6300", "PyG 19.", True, 8000),
    ]
    e2 = [
        _cta("2", "2060", "Activo A)I.", True, 1000), _cta("2", "2800", "Activo A)I.", True, -100),
        _cta("2", "21", "", False, 52000), _cta("2", "2110", "Activo A)II.", True, 50000),
        _cta("2", "2160", "Activo A)II.", True, 2000), _cta("2", "2811", "Activo A)II.", True, -8000),
        _cta("2", "3000", "Activo B)I.", True, 25000),
        _cta("2", "4300", "Activo B)II.1.", True, 15000), _cta("2", "4400", "Activo B)II.2.", True, 4000),
        _cta("2", "5720", "Activo B)VI.", True, 12500),
        _cta("2", "1000", "Pasivo A)I.1.", True, -60000), _cta("2", "1290", "Pasivo A)I.7.", True, -21400),
        _cta("2", "4000", "Pasivo C)V.", True, -20000),
        _cta("2", "7000", "PyG 1.", True, -80000), _cta("2", "6000", "PyG 4.", True, 50000),
        _cta("2", "6810", "PyG 8.", True, 3000), _cta("2", "7690", "PyG 14.", True, -400),
        _cta("2", "6300", "PyG 19.", True, 6000),
    ]
    e3 = [_cta("3", "2110", "Activo A)II.", True, 50000), _cta("3", "2160", "Activo A)II.", True, 2000),
          _cta("3", "2811", "Activo A)II.", True, -6000)]
    return e1 + e2 + e3


def ajustes() -> list:
    return [{"Cuenta": "6810", "Aprobado": "True", "Debe": 2050, "Haber": 0, "Apuntes": 1},
            {"Cuenta": "2811", "Aprobado": "True", "Debe": 0, "Haber": 2050, "Apuntes": 1},
            {"Cuenta": "6940", "Aprobado": "False", "Debe": 1500, "Haber": 0, "Apuntes": 1},
            {"Cuenta": "4900", "Aprobado": "False", "Debe": 0, "Haber": 1500, "Apuntes": 1}]


def ejercicios() -> list:
    return [{"CodigoAuditoria": "1", "Año": "2025"}, {"CodigoAuditoria": "2", "Año": "2024"},
            {"CodigoAuditoria": "3", "Año": "2023"}]


def _l(estado, cod, texto, pagina, a, b):
    return {"estado": estado, "codigo": cod, "texto": texto, "pagina": pagina,
            "importes": {"2025": a, "2024": b}}


def cifras() -> dict:
    """Unas cuentas anuales en euros, como las imprimiria un cliente que no recogio el ajuste."""
    B, P = "Balance", "PyG"
    return {"unidad": "euros", "estados": [
        _l(B, "Activo A)", "A) ACTIVO NO CORRIENTE", 3, 50800, 44900),
        _l(B, "Activo A)I.", "I. Inmovilizado intangible", 3, 800, 900),
        _l(B, "Activo A)II.", "II. Inmovilizado material", 3, 50000, 44000),
        _l(B, "Activo B)", "B) ACTIVO CORRIENTE", 3, 65000, 56500),
        _l(B, "Activo B)I.", "I. Existencias", 3, 30000, 25000),
        _l(B, "Activo B)II.", "II. Deudores comerciales y otras cuentas a cobrar", 3, 25000, 19000),
        _l(B, "Activo B)VI.", "VI. Efectivo y otros activos líquidos equivalentes", 3, 10000, 12500),
        _l(B, "Activo TA", "TOTAL ACTIVO (A + B)", 3, 115800, 101400),
        _l(B, "Pasivo A)", "A) PATRIMONIO NETO", 4, 89500, 81400),
        _l(B, "Pasivo A)I.1.", "1. Capital escriturado", 4, 60000, 60000),
        _l(B, "Pasivo A)I.7.", "VII. Resultado del ejercicio", 4, 29500, 21400),
        _l(B, "Pasivo C)", "C) PASIVO CORRIENTE", 4, 26300, 20003),
        _l(B, "Pasivo C)V.", "V. Acreedores comerciales y otras cuentas a pagar", 4, 26300, 20003),
        _l(B, "Pasivo TP", "TOTAL PATRIMONIO NETO Y PASIVO", 4, 115800, 101403),
        _l(B, None, "Subvenciones pendientes de cobro", 4, 150, 0),
        _l(P, "PyG 1.", "1. Importe neto de la cifra de negocios", 5, 100000, 80000),
        _l(P, "PyG 4.", "4. Aprovisionamientos", 5, 60000, -50000),
        _l(P, "PyG 8.", "8. Amortización del inmovilizado", 5, -3000, -3000),
        _l(P, "PyG A.1)", "A.1) RESULTADO DE EXPLOTACIÓN", 5, 37000, 27000),
        _l(P, "PyG 14.", "14. Ingresos financieros", 5, 500, 400),
        _l(P, "PyG A.2)", "A.2) RESULTADO FINANCIERO", 5, 500, 400),
        _l(P, "PyG A.3)", "A.3) RESULTADO ANTES DE IMPUESTOS", 5, 37500, 27400),
        _l(P, "PyG 19.", "19. Impuestos sobre beneficios", 5, -8000, -6000),
        _l(P, "PyG A.4)", "A.4) RESULTADO DEL EJERCICIO", 5, 29500, 21400),
    ], "cuadros": [
        {"nota": "5", "pagina": 12, "cuadro": "Inmovilizado material", "concepto": "Coste, saldo final",
         "anio": 2025, "importe": 60000, "cuentas": ["211", "216"]},
        {"nota": "5", "pagina": 12, "cuadro": "Inmovilizado material", "concepto": "Coste, saldo inicial",
         "anio": 2024, "importe": 52000, "cuentas": ["21"]},
        {"nota": "5", "pagina": 12, "cuadro": "Inmovilizado material",
         "concepto": "Amortización acumulada, saldo final", "anio": 2025, "importe": -10000,
         "cuentas": ["281"]},
        {"nota": "5", "pagina": 12, "cuadro": "Inmovilizado material",
         "concepto": "Amortización acumulada, saldo inicial", "anio": 2024, "importe": 8000,
         "cuentas": ["2811"]},
        {"nota": "5", "pagina": 13, "cuadro": "Inmovilizado material (ejercicio anterior)",
         "concepto": "Coste, saldo inicial", "anio": 2023, "importe": 52000, "cuentas": ["21"]},
        {"nota": "5", "pagina": 13, "cuadro": "Mobiliario", "concepto": "Saldo final", "anio": 2025,
         "importe": 10000, "cuentas": ["21600"]},
        {"nota": "8", "pagina": 15, "cuadro": "Existencias", "concepto": "Total", "anio": 2025,
         "importe": 30000, "linea": "Activo B)I."},
        {"nota": "6", "pagina": 14, "cuadro": "Inversiones inmobiliarias", "concepto": "Saldo final",
         "anio": 2025, "importe": 700, "cuentas": ["229"]},
        {"nota": "5", "pagina": 13, "cuadro": "Inmovilizado material (dos ejercicios antes)",
         "concepto": "Coste, saldo inicial", "anio": 2022, "importe": 50000, "cuentas": ["21"]},
    ]}


def escribir_fixture(carpeta: Path, transcripcion: dict | None = None) -> dict:
    """Los cinco ficheros del cuadre en `carpeta`. Devuelve sus rutas."""
    rutas = {}
    for nombre, datos in (("estructura", estructura()), ("ejercicios", ejercicios()),
                          ("cuentas", cuentas()), ("ajustes", ajustes()),
                          ("cifras", transcripcion if transcripcion is not None else cifras())):
        r = carpeta / f"{nombre}.json"
        r.write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")
        rutas[nombre] = r
    return rutas


def ejecutar(carpeta: Path, transcripcion: dict | None = None, ir_t: str = "10000") -> tuple:
    """cuadrar_ccaa.py como lo lanza el skill: `python -I`, desde otra carpeta."""
    r = escribir_fixture(carpeta, transcripcion)
    salida = carpeta / "cuadre.json"
    orden = [sys.executable, "-I", str(AQUI / "cuadrar_ccaa.py")]
    for k in ("estructura", "ejercicios", "cuentas", "ajustes", "cifras"):
        orden += ["--" + k, str(r[k])]
    orden += ["--ir-t", ir_t, "--salida", str(salida)]
    p = subprocess.run(orden, capture_output=True, text=True, encoding="utf-8", cwd=tempfile.gettempdir(),
                       env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    res = json.loads(salida.read_text(encoding="utf-8")) if salida.exists() else None
    return p, res


# ── los casos ─────────────────────────────────────────────────────────────────

def _uno(lista, **filtro):
    halladas = [x for x in lista if all(x.get(k) == v for k, v in filtro.items())]
    return halladas[0] if len(halladas) == 1 else None


def _cuadrar(**cambios):
    datos = {"estructura": estructura(), "ejercicios": ejercicios(), "cuentas": cuentas(),
             "ajustes": ajustes(), "cifras": cifras(), "ir_t": IR_T}
    datos.update(cambios)
    return cuadrar(datos["estructura"], datos["ejercicios"], datos["cuentas"], datos["ajustes"],
                   datos["cifras"], datos["ir_t"])


def _con(lista, cuenta, ej="1", **campos):
    """Copia de las cuentas con una cambiada."""
    res = copy.deepcopy(lista)
    for c in res:
        if c["Cuenta"] == cuenta and c["CodigoAuditoria"] == ej:
            c.update(campos)
    return res


def _invalida(transcripcion) -> list:
    try:
        _cuadrar(cifras=transcripcion)
    except TranscripcionInvalida as e:
        return e.errores
    return []


def casos(tmp: Path):
    # piezas sueltas
    yield ("comparar: dentro de la tolerancia cuadra", lambda: comparar(100.4, 100.0, 1.0)[0] == CUADRA)
    yield ("comparar: mismo importe y signo contrario es SIGNO, no diferencia",
           lambda: comparar(60000, -60000, 1.0) == (SIGNO, 120000.0))
    yield ("comparar: en los cuadros cuenta el valor absoluto",
           lambda: comparar(-8000, -8000.4, 1.0, magnitud=True)[0] == CUADRA
           and comparar(8000, -8000, 1.0, magnitud=True)[0] == CUADRA)
    yield ("comparar: sin cifra en Gesia es SIN_DATO", lambda: comparar(1, None, 1.0) == (SIN_DATO, None))
    yield ("euros(): formato español con signo", lambda: euros(-1234567.8) == "-1.234.567,80")

    plan = Plan({"21": 60, "211": 50, "2110": 50, "216": 10, "21600001": 6, "21600002": 4, "28": -5})
    yield ("plan: el prefijo con cuenta propia toma esa cuenta", lambda: plan.suma(["21"]) == (60.0, ["21"]))
    yield ("plan: un prefijo dentro de otro no se cuenta dos veces",
           lambda: plan.suma(["21", "211"]) == (60.0, ["21"]))
    yield ("plan: sin cuenta propia, las mas altas que empiezan asi",
           lambda: plan.suma(["21600"]) == (10.0, ["21600001", "21600002"]))
    yield ("plan: sin ninguna cuenta, None", lambda: plan.suma(["229"]) == (None, []))
    con_propio = Plan({"216": 12, "2160": 12, "21600001": 6, "21600002": 4})
    yield ("plan: el ajuste apuntado a la cuenta (no a la subcuenta) es su importe propio",
           lambda: con_propio.propio("2160") == 2.0 and con_propio.propio("216") == 0.0)
    yield ("plan: un prefijo sin cuenta propia bajo una cuenta con ajuste lo avisa",
           lambda: con_propio.propio_encima(["21600"]) == [("2160", 2.0)]
           and con_propio.propio_encima(["2160"]) == [] and plan.propio_encima(["21600"]) == [])
    yield ("rotulo: el camino del balance y el numeral de la PyG, sin repetirlo",
           lambda: L.rotulo({"estado": "Balance", "codigo": "Activo A)I.1.", "mostrar": "1.",
                             "concepto": "Desarrollo"}) == "Activo A)I.1. Desarrollo"
           and L.rotulo({"estado": "Balance", "codigo": "Activo A)II.", "mostrar": "A)II.",
                         "concepto": "II. Inmovilizado material"}) == "Activo A)II. Inmovilizado material"
           and L.rotulo({"estado": "PyG", "codigo": "Ingresos B)4.", "mostrar": "4.",
                         "concepto": "Aprovisionamientos"}) == "PyG 4. Aprovisionamientos"
           and L.rotulo({"estado": "Balance", "codigo": "Activo TG)", "mostrar": "",
                         "concepto": "TOTAL ACTIVO"}) == "Activo TOTAL ACTIVO")
    cab = estructura() + [_est("Ingresos A)", "PyG", "", "I", "False", -27450, -21400,
                               "OPERACIONES INTERRUMPIDAS", "B", CodigoEpigrafe="0", CodigoOrdenI="0")]
    yield ("las cabeceras de seccion de la PyG (epigrafe 0) no se pueden transcribir",
           lambda: any("cabecera de sección" in e for e in L.validar(
               {"unidad": "euros", "estados": [_l("PyG", "Ingresos A)", "B) OPERACIONES INTERRUMPIDAS",
                                                  5, 0, 0)], "cuadros": []}, Estructura(cab))))
    # la 129: Gesia le suma el efecto de los ajustes de la PyG a sus apuntes directos
    act129 = [{"Cuenta": "129", "SaldoAj": 150.0, "SaldoRec": 0}, {"Cuenta": "6810", "SaldoAj": 50.0,
                                                                   "SaldoRec": 0},
              {"Cuenta": "2811", "SaldoAj": -50.0, "SaldoRec": 0}, {"Cuenta": "1130", "SaldoAj": -100.0,
                                                                    "SaldoRec": 0}]
    aj129 = [{"Cuenta": "129", "Aprobado": "True", "Debe": 100, "Haber": 0},
             {"Cuenta": "1130", "Aprobado": "True", "Debe": 0, "Haber": 100},
             {"Cuenta": "6810", "Aprobado": "True", "Debe": 50, "Haber": 0},
             {"Cuenta": "2811", "Aprobado": "True", "Debe": 0, "Haber": 50}]
    yield ("ajustes: la 129 lleva sus apuntes mas el efecto de los de la PyG, y casa",
           lambda: L.ajustes_aprobados(act129, aj129)["comprobacion"].startswith("El saldo auditado recoge"))

    yield ("presentada: el epigrafe sin desglosar en el PDF presenta sus partidas",
           lambda: Estructura.presentada("Activo B)II.1.", {"Activo B)", "Activo B)II."}))
    yield ("presentada: el total desglosado no tapa la partida que falta",
           lambda: not Estructura.presentada("Activo B)V.", {"Activo B)", "Activo B)I.", "Activo B)VI."}))
    yield ("presentada: un desglose transcrito presenta su epigrafe",
           lambda: Estructura.presentada("Activo B)II.", {"Activo B)II.1."}))
    yield ("presentada: «A)I.» no abarca «A)II.»", lambda: not Estructura.presentada("Activo A)II.", {"Activo A)I."}))

    est = Estructura(estructura())
    yield ("subtotal de la PyG por bloque: el resultado financiero son las lineas desde el anterior",
           lambda: [h["CodigoCCAA"] for h in est.componentes(est.fila("PyG A.2)"), ["1", "2"])] == ["PyG 14."])
    yield ("subtotal de la PyG acumulado: el resultado antes de impuestos son todas las anteriores",
           lambda: len(est.componentes(est.fila("PyG A.3)"), ["1", "2"])) == 4)
    yield ("total del balance sin prefijo: todo su lado",
           lambda: len(est.componentes(est.fila("Activo TA"), ["1", "2"])) == 8)

    # el cuadre entero, en el expediente sintetico
    res = _cuadrar()
    est_ = res["estados"]
    yield ("el cuadre se hace", lambda: res["estado"] == "realizado")
    yield ("con el contrato comprobado: balance, lineas, cadena del saldo y ajustes aprobados",
           lambda: len(res["comprobaciones"]) == 4 and not res["avisos"])
    yield ("el inmovilizado material de 2025 difiere en el ajuste no recogido, y coincide con el cliente",
           lambda: (_uno(est_, codigo="Activo A)II.", anio="2025") or {}).get("diferencia") == 2050.0
           and _uno(est_, codigo="Activo A)II.", anio="2025").get("coincide_cliente") is True)
    yield ("y el de 2024 cuadra", lambda: _uno(est_, codigo="Activo A)II.", anio="2024")["clase"] == CUADRA)
    yield ("los totales del balance tambien se explican por el cliente (por prefijo y por lado)",
           lambda: all(_uno(est_, codigo=c, anio="2025").get("coincide_cliente")
                       for c in ("Activo A)", "Activo TA", "Pasivo A)", "Pasivo TP", "Pasivo A)I.7.")))
    yield ("los subtotales de la PyG tambien: bloque y acumulado",
           lambda: all(_uno(est_, codigo=c, anio="2025").get("coincide_cliente")
                       for c in ("PyG A.1)", "PyG A.3)", "PyG A.4)", "PyG 8.")))
    yield ("el resultado financiero, que no toca el ajuste, cuadra",
           lambda: _uno(est_, codigo="PyG A.2)", anio="2025")["clase"] == CUADRA)
    yield ("el efectivo difiere en 1.000 y no lo explica el cliente",
           lambda: _uno(est_, codigo="Activo B)VI.", anio="2025")["diferencia"] == 1000.0
           and _uno(est_, codigo="Activo B)VI.", anio="2025").get("coincide_cliente") is False)
    yield ("la inversion financiera con saldo que el PDF no presenta sale como no presentada",
           lambda: [(x["codigo"], x["anio"], x["gesia"]) for x in res["no_presentadas"]]
           == [("Activo B)V.", "2025", 1000.0)])
    yield ("las partidas de deudores, presentadas agregadas, no salen como no presentadas",
           lambda: not any(x["codigo"].startswith("Activo B)II.") for x in res["no_presentadas"]))
    yield ("los aprovisionamientos sin parentesis: solo el signo",
           lambda: _uno(est_, codigo="PyG 4.", anio="2025")["clase"] == SIGNO
           and _uno(est_, codigo="PyG 4.", anio="2024")["clase"] == CUADRA)
    yield ("los ingresos se presentan en positivo y cuadran",
           lambda: _uno(est_, codigo="PyG 1.", anio="2025")["clase"] == CUADRA)
    yield ("tres euros de diferencia: probable redondeo y trivial, pero se lista",
           lambda: _uno(est_, codigo="Pasivo C)V.", anio="2024")["clase"] == DIFERENCIA
           and _uno(est_, codigo="Pasivo C)V.", anio="2024")["redondeo"] is True
           and _uno(est_, codigo="Pasivo C)V.", anio="2024")["trivial"] is True)
    yield ("2.050 no es trivial con una IR de 10.000",
           lambda: _uno(est_, codigo="Activo A)II.", anio="2025")["trivial"] is False)
    yield ("en 2024 no se busca el saldo del cliente: no existe de ese ejercicio",
           lambda: "cliente" not in _uno(est_, codigo="Pasivo C)V.", anio="2024"))
    yield ("la linea sin equivalente en Gesia sale aparte, y no en el ejercicio en que va a cero",
           lambda: [(x["anio"], x["pdf"]) for x in res["sin_correspondencia"]] == [("2025", 150.0)])
    yield ("el resumen cuenta las diferencias que explica el cliente",
           lambda: res["resumen"]["estados"]["cliente"] == 10 and res["resumen"]["cuadros"]["cliente"] == 1)

    cu = res["cuadros"]
    yield ("cuadro: coste final por cuentas exactas, cuadra",
           lambda: _uno(cu, concepto="Coste, saldo final")["clase"] == CUADRA)
    yield ("cuadro: saldo inicial contra el cierre del ejercicio anterior, cuadra",
           lambda: _uno(cu, concepto="Coste, saldo inicial", anio="2024")["clase"] == CUADRA)
    yield ("cuadro: amortizacion sin el ajuste, difiere y coincide con el cliente",
           lambda: _uno(cu, concepto="Amortización acumulada, saldo final")["diferencia"] == -2050.0
           and _uno(cu, concepto="Amortización acumulada, saldo final")["coincide_cliente"] is True)
    yield ("cuadro: amortizacion inicial en positivo contra una cuenta acreedora, cuadra",
           lambda: _uno(cu, concepto="Amortización acumulada, saldo inicial")["clase"] == CUADRA)
    yield ("cuadro: dos ejercicios atras, sin cuenta agregada, suma las de detalle",
           lambda: _uno(cu, cuadro="Inmovilizado material (ejercicio anterior)")["clase"] == CUADRA)
    yield ("cuadro: prefijo sin cuenta propia, suma las subcuentas",
           lambda: _uno(cu, cuadro="Mobiliario")["clase"] == CUADRA)
    yield ("cuadro: por linea de Gesia, cuadra", lambda: _uno(cu, cuadro="Existencias")["clase"] == CUADRA)
    yield ("cuadro: cuentas que no existen, sin dato y dicho",
           lambda: _uno(cu, cuadro="Inversiones inmobiliarias")["clase"] == SIN_DATO
           and "ninguna cuenta" in _uno(cu, cuadro="Inversiones inmobiliarias")["aviso"])
    yield ("cuadro: un ejercicio que el expediente no tiene, sin dato y dicho",
           lambda: _uno(cu, cuadro="Inmovilizado material (dos ejercicios antes)")["clase"] == SIN_DATO
           and "no tiene el ejercicio 2022" in _uno(cu, cuadro="Inmovilizado material (dos ejercicios antes)")["aviso"])
    yield ("el resumen cuenta lo mismo que las listas",
           lambda: res["resumen"]["estados"]["comparadas"] == len(est_)
           and res["resumen"]["no_presentadas"] == 1)

    # unidades
    en_miles = cifras()
    en_miles["unidad"] = "miles"
    for e in en_miles["estados"]:
        e["importes"] = {k: round(v / 1000, 0) for k, v in e["importes"].items()}
    en_miles["cuadros"] = []
    rm = _cuadrar(cifras=en_miles)
    yield ("en miles: 48.750 presentado como 49 cuadra con tolerancia de mil",
           lambda: _uno(rm["estados"], codigo="Activo A)", anio="2024")["clase"] == CUADRA
           and rm["tolerancia"] == 1000.0)

    # una linea del PDF que es la suma de varias de Gesia (PYME contra normal)
    suma = cifras()
    for e in suma["estados"]:
        if e["codigo"] == "Activo B)II.":
            e["codigo"] = ["Activo B)II.1.", "Activo B)II.2."]
    suma["cuadros"] = [{"nota": "8", "pagina": 15, "cuadro": "Deudores", "concepto": "Total", "anio": 2025,
                        "importe": 25000, "linea": ["Activo B)II.1.", "Activo B)II.2."]}]
    rs = _cuadrar(cifras=suma)
    yield ("una linea del PDF puede ser la suma de varias de Gesia, y cuadra",
           lambda: _uno(rs["estados"], codigo="Activo B)II.1. + Activo B)II.2.", anio="2025")["clase"] == CUADRA
           and _uno(rs["estados"], codigo="Activo B)II.1. + Activo B)II.2.", anio="2025")["rotulo"]
           == "Activo II. Deudores comerciales y otras cuentas a cobrar (líneas B)II.1. + B)II.2.)"
           and rs["cuadros"][0]["clase"] == CUADRA and rs["cuadros"][0]["referencia"].startswith("líneas "))
    yield ("y sus partidas cuentan como presentadas",
           lambda: not any(x["codigo"].startswith("Activo B)II.") for x in rs["no_presentadas"]))
    yield ("transcripcion: el mismo codigo en dos listas es un error",
           lambda: any("ya lo lleva" in e for e in L.validar(
               {"unidad": "euros", "estados": [_l("Balance", ["Activo B)II.1."], "x", 3, 1, 1),
                                               _l("Balance", ["Activo B)II.1.", "Activo B)II.2."], "y", 3, 1, 1)],
                "cuadros": []}, Estructura(estructura()))))

    # dos lineas con la misma diferencia y signo contrario: clasificacion entre lineas
    clasif = cifras()
    for e in clasif["estados"]:
        if e["codigo"] == "Activo B)II.":
            e["codigo"] = "Activo B)II.1."
            e["importes"] = {"2025": 21000, "2024": 15000}
    clasif["estados"].append(_l("Balance", "Activo B)II.2.", "Otros deudores", 3, 4000, 4000))
    rcl = _cuadrar(cifras=clasif)
    yield ("la misma diferencia con signo contrario en dos lineas se marca como compensada",
           lambda: _uno(rcl["estados"], codigo="Activo B)II.1.", anio="2025")["compensa"]
           == "Activo B)II.2. Otros deudores"
           and "se compensa con" in L.observaciones(_uno(rcl["estados"], codigo="Activo B)II.2.", anio="2025")))
    yield ("y la que no tiene pareja no", lambda: "compensa" not in _uno(res["estados"], codigo="Activo B)VI.",
                                                                     anio="2025"))

    # la otra mitad sin presentar: el PDF suma en clientes los otros deudores y no presenta la linea
    junto = cifras()
    for e in junto["estados"]:
        if e["codigo"] == "Activo B)II.":
            e["codigo"] = "Activo B)II.1."
            e["importes"] = {"2025": 25000, "2024": 19000}
    rjt = _cuadrar(cifras=junto)
    yield ("una diferencia igual al saldo de una linea no presentada del mismo epigrafe se relaciona",
           lambda: _uno(rjt["estados"], codigo="Activo B)II.1.", anio="2025").get("recoge")
           == "Activo B)II.2. Otros deudores"
           and _uno(rjt["no_presentadas"], codigo="Activo B)II.2.", anio="2025").get("presentada_en")
           and "que las cuentas anuales no presentan" in L.observaciones(
               _uno(rjt["estados"], codigo="Activo B)II.1.", anio="2025"))
           and "lo presentan en esa línea" in L.observaciones(
               _uno(rjt["no_presentadas"], codigo="Activo B)II.2.", anio="2024")))
    yield ("pero no con otro epigrafe: el efectivo no recoge las inversiones a corto del mismo importe",
           lambda: _uno(res["estados"], codigo="Activo B)VI.", anio="2025")["diferencia"] == 1000
           and _uno(res["no_presentadas"], codigo="Activo B)V.", anio="2025")["gesia"] == 1000
           and "recoge" not in _uno(res["estados"], codigo="Activo B)VI.", anio="2025")
           and "presentada_en" not in _uno(res["no_presentadas"], codigo="Activo B)V.", anio="2025"))
    yield ("el epigrafe de una linea es su numeral de primer nivel, en el balance y en la PyG",
           lambda: L.epigrafe("Ingresos B)14.a)1.") == "Ingresos B)14."
           and L.epigrafe("Ingresos B)14.b)") == "Ingresos B)14."
           and L.epigrafe("Activo B)III.1.") == "Activo B)III."
           and L.epigrafe("Pasivo A)A-1)I.") == "Pasivo A)A-1)I."
           and L.epigrafe("Activo B)II.1. + Activo B)II.2.") == "Activo B)II."
           and L.epigrafe("Activo TA") == "Activo TA" and L.epigrafe("Ingresos A)") == "Ingresos A)")
    yield ("el rotulo de una sublinea de la PyG lleva el numeral entero, no solo el ultimo nivel",
           lambda: L.rotulo({"estado": "PyG", "codigo": "Ingresos B)14.a)1.", "mostrar": "1.",
                             "concepto": "En empresas del grupo y asociadas"})
           == "PyG 14.a)1. En empresas del grupo y asociadas")

    # lo que el expediente no permite
    yield ("sin el año del ejercicio en curso, no se cuadra",
           lambda: _cuadrar(ejercicios=ejercicios()[1:])["estado"] == "no_realizado")
    descuadrado = estructura()
    for f in descuadrado:
        if f["CodigoCCAA"] == "Activo B)VI.":
            f["SaldoAuditoria1"] = 9100
    rd = _cuadrar(estructura=descuadrado)
    yield ("balance de Gesia descuadrado: no se cuadra, y se dice por cuanto",
           lambda: rd["estado"] == "no_realizado" and "no cuadra" in rd["motivo"] and "100,00" in rd["motivo"])
    rancia = estructura()
    for f in rancia:
        if f["CodigoCCAA"] == "Activo A)II.":
            f["SaldoAuditoria1"] = 47000
        if f["CodigoCCAA"] == "Activo B)VI.":
            f["SaldoAuditoria1"] = 9950
    rr = _cuadrar(estructura=rancia)
    yield ("estados sin recalcular (lineas que no valen sus cuentas): no se cuadra",
           lambda: rr["estado"] == "no_realizado" and "no ha recalculado" in rr["motivo"])
    con_no_aprob = _con(_con(cuentas(), "6940", SaldoAuditoria=1500, SaldoAj=1500, SaldoCliente=0),
                        "4900", SaldoAuditoria=-1500, SaldoAj=-1500, SaldoCliente=0)
    rna = _cuadrar(cuentas=con_no_aprob)
    yield ("saldo auditado con ajustes sin aprobar: no se cuadra",
           lambda: rna["estado"] == "no_realizado" and "sin aprobar" in rna["motivo"])
    raro = _con(cuentas(), "6810", SaldoAj=2000, SaldoCliente=3050)
    rx = _cuadrar(cuentas=raro)
    yield ("ajustes que no casan con los asientos: se cuadra, con aviso",
           lambda: rx["estado"] == "realizado" and any("No se ha podido comprobar" in a for a in rx["avisos"]))
    cadena = _con(cuentas(), "3000", SaldoCliente=29000)
    rc = _cuadrar(cuentas=cadena)
    yield ("cadena del saldo rota: se cuadra sin explicar por el cliente, con aviso",
           lambda: rc["estado"] == "realizado" and any("cliente + ajustes" in a for a in rc["avisos"])
           and "coincide_cliente" not in _uno(rc["estados"], codigo="Activo A)II.", anio="2025"))
    yield ("y el aviso da las cifras de la cuenta y los apuntes del auditor que hay",
           lambda: any("3000: auditado 30.000,00, cliente + ajustes + reclasificaciones 29.000,00" in a
                       and "suman 4 apuntes" in a for a in rc["avisos"]))
    rc0 = _cuadrar(cuentas=cadena, ajustes=[])
    yield ("sin ningun asiento del auditor, el aviso lo dice",
           lambda: any("no tiene ningún asiento de ajuste ni de reclasificación" in a for a in rc0["avisos"]))
    sin_ir = _cuadrar(ir_t=None)
    yield ("sin importancia relativa: sin marca de trivial, con aviso",
           lambda: "trivial" not in _uno(sin_ir["estados"], codigo="Activo A)II.", anio="2025")
           and any("importancia relativa" in a for a in sin_ir["avisos"]))
    sin_ajustes = cuentas()
    for cta_, cli_ in (("6810", 5050), ("2811", -12050), ("281", -12050), ("28", -12250), ("2", 48750),
                       ("1290", -27450)):
        sin_ajustes = _con(sin_ajustes, cta_, SaldoAj=0, SaldoCliente=cli_)
    sin_aj = _cuadrar(ajustes=[], cuentas=sin_ajustes)
    yield ("sin asientos de ajuste ni ajustes, se cuadra sin aviso",
           lambda: sin_aj["estado"] == "realizado"
           and any("no tiene asientos de ajuste" in c for c in sin_aj["comprobaciones"]))

    # la transcripcion que no vale
    def con(f):
        t = cifras()
        f(t)
        return t
    yield ("transcripcion: codigo inventado", lambda: any("no es de ninguna línea" in e for e in _invalida(
        con(lambda t: t["estados"][0].update(codigo="Activo Z)")))))
    yield ("transcripcion: el mismo codigo dos veces", lambda: any("ya lo lleva" in e for e in _invalida(
        con(lambda t: t["estados"][2].update(codigo="Activo A)I.")))))
    yield ("transcripcion: un codigo de la PyG marcado como balance", lambda: any("es de PyG" in e for e in _invalida(
        con(lambda t: t["estados"][0].update(codigo="PyG 1.")))))
    yield ("transcripcion: importe en texto", lambda: any("tiene que ser un número" in e for e in _invalida(
        con(lambda t: t["estados"][1]["importes"].update({"2025": "800,00"})))))
    yield ("transcripcion: unidad desconocida", lambda: any("«unidad»" in e for e in _invalida(
        con(lambda t: t.update(unidad="eur")))))
    yield ("transcripcion: cuadro con cuentas y linea a la vez", lambda: any("una de las dos" in e for e in _invalida(
        con(lambda t: t["cuadros"][0].update(linea="Activo B)I.")))))
    yield ("transcripcion: cuadro sin año de cierre", lambda: any("«anio»" in e for e in _invalida(
        con(lambda t: t["cuadros"][0].update(anio="31/12/2025")))))

    # el script, como lo lanza el skill
    bien = tmp / "bien"
    bien.mkdir()
    p, salida = ejecutar(bien)
    yield ("cuadrar_ccaa.py arranca con python -I desde otra carpeta y termina en 0",
           lambda: p.returncode == 0 and salida and salida["estado"] == "realizado")
    yield ("y en pantalla lista las diferencias, con la del cliente explicada",
           lambda: "DIFERENCIAS EN LOS ESTADOS" in p.stdout and "coincide con el saldo del cliente" in p.stdout)
    yield ("cuadre.json es JSON estricto (sin NaN)",
           lambda: json.loads((bien / "cuadre.json").read_text(encoding="utf-8"),
                              parse_constant=lambda c: (_ for _ in ()).throw(ValueError(c))) is not None)
    mala = tmp / "mala"
    mala.mkdir()
    t = cifras()
    t["estados"][0]["codigo"] = "Activo Z)"
    pm, sm = ejecutar(mala, t)
    yield ("transcripcion mala: salida 3 y no escribe nada",
           lambda: pm.returncode == 3 and sm is None and "CORRIGE LA TRANSCRIPCIÓN" in pm.stderr)
    nr = tmp / "nr"
    nr.mkdir()
    pn, _ = ejecutar(nr, ir_t="")
    yield ("sin --ir-t: salida 1, por el aviso", lambda: pn.returncode == 1 and "AVISOS" in pn.stdout)

    # Con la pantalla cerrada antes de tiempo (`| head`): el cuadre se escribe, sale con su codigo
    # de siempre y sin traceback (registro del 05/12/2026). La tuberia se cierra antes de que el
    # script escriba nada, asi que la primera escritura falla seguro.
    tub = tmp / "tuberia"
    tub.mkdir()
    r = escribir_fixture(tub, None)
    orden = [sys.executable, "-I", str(AQUI / "cuadrar_ccaa.py")]
    for k in ("estructura", "ejercicios", "cuentas", "ajustes", "cifras"):
        orden += ["--" + k, str(r[k])]
    orden += ["--ir-t", "10000", "--salida", str(tub / "cuadre.json")]
    pt = subprocess.Popen(orden, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=tempfile.gettempdir(),
                          env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    pt.stdout.close()
    err_t = pt.stderr.read().decode("utf-8", "replace")
    pt.wait()
    # sin el arreglo: salida 120 y «OSError: [Errno 22]» en Windows, BrokenPipeError en Linux
    yield ("con la tuberia cerrada (| head): cuadre escrito, salida 0 y sin error",
           lambda: pt.returncode == 0 and (tub / "cuadre.json").exists() and "Error" not in err_t)


def main() -> int:
    salida_utf8()
    fallos = 0
    with tempfile.TemporaryDirectory(prefix="probar_cuadre_") as tmp:
        for nombre, prueba in casos(Path(tmp)):
            try:
                bien = bool(prueba())
            except Exception as exc:                       # noqa: BLE001
                bien, nombre = False, nombre + "  [" + type(exc).__name__ + ": " + str(exc)[:100] + "]"
            print(("  ok   " if bien else "  FALLA ") + nombre)
            fallos += 0 if bien else 1
    print("\n" + ("Todo bien." if not fallos else str(fallos) + " comprobación(es) fallan."))
    return 0 if not fallos else 1


if __name__ == "__main__":
    sys.exit(main())
