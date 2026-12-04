"""El apartado «Incorrecciones» del papel de la memoria y su anexo, a partir de cuadre.json.

Lo usa generar_papel.py. Va aparte para que cuadrar_ccaa.py no dependa de python-docx: el
cuadre se calcula y se relee en pantalla antes de que exista ningun Word.

Describe, no dictamina (regla 2 del proyecto): cada linea es una DIFERENCIA entre dos cifras,
con lo que la explica o la situa. Si es una incorreccion lo decide el auditor, y el apartado
lo dice antes de la primera tabla.
"""

from __future__ import annotations

from docx.shared import Pt

from lib_cuadre import (
    CUADRA,
    DIFERENCIA,
    SIGNO,
    SIN_DATO,
    TRIVIAL_SOBRE_IR,
    euros,
    observaciones,
    redondear,
    rotulo,
)

TITULO = "Incorrecciones"
TITULO_ANEXO = "Anexo: cuadre de las cuentas anuales con el expediente, línea a línea"

ENTRADILLA = (
    "Las cifras de las cuentas anuales del cliente, comparadas con el saldo auditado del "
    "expediente: el del cliente con los ajustes y las reclasificaciones aprobados. Cada línea es "
    "una diferencia entre dos cifras; si constituye una incorrección lo decide el auditor. Las "
    "cifras del PDF las ha transcrito la herramienta: antes de tratar una diferencia, compruébala "
    "en la página citada."
)

RESULTADO = {CUADRA: "Cuadra", DIFERENCIA: "Difiere", SIGNO: "Solo el signo", SIN_DATO: "Sin dato"}

# Lo que el cuadre dice del expediente o de su entrada -un aviso de cuadrar_ccaa.py, un cuadre
# que no se ha podido hacer- no se arregla regenerando el papel: se traslada al auditor. Va con
# esta marca y no con «ATENCIÓN», que queda para lo que si obliga a corregir el papel (registro
# del 04/12/2026: un aviso de saldos del expediente salia como ATENCIÓN y el SKILL.md mandaba
# regenerar).
AVISO_CUADRE = "Aviso del cuadre, para el auditor: "


def _p(doc, texto: str, cursiva: bool = False, tam: int = 10):
    p = doc.add_paragraph()
    r = p.add_run(texto)
    r.italic = cursiva
    r.font.size = Pt(tam)
    return p


def _tabla(doc, cabecera: tuple, filas: list):
    """La letra de las tablas la pone generar_papel.py al final, igual para todas."""
    t = doc.add_table(rows=1, cols=len(cabecera))
    t.style = "Light Grid Accent 1"
    for i, c in enumerate(cabecera):
        t.rows[0].cells[i].text = c
    for f in filas:
        celdas = t.add_row().cells
        for i, v in enumerate(f):
            celdas[i].text = "" if v is None else str(v)
    return t


def _linea(x: dict) -> str:
    return rotulo(x)


def _cuantas(n: int, de: int) -> str:
    return "Todas" if n == de else f"{n} de las {de}"


def _pagina(x: dict) -> str:
    return f"p. {x['pagina']}" if x.get("pagina") else ""


def resumen_ficha(cuadre: dict | None) -> str:
    """Una linea para la ficha de cabecera del papel."""
    if cuadre is None:
        return "No hecho en esta ejecución"
    if cuadre.get("estado") != "realizado":
        return "No realizado: " + cuadre.get("motivo", "")
    r = cuadre["resumen"]
    return (f"Diferencias en los estados: {r['estados'][DIFERENCIA]}; de signo: {r['estados'][SIGNO]}; "
            f"en los cuadros de la memoria: {r['cuadros'][DIFERENCIA]}; líneas con saldo no "
            f"presentadas: {r['no_presentadas']}")


def apartado(doc, cuadre: dict | None) -> None:
    """El apartado «Incorrecciones»: solo lo que no cuadra, y cuanto cuadra."""
    doc.add_heading(TITULO, level=1)
    _p(doc, ENTRADILLA, cursiva=True, tam=9)
    if cuadre is None:
        _p(doc, "En esta ejecución no se ha hecho el cuadre de las cifras de las cuentas anuales con "
                "el expediente.")
        return
    if cuadre.get("estado") != "realizado":
        _p(doc, "No se ha podido hacer el cuadre: " + cuadre.get("motivo", "") + ".")
        for av in cuadre.get("avisos", []):
            doc.add_paragraph(av, style="List Bullet")
        return

    ficha = doc.add_table(rows=0, cols=2)
    ficha.style = "Light Grid Accent 1"
    unidades = {"centimos": "euros, con céntimos", "euros": "euros, sin céntimos", "miles": "miles de euros"}
    trivial = cuadre.get("trivial")
    for etiqueta, valor in (
            ("Cifras del PDF en", unidades.get(cuadre["unidad"], cuadre["unidad"])),
            ("Tolerancia por redondeo", euros(cuadre["tolerancia"]) + " €"),
            ("Umbral de trivialidad",
             (euros(trivial) + f" € ({int(TRIVIAL_SOBRE_IR * 100)} % de la importancia relativa de "
              f"trabajo, {euros(cuadre.get('ir_t'))} €). Marca las diferencias, no las filtra")
             if trivial is not None else "no indicado: las diferencias no se marcan"),
            ("Ejercicios comparados", ", ".join(cuadre.get("anios_pdf", []))),
            ("Cifra de Gesia", "SaldoAuditoria: saldo del cliente más ajustes y reclasificaciones "
                               "aprobados, con el signo con que lo presentan las cuentas anuales")):
        c = ficha.add_row().cells
        c[0].text, c[1].text = etiqueta, valor

    r = cuadre["resumen"]
    estados = cuadre["estados"]
    doc.add_heading("Balance y cuenta de pérdidas y ganancias", level=2)
    e = r["estados"]
    _p(doc, f"Cifras comparadas: {e['comparadas']}. Cuadran: {e[CUADRA]}. Difieren: {e[DIFERENCIA]}. "
            f"Coinciden en importe y difieren en el signo: {e[SIGNO]}. Sin dato en el expediente: "
            f"{e[SIN_DATO]}. El detalle de todas, en el anexo."
            + (f" {_cuantas(e.get('cliente', 0), e[DIFERENCIA])} coinciden con el saldo del cliente antes "
               "de ajustes: son ajustes o reclasificaciones aprobados que las cuentas anuales no "
               "recogen, y un mismo ajuste se repite en cada subtotal y total que lo arrastra."
               if e.get("cliente") else ""))
    difs = [x for x in estados if x["clase"] == DIFERENCIA]
    if difs:
        _tabla(doc, ("Línea", "Ejercicio", "Cuentas anuales", "Gesia", "Diferencia", "Observaciones"),
               [(_linea(x), x["anio"], f"{euros(x['pdf'])} ({_pagina(x)})", euros(x["gesia"]),
                 euros(x["diferencia"]), observaciones(x)) for x in difs])
    signo = [x for x in estados if x["clase"] == SIGNO]
    if signo:
        _p(doc, f"Coinciden en importe y difieren en el signo ({len(signo)}):", tam=9)
        _tabla(doc, ("Línea", "Ejercicio", "Cuentas anuales", "Gesia"),
               [(_linea(x), x["anio"], f"{euros(x['pdf'])} ({_pagina(x)})", euros(x["gesia"])) for x in signo])
    if cuadre["no_presentadas"]:
        _p(doc, f"Con saldo en el expediente y no presentadas en las cuentas anuales "
                f"({len(cuadre['no_presentadas'])}):", tam=9)
        _tabla(doc, ("Línea", "Ejercicio", "Gesia", "Observaciones"),
               [(_linea(x), x["anio"], euros(x["gesia"]), observaciones(x)) for x in cuadre["no_presentadas"]])
    if cuadre["sin_correspondencia"]:
        _p(doc, f"Líneas de las cuentas anuales sin correspondencia en el expediente "
                f"({len(cuadre['sin_correspondencia'])}):", tam=9)
        _tabla(doc, ("Línea del PDF", "Ejercicio", "Cuentas anuales"),
               [(f"{x['estado']} · {x['texto']}", x["anio"], f"{euros(x['pdf'])} ({_pagina(x)})")
                for x in cuadre["sin_correspondencia"]])
    if not (difs or signo or cuadre["no_presentadas"] or cuadre["sin_correspondencia"]):
        _p(doc, "Ninguna diferencia.")

    doc.add_heading("Cuadros de la memoria", level=2)
    c = r["cuadros"]
    if not c["comparadas"]:
        _p(doc, "No se ha comparado ninguna cifra de los cuadros de la memoria.")
    else:
        _p(doc, f"Saldos iniciales y finales comparados: {c['comparadas']}. Cuadran: {c[CUADRA]}. "
                f"Difieren: {c[DIFERENCIA]}. Sin dato en el expediente: {c[SIN_DATO]}. Se comparan en "
                "valor absoluto. Las cuentas de Gesia con que se compara cada cifra las ha propuesto la "
                "herramienta y figuran en la tabla.")
        cdifs = [x for x in cuadre["cuadros"] if x["clase"] == DIFERENCIA]
        if cdifs:
            _tabla(doc, ("Nota", "Cuadro y concepto", "Cierre", "Memoria", "Gesia", "Diferencia",
                         "Observaciones"),
                   [(f"{x['nota']} ({_pagina(x)})", f"{x['cuadro']} · {x['concepto']}", x["anio"],
                     euros(x["pdf"]), f"{euros(x['gesia'])} ({x['referencia']})", euros(x["diferencia"]),
                     observaciones(x)) for x in cdifs])
        sin = [x for x in cuadre["cuadros"] if x["clase"] == SIN_DATO]
        if sin:
            _p(doc, f"Sin dato en el expediente ({len(sin)}):", tam=9)
            _tabla(doc, ("Nota", "Cuadro y concepto", "Cierre", "Memoria", "Motivo"),
                   [(f"{x['nota']} ({_pagina(x)})", f"{x['cuadro']} · {x['concepto']}", x["anio"],
                     euros(x["pdf"]), x.get("aviso", "")) for x in sin])

    if cuadre.get("avisos"):
        doc.add_heading("Avisos del cuadre", level=2)
        for av in cuadre["avisos"]:
            doc.add_paragraph(av, style="List Bullet")


def anexo(doc, cuadre: dict | None) -> None:
    """Todas las cifras comparadas, cuadren o no. Solo si el cuadre se hizo."""
    if not cuadre or cuadre.get("estado") != "realizado":
        return
    doc.add_heading(TITULO_ANEXO, level=1)
    doc.add_heading("Balance y cuenta de pérdidas y ganancias", level=2)
    _tabla(doc, ("Línea de Gesia", "Rótulo en el PDF", "Ejercicio", "Cuentas anuales", "Gesia",
                 "Diferencia", "Resultado"),
           [(_linea(x), f"{x['texto']} ({_pagina(x)})", x["anio"], euros(x["pdf"]), euros(x["gesia"]),
             euros(x["diferencia"]), RESULTADO[x["clase"]]) for x in cuadre["estados"]])
    if cuadre["cuadros"]:
        doc.add_heading("Cuadros de la memoria", level=2)
        _tabla(doc, ("Nota", "Cuadro y concepto", "Cierre", "Memoria", "Correspondencia en Gesia", "Gesia",
                     "Diferencia", "Resultado"),
               [(f"{x['nota']} ({_pagina(x)})", f"{x['cuadro']} · {x['concepto']}", x["anio"],
                 euros(x["pdf"]), x.get("referencia", ""), euros(x["gesia"]), euros(x["diferencia"]),
                 RESULTADO[x["clase"]]) for x in cuadre["cuadros"]])


def _resta_bien(x: dict, magnitud: bool) -> bool:
    if x.get("gesia") is None or x.get("diferencia") is None:
        return x["clase"] == SIN_DATO
    esperado = (abs(x["pdf"]) - abs(x["gesia"])) if magnitud else (x["pdf"] - x["gesia"])
    return abs(redondear(esperado) - x["diferencia"]) <= 0.005


def comprobaciones(cuadre: dict | None) -> list:
    """Lo que el papel puede afirmar del cuadre, para el bloque de uso de IA. Con ATENCIÓN lo
    que obliga a corregir el papel; con AVISO_CUADRE lo que dice el cuadre del expediente, que
    se traslada. Las del contrato las hizo cuadrar_ccaa.py y se citan como suyas; las de la resta
    se comprueban aqui, sobre las cifras que lleva el papel."""
    if cuadre is None:
        return ["ATENCIÓN: no se ha hecho el cuadre de las cifras de las cuentas anuales con el "
                "expediente: no se indicó al generar el papel."]
    if cuadre.get("estado") != "realizado":
        return [AVISO_CUADRE + "el cuadre de las cifras de las cuentas anuales con el expediente no "
                "se ha podido hacer: " + cuadre.get("motivo", "") + "."]
    salida = ["Comprobado al cuadrar: " + c[0].lower() + c[1:] for c in cuadre.get("comprobaciones", [])]
    mal = ([_linea(x) + " " + x["anio"] for x in cuadre["estados"] if not _resta_bien(x, False)]
           + [x["cuadro"] + " " + x["anio"] for x in cuadre["cuadros"] if not _resta_bien(x, True)])
    n = len(cuadre["estados"]) + len(cuadre["cuadros"])
    salida.append(f"En las {n} cifras comparadas, la diferencia es la resta de las dos cifras que "
                  "muestra el papel." if not mal else
                  "ATENCIÓN: hay diferencias del cuadre que no son la resta de las dos cifras que muestra "
                  "el papel: " + ", ".join(mal[:6]) + ".")
    salida += [AVISO_CUADRE + av[0].lower() + av[1:] for av in cuadre.get("avisos", []) if av]
    return salida
