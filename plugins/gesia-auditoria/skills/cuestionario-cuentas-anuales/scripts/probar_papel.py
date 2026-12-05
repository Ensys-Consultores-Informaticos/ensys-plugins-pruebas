"""Arnes del papel de trabajo y del Excel de importacion. No necesita Gesia, ni red, ni PDF.

    python probar_papel.py
    python probar_papel.py --papel "<expediente>/AsistenteIA/CuestionarioCuentasAnuales/<papel>.docx"

Genera con un cuestionario sintetico -todas las columnas con valor, que un cuestionario
en blanco no prueba los tipos- el Excel y el papel en una carpeta temporal, y comprueba
el apartado «Utilizacion de herramientas de inteligencia artificial» (docs/evidencia-uso-ia.md):
que existe, que lleva exactamente los huecos que rellena sellar_uso_ia, cada uno en un solo
run, que los once apartados del equipo salen vacios, que sus comprobaciones son verdad
-y dicen ATENCION cuando no lo son- y que el Excel de importacion sigue siendo el export de
Gesia, sin hojas de mas. Y que lib_uso_ia.py es identico en todos los skills que lo llevan.

Con --papel comprueba ademas el apartado de un papel ya generado.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))

from lib_cuestionario import salida_utf8                   # noqa: E402
from lib_uso_ia import EFECTO, REVISION, TITULO, VERIFICACION, VERIFICADO  # noqa: E402
from papel_cuadre import AVISO_CUADRE, TITULO_ANEXO as ANEXO  # noqa: E402
from generar_papel import TAM_TABLAS, TITULO_COMPARACION    # noqa: E402


def _cuadre_bien(carpeta: Path) -> dict:
    return json.loads((carpeta / "cuadre" / "cuadre.json").read_text(encoding="utf-8"))

HUECOS = ["aplicacion", "entorno", "informacion", "modelo", "plugin", "usuario"]


def _fila(orden, punto, desglose, texto, respuesta=""):
    return {"Prioritaria": "True", "CodigoArea": "12", "CodigoGuia": "PRUEBA)01",
            "CodigoOrden": str(orden), "Punto": str(punto), "DesglosePunto": str(desglose),
            "Descripcion": texto, "CodigoClaseReferencia": "3", "CodigoReferencia": "PRUEBA)01",
            "CodigoRealizado": "1", "Respuesta": respuesta,
            "Comentario": "Art. " + str(orden) + "\r\nsegunda linea"}


CUESTIONARIO = [
    _fila(1, 1, "", "ACTIVIDAD DE LA EMPRESA"),
    _fila(2, 1, 1, "Se informa del domicilio y la forma legal", "1"),
    _fila(3, 1, 2, "Se describe la actividad principal"),
    _fila(4, 2, "", "BASES DE PRESENTACION"),
    _fila(5, 2, 1, "Se indica el marco normativo aplicado"),
    _fila(6, 2, 2, "Se explican las estimaciones significativas"),
    _fila(7, 2, 3, "Se informa de los cambios de criterio"),
]

BUENAS = [
    {"orden": 2, "respuesta": 1, "motivo": "Consta en la nota 1", "evidencia": "Nota 1, p. 5"},
    {"orden": 3, "respuesta": 2, "motivo": "La nota 1 no describe la actividad (saldo 1.000 EUR)"},
    {"orden": 5, "respuesta": 1, "motivo": "Nota 2.1", "evidencia": "Nota 2.1, p. 6"},
    {"orden": 6, "respuesta": 4, "motivo": "Depende de juicios que la memoria no detalla"},
    {"orden": 7, "respuesta": 3, "motivo": "No hay cambios de criterio"},
]


PDF_PRUEBA = "C:\\Expediente\\Cuentas\\Cuentas anuales de prueba.pdf"

# El mismo cuestionario, ya contestado en el expediente: para «rehacer y comparar». Frente a
# BUENAS: la 2 coincide, la 3 es de fondo (el expediente 1, la propuesta 2), la 5 solo de
# convencion (3 frente a 1), la 6 de fondo (2 frente a 4) y la 7 no tenia respuesta.
CUESTIONARIO_PREVIO = [
    _fila(1, 1, "", "ACTIVIDAD DE LA EMPRESA"),
    _fila(2, 1, 1, "Se informa del domicilio y la forma legal", "1"),
    _fila(3, 1, 2, "Se describe la actividad principal", "1"),
    _fila(4, 2, "", "BASES DE PRESENTACION"),
    _fila(5, 2, 1, "Se indica el marco normativo aplicado", "3"),
    _fila(6, 2, 2, "Se explican las estimaciones significativas", "2"),
    _fila(7, 2, 3, "Se informa de los cambios de criterio"),
]


def cuadre_de_prueba(carpeta: Path, transformar=None) -> Path:
    """El cuadre.json del expediente sintetico de probar_cuadre.py, hecho con cuadrar_ccaa.py.
    `transformar(dict)` lo retoca despues, para los casos que tienen que hacer saltar algo."""
    from probar_cuadre import ejecutar

    carpeta.mkdir(parents=True, exist_ok=True)
    proc, _ = ejecutar(carpeta)
    if proc.returncode != 0:
        raise RuntimeError("cuadrar_ccaa.py terminó en " + str(proc.returncode) + ": " + proc.stderr[:200])
    ruta = carpeta / "cuadre.json"
    if transformar:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
        transformar(datos)
        ruta.write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")
    return ruta


def _generar(carpeta: Path, respuestas: list, respuestas_xlsx: list | None = None,
             con_xlsx: bool = True, pdf: str | None = PDF_PRUEBA, cuadre: Path | str | None = "auto",
             cuestionario: list | None = None, comparar: bool = False,
             lectura: str | None = "imagen") -> tuple:
    """Escribe el Excel y el papel. Devuelve (salidas de los procesos, ruta xlsx, ruta docx).
    Con cuadre="auto", el del expediente sintetico; con None, sin --cuadre."""
    if cuadre == "auto":
        cuadre = cuadre_de_prueba(carpeta / "cuadre")
    (carpeta / "cuestionario.json").write_text(json.dumps(cuestionario or CUESTIONARIO), encoding="utf-8")
    (carpeta / "respuestas.json").write_text(json.dumps({"respuestas": respuestas}), encoding="utf-8")
    (carpeta / "resp_xlsx.json").write_text(
        json.dumps({"respuestas": respuestas_xlsx or respuestas}), encoding="utf-8")
    xlsx, docx_ = carpeta / "AG20-01_PRUEBA.xlsx", carpeta / "papel.docx"
    entorno = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    a = subprocess.run([sys.executable, str(AQUI / "generar_xlsx.py"),
                        "--cuestionario", str(carpeta / "cuestionario.json"),
                        "--respuestas", str(carpeta / "resp_xlsx.json"), "--salida", str(xlsx)],
                       capture_output=True, text=True, encoding="utf-8", env=entorno)
    orden = [sys.executable, str(AQUI / "generar_papel.py"),
             "--cuestionario", str(carpeta / "cuestionario.json"),
             "--respuestas", str(carpeta / "respuestas.json"), "--generado", "2026-10-19",
             "--cliente", "CLIENTE DE PRUEBA, S.A.", "--cierre", "31/12/25",
             "--salida", str(docx_)]
    if pdf is not None:
        orden += ["--pdf", pdf]
    if lectura is not None:
        orden += ["--lectura-pdf", lectura]
    if con_xlsx:
        orden += ["--xlsx", str(xlsx)]
    if cuadre is not None:
        orden += ["--cuadre", str(cuadre)]
    if comparar:
        orden += ["--comparar"]
    b = subprocess.run(orden, capture_output=True, text=True, encoding="utf-8", env=entorno)
    return (a, b), xlsx, docx_


def _script(nombre: str, *args) -> subprocess.CompletedProcess:
    """Un script del skill como lo lanza el modelo: `python -I`, desde otra carpeta."""
    return subprocess.run([sys.executable, "-I", str(AQUI / nombre), *map(str, args)],
                          capture_output=True, text=True, encoding="utf-8", cwd=tempfile.gettempdir(),
                          env={**os.environ, "PYTHONIOENCODING": "utf-8"})


def encabezados(ruta) -> list:
    import docx

    return [p.text for p in docx.Document(str(ruta)).paragraphs if p.style.name.startswith("Heading")]


def texto_parrafos(ruta) -> str:
    import docx

    return "\n".join(p.text for p in docx.Document(str(ruta)).paragraphs)


def filas_tabla_con(ruta, cabecera0: str) -> int:
    """Filas de datos de la primera tabla cuya primera celda de cabecera es `cabecera0`."""
    import docx

    for t in docx.Document(str(ruta)).tables:
        if t.rows and t.rows[0].cells[0].text == cabecera0:
            return len(t.rows) - 1
    return -1


def tamanos_tabla(ruta, cabecera0: str, columnas: int | None = None) -> set:
    """Los tamaños de letra, en puntos, de la primera tabla que empieza por `cabecera0`."""
    import docx

    for t in docx.Document(str(ruta)).tables:
        if t.rows and t.rows[0].cells[0].text == cabecera0 and columnas in (None, len(t.columns)):
            return {r.font.size.pt if r.font.size else None for row in t.rows for c in row.cells
                    for p in c.paragraphs for r in p.runs}
    return set()


def tamanos_tablas(ruta) -> set:
    """Los tamaños de letra, en puntos, de todo el texto de todas las tablas del papel."""
    import docx

    return {r.font.size.pt if r.font.size else None for t in docx.Document(str(ruta)).tables
            for row in t.rows for c in row.cells for p in c.paragraphs for r in p.runs}


def marcas_parrafo(ruta) -> set:
    """El tamaño (en medios puntos) de la marca de cada parrafo de las tablas: el que hereda lo
    que se escriba despues en la celda."""
    import docx
    from docx.oxml.ns import qn

    valores = set()
    for t in docx.Document(str(ruta)).tables:
        for row in t.rows:
            for c in row.cells:
                for p in c.paragraphs:
                    ppr = p._p.pPr
                    sz = ppr.find(qn("w:rPr") + "/" + qn("w:sz")) if ppr is not None else None
                    valores.add(sz.get(qn("w:val")) if sz is not None else None)
    return valores


def respuestas_xlsx(ruta) -> dict:
    """{CodigoOrden: Respuesta} de la hoja del Excel de importacion."""
    from openpyxl import load_workbook

    hoja = load_workbook(str(ruta)).worksheets[0]
    filas = list(hoja.iter_rows(values_only=True))
    io, ir = filas[0].index("CodigoOrden"), filas[0].index("Respuesta")
    return {str(f[io]): f[ir] for f in filas[1:]}


def textos_runs(ruta) -> list:
    import docx

    d = docx.Document(str(ruta))
    return [r.text for t in d.tables for row in t.rows for c in row.cells
            for p in c.paragraphs for r in p.runs]


def tiene_apartado(ruta) -> bool:
    import docx

    return any(p.text == TITULO and p.style.name.startswith("Heading")
               for p in docx.Document(str(ruta)).paragraphs)


def huecos_docx(ruta) -> list:
    return sorted(m.group(1) for t in textos_runs(ruta) for m in re.finditer(r"⟦IA:([a-z_]+)[^⟧]*⟧", t))


def celdas_equipo(ruta) -> tuple:
    import docx

    etiquetas = {e for e, _ in VERIFICACION + VERIFICADO + EFECTO + REVISION}
    filas = [r for t in docx.Document(str(ruta)).tables for r in t.rows
             if len(r.cells) == 2 and r.cells[0].text in etiquetas]
    return len(filas), sum(1 for r in filas if r.cells[1].text.strip())


def _ficha(ruta) -> dict:
    """La ficha de cabecera: la primera tabla del papel, etiqueta -> valor."""
    import docx

    tabla = docx.Document(str(ruta)).tables[0]
    return {f.cells[0].text: f.cells[1].text for f in tabla.rows if len(f.cells) == 2}


def texto_tablas(ruta) -> str:
    import docx

    return "\n".join(c.text for t in docx.Document(str(ruta)).tables
                     for row in t.rows for c in row.cells)


def hojas(ruta) -> list:
    from openpyxl import load_workbook

    return load_workbook(str(ruta)).sheetnames


def copias_iguales() -> bool:
    propia = AQUI / "lib_uso_ia.py"
    otras = [p for p in propia.parents[2].glob("*/scripts/lib_uso_ia.py") if p.resolve() != propia]
    return bool(otras) and all(p.read_bytes() == propia.read_bytes() for p in otras)


def casos(tmp: Path):
    bien = tmp / "bien"
    bien.mkdir()
    (pa, pb), xlsx, papel = _generar(bien, BUENAS)
    yield ("los dos scripts terminan sin error", lambda: pa.returncode == 0 and pb.returncode == 0)
    yield ("el Excel de importacion sigue siendo el export de Gesia: una sola hoja, «Guia»",
           lambda: hojas(xlsx) == ["Guia"])
    yield ("y no lleva nada del bloque de uso de IA",
           lambda: _sin_texto_ia(xlsx))
    yield ("(a) el papel lleva el apartado de uso de IA", lambda: tiene_apartado(papel))
    yield ("(b) con los huecos de la aplicacion, cada uno en un solo run",
           lambda: huecos_docx(papel) == HUECOS)
    yield ("(c) y los 11 apartados del equipo salen vacios: ni una pista dentro",
           lambda: celdas_equipo(papel) == (11, 0))
    yield ("la marca de uso de IA va en la ficha de cabecera",
           lambda: "Pendiente de verificación" in texto_tablas(papel).split(TITULO)[0])
    yield ("con todo en orden, ninguna comprobacion dice ATENCIÓN",
           lambda: "ATENCIÓN" not in texto_tablas(papel))
    yield ("y el Excel se ha cotejado y coincide",
           lambda: "Excel de importación «AG20-01_PRUEBA.xlsx» tiene una sola hoja" in texto_tablas(papel))
    yield ("el resultado dice que existe el Excel y que la herramienta redacto las respuestas",
           lambda: all(x in texto_tablas(papel) for x in
                       ("Excel de importación «AG20-01_PRUEBA.xlsx»", "los ha redactado la herramienta")))
    yield ("el PDF leido consta como informacion facilitada en claro, por su nombre",
           lambda: "(«Cuentas anuales de prueba.pdf») — leídas directamente" in texto_tablas(papel)
           and "en claro (sin seudonimizar)" in texto_tablas(papel))
    yield ("la ficha dice que PDF se leyo, con la ruta tal como se indico",
           lambda: _ficha(papel).get("Cuentas anuales leídas") == PDF_PRUEBA)
    yield ("y en una linea, que paginas son las que citan las evidencias",
           lambda: _ficha(papel).get("Páginas citadas", "").startswith("Las del fichero PDF"))
    yield ("y como se ha leido el PDF, con la frase fija del metodo",
           lambda: _ficha(papel).get("Cómo se ha leído el PDF") == "Como imagen, página a página"
           and "leídas como imagen, página a página." in texto_tablas(papel))

    # Un PDF bilingüe a dos columnas lo dice el papel (registro del 04/12/2026)
    bil = tmp / "bilingue"
    bil.mkdir()
    (_, sb), _, papel_bil = _generar(bil, BUENAS, lectura="columna")
    yield ("con --lectura-pdf columna, la ficha dice que va a dos columnas y cual se leyo",
           lambda: sb.returncode == 0
           and "dos columnas en dos idiomas" in _ficha(papel_bil).get("Cómo se ha leído el PDF", ""))

    # Un escaneo con capa OCR: las cifras desde la imagen y la narrativa por el texto, y el
    # papel lo dice en la ficha y en el alcance (segundo registro del 05/12/2026)
    ocr = tmp / "ocr"
    ocr.mkdir()
    (_, so), _, papel_ocr = _generar(ocr, BUENAS, lectura="ocr")
    yield ("con --lectura-pdf ocr, la ficha dice que las cifras se leyeron en la imagen",
           lambda: so.returncode == 0
           and _ficha(papel_ocr).get("Cómo se ha leído el PDF", "").startswith(
               "Como imagen para las cifras")
           and "escaneo con OCR" in _ficha(papel_ocr).get("Cómo se ha leído el PDF", ""))
    yield ("y el alcance del uso de IA lo dice con la misma frase",
           lambda: "leídas como imagen para las cifras de los estados" in texto_tablas(papel_ocr))

    # Sin PDF, o sin decir como se leyo, no hay papel: tiene que decirlo siempre
    for i, (nombre, pdf, lectura) in enumerate((
            ("sin --pdf", None, "imagen"), ("con --pdf vacio", "  ", "imagen"),
            ("sin --lectura-pdf", PDF_PRUEBA, None),
            ("con un metodo de lectura que no existe", PDF_PRUEBA, "a ojo"))):
        carpeta = tmp / ("pdf_" + str(i))
        carpeta.mkdir()
        (_, sp), _, papel_sp = _generar(carpeta, BUENAS, pdf=pdf, lectura=lectura)
        yield (nombre + ", el papel no se genera (salida 2)",
               lambda sp=sp, papel_sp=papel_sp: sp.returncode == 2 and not papel_sp.exists())

    # Lo que tiene que hacer saltar las comprobaciones
    mal = tmp / "mal"
    mal.mkdir()
    malas = [dict(r) for r in BUENAS]
    malas[0].pop("evidencia")                     # un «Sí» sin evidencia
    malas[3]["motivo"] = ""                       # un «Pendiente» sin motivo
    otras = [dict(r) for r in BUENAS]
    otras[1]["respuesta"] = 3                     # el Excel dice otra cosa que el papel
    (_, mb), _, papel_mal = _generar(mal, malas[:-1], respuestas_xlsx=otras)
    yield ("un «Sí» sin evidencia sale con ATENCIÓN",
           lambda: "ATENCIÓN: hay respuestas «Sí» que no citan dónde está el desglose: 1 de 2 (puntos 1.1)" in texto_tablas(papel_mal))
    yield ("un «Pendiente» sin motivo sale con ATENCIÓN",
           lambda: "ATENCIÓN: hay respuestas «No» o «Pendiente» que no explican su motivo: 1 de 2 (puntos 2.2)" in texto_tablas(papel_mal))
    yield ("una pregunta sin respuesta sale con ATENCIÓN",
           lambda: "preguntas sin respuesta: 1 (puntos 2.3)" in texto_tablas(papel_mal))
    yield ("un Excel que no dice lo mismo que el papel sale con ATENCIÓN",
           lambda: "ATENCIÓN: el Excel de importación «AG20-01_PRUEBA.xlsx» no coincide"
           in texto_tablas(papel_mal))
    yield ("y el script lo dice en pantalla, como algo que obliga a regenerar",
           lambda: "con ATENCIÓN (hay que corregir el papel y volver a generarlo):" in mb.stdout)

    sin = tmp / "sin"
    sin.mkdir()
    (_, _), _, papel_sin = _generar(sin, BUENAS, con_xlsx=False)
    yield ("sin --xlsx, el papel dice que el Excel no se ha cotejado",
           lambda: "no se ha cotejado con este papel" in texto_tablas(papel_sin))

    # El apartado «Incorrecciones» (papel_cuadre.py), con el cuadre del expediente sintetico
    yield ("el papel lleva el apartado «Incorrecciones», despues del resumen y antes de los «No»",
           lambda: encabezados(papel).index("Incorrecciones") == encabezados(papel).index("Resumen") + 1
           and encabezados(papel).index("Incorrecciones")
           < next(i for i, h in enumerate(encabezados(papel)) if h.startswith("Desgloses que no figuran")))
    yield ("dice que la diferencia es entre dos cifras y que la incorreccion la decide el auditor",
           lambda: "si constituye una incorrección lo decide el auditor" in texto_parrafos(papel))
    yield ("con la diferencia del inmovilizado y lo que la explica",
           lambda: "Activo A)II. Inmovilizado material" in texto_tablas(papel)
           and "2.050,00" in texto_tablas(papel)
           and "coincide con el saldo del cliente antes de ajustes" in texto_tablas(papel))
    yield ("la linea con saldo que el PDF no presenta, y la del PDF sin equivalente",
           lambda: "V. Inversiones financieras a corto plazo" in texto_tablas(papel)
           and "Subvenciones pendientes de cobro" in texto_tablas(papel))
    yield ("la diferencia de los cuadros, con la cuenta con que se compara",
           lambda: "(cuenta 281)" in texto_tablas(papel))
    yield ("el anexo va despues de las limitaciones y antes del uso de IA, con todas las cifras",
           lambda: encabezados(papel).index("Alcance y limitaciones")
           < encabezados(papel).index(ANEXO) < encabezados(papel).index(TITULO)
           and filas_tabla_con(papel, "Línea de Gesia") == _cuadre_bien(bien)["resumen"]["estados"]["comparadas"])
    yield (f"todas las tablas del papel van a {TAM_TABLAS} puntos: ficha, detalle, anexo y uso de IA",
           lambda: tamanos_tablas(papel) == {TAM_TABLAS}
           and tamanos_tabla(papel, "Línea de Gesia") == {TAM_TABLAS}
           and tamanos_tabla(papel, "#") == {TAM_TABLAS})
    yield ("y las celdas vacias del equipo tambien: lo que se escriba en ellas sale a ese tamaño",
           lambda: marcas_parrafo(papel) == {str(TAM_TABLAS * 2)})
    yield ("la ficha resume el cuadre",
           lambda: _ficha(papel).get("Cuadre con el expediente", "").startswith("Diferencias en los estados: 14;"))
    yield ("las limitaciones dicen que las cifras las transcribio la herramienta",
           lambda: "las ha transcrito la herramienta desde el PDF" in texto_parrafos(papel))
    yield ("el uso de IA cita las comprobaciones del cuadre y la resta",
           lambda: "Comprobado al cuadrar: el balance del expediente cuadra" in texto_tablas(papel)
           and "la diferencia es la resta de las dos cifras" in texto_tablas(papel))

    nocu = tmp / "nocu"
    nocu.mkdir()
    (_, _), _, papel_nocu = _generar(nocu, BUENAS, cuadre=None)
    yield ("sin --cuadre: el apartado dice que no se hizo, con ATENCIÓN, y sin anexo",
           lambda: "no se ha hecho el cuadre" in texto_parrafos(papel_nocu)
           and "ATENCIÓN: no se ha hecho el cuadre" in texto_tablas(papel_nocu)
           and ANEXO not in encabezados(papel_nocu)
           and "no se han cuadrado con el expediente en esta ejecución" in texto_parrafos(papel_nocu))

    def _no_realizado(d):
        d.clear()
        d.update({"estado": "no_realizado", "motivo": "el balance del expediente de 2025 no cuadra",
                  "avisos": []})
    nr = tmp / "nr"
    nr.mkdir()
    (_, bnr), _, papel_nr = _generar(nr, BUENAS, cuadre=cuadre_de_prueba(nr / "cuadre", _no_realizado))
    yield ("cuadre no realizado: el papel dice por qué, como aviso para el auditor y no como ATENCIÓN",
           lambda: "No se ha podido hacer el cuadre: el balance del expediente de 2025 no cuadra"
           in texto_parrafos(papel_nr) and AVISO_CUADRE + "el cuadre" in texto_tablas(papel_nr)
           and "ATENCIÓN" not in texto_tablas(papel_nr) and "0 con ATENCIÓN." in bnr.stdout)

    # Un aviso del cuadre sobre el expediente no obliga a regenerar el papel (registro del 04/12/2026)
    def _con_aviso(d):
        d["avisos"] = ["En 2 cuentas el saldo auditado no es cliente + ajustes + reclasificaciones."]
    av = tmp / "aviso"
    av.mkdir()
    (_, bav), _, papel_av = _generar(av, BUENAS, cuadre=cuadre_de_prueba(av / "cuadre", _con_aviso))
    yield ("un aviso del cuadre va al uso de IA como aviso para el auditor, sin ATENCIÓN",
           lambda: AVISO_CUADRE + "en 2 cuentas el saldo auditado" in texto_tablas(papel_av)
           and "ATENCIÓN" not in texto_tablas(papel_av))
    yield ("y en pantalla sale aparte: 0 con ATENCIÓN y 1 aviso que se traslada",
           lambda: "0 con ATENCIÓN." in bav.stdout and "1 avisos del expediente" in bav.stdout
           and "se trasladan al auditor" in bav.stdout)

    def _tocado(d):
        for x in d["estados"]:
            if x["clase"] == "diferencia":
                x["diferencia"] = x["diferencia"] + 100
                break
    toc = tmp / "toc"
    toc.mkdir()
    (_, _), _, papel_toc = _generar(toc, BUENAS, cuadre=cuadre_de_prueba(toc / "cuadre", _tocado))
    yield ("una diferencia que no es la resta de sus cifras sale con ATENCIÓN",
           lambda: "ATENCIÓN: hay diferencias del cuadre que no son la resta" in texto_tablas(papel_toc))

    # «Rehacer y comparar» (registro del 03/12/2026)
    yield ("sin --comparar, el papel no lleva la comparacion",
           lambda: TITULO_COMPARACION not in encabezados(papel))
    cmp_ = tmp / "comparar"
    cmp_.mkdir()
    (_, cb), _, papel_cmp = _generar(cmp_, BUENAS, cuestionario=CUESTIONARIO_PREVIO, comparar=True)
    yield ("con --comparar, la seccion va antes del detalle por secciones",
           lambda: encabezados(papel_cmp).index(TITULO_COMPARACION)
           < encabezados(papel_cmp).index("Detalle por secciones"))
    yield ("y cuenta bien: 4 con respuesta, 1 igual, 2 de fondo, 1 solo de convencion",
           lambda: "Preguntas con respuesta en el expediente: 4. Comparadas con una propuesta: 4. "
                   "Misma respuesta: 1. Mismo fondo, haya hallazgo o no: 2. Discrepancias de fondo: 2. "
                   "Solo «Sí» frente a «No aplica»: 1." in texto_parrafos(papel_cmp))
    yield ("cada discrepancia de fondo dice que las separa, sin decidir cual vale",
           lambda: "la propuesta marca que el desglose falta y el expediente no" in texto_tablas(papel_cmp)
           and "la propuesta la deja pendiente" in texto_tablas(papel_cmp))
    yield ("las de convencion van aparte, por su punto",
           lambda: "Solo «Sí» frente a «No aplica» (1), sin diferencia de fondo: puntos 2.1."
           in texto_parrafos(papel_cmp))
    yield ("el uso de IA lo cuenta entre sus comprobaciones, y el script en pantalla",
           lambda: "La comparación con el expediente cubre las 4 preguntas" in texto_tablas(papel_cmp)
           and "2 discrepancias de fondo" in cb.stdout)
    cal = _script("probar_calibracion.py", "--cuestionario", cmp_ / "cuestionario.json",
                  "--respuestas", cmp_ / "respuestas.json")
    yield ("probar_calibracion.py usa la misma comparacion y da las mismas cuentas",
           lambda: cal.returncode == 0 and "Eje hallazgo/no hallazgo: 2" in cal.stdout
           and "2 desacuerdos de fondo" in cal.stdout)

    # mostrar_seccion.py: a ciegas, y las preguntas que faltan
    con_marca = _script("mostrar_seccion.py", "--cuestionario", cmp_ / "cuestionario.json", "--punto", 2)
    ciega = _script("mostrar_seccion.py", "--cuestionario", cmp_ / "cuestionario.json", "--punto", 2,
                    "--sin-respuestas")
    yield ("mostrar_seccion.py enseña la respuesta previa, salvo con --sin-respuestas",
           lambda: "[ya respondida: 3]" in con_marca.stdout and "ya respondida" not in ciega.stdout
           and "[orden 6]" in ciega.stdout)
    (cmp_ / "incompletas.json").write_text(json.dumps({"respuestas": BUENAS[:-1]}), encoding="utf-8")
    falta = _script("mostrar_seccion.py", "--cuestionario", cmp_ / "cuestionario.json",
                    "--faltan", cmp_ / "incompletas.json")
    todas = _script("mostrar_seccion.py", "--cuestionario", cmp_ / "cuestionario.json",
                    "--faltan", cmp_ / "respuestas.json")
    yield ("--faltan dice la pregunta sin respuesta y sale con 1; con todas, sale con 0",
           lambda: falta.returncode == 1 and "[orden 7] 2.3" in falta.stdout
           and todas.returncode == 0 and "Las 5 preguntas tienen respuesta" in todas.stdout)

    # Una seccion entera de una vez, solo «No aplica» (registro del 04/12/2026, memoria normal)
    blo = tmp / "bloque"
    blo.mkdir()
    en_bloque = BUENAS[:2] + [
        {"seccion": "2", "respuesta": 3, "motivo": "La empresa no tiene esta casuistica"},
        {"orden": 5, "respuesta": 1, "motivo": "Nota 2.1", "evidencia": "Nota 2.1, p. 6"}]
    (ablo, bblo), xblo, papel_blo = _generar(blo, en_bloque)
    yield ("una entrada de seccion entera responde las preguntas de la seccion que no tienen la suya",
           lambda: bblo.returncode == 0 and ablo.returncode == 0
           and respuestas_xlsx(xblo) == {"1": None, "2": 1, "3": 2, "4": None, "5": 1, "6": 3, "7": 3})
    yield ("en el papel, su motivo dice que es de toda la seccion, y el uso de IA las cuenta",
           lambda: "Toda la sección: La empresa no tiene esta casuistica" in texto_tablas(papel_blo)
           and "2 preguntas se han contestado «No aplica» por sección entera" in texto_tablas(papel_blo)
           and "Nota 2.1 Nota 2.1, p. 6" in texto_tablas(papel_blo))
    yield ("--faltan las da por contestadas",
           lambda: _script("mostrar_seccion.py", "--cuestionario", blo / "cuestionario.json",
                           "--faltan", blo / "respuestas.json").returncode == 0)
    malo = tmp / "bloque_malo"
    malo.mkdir()
    (amal, bmal), xmal, papel_malo = _generar(
        malo, BUENAS[:2] + [{"seccion": "2", "respuesta": 1, "motivo": "Todo consta en la nota 2"}])
    yield ("una seccion entera que no es «No aplica» no se acepta: ni papel ni Excel (salida 2)",
           lambda: bmal.returncode == 2 and not papel_malo.exists() and amal.returncode == 2
           and not xmal.exists() and "solo se contesta 3" in bmal.stderr)
    (malo / "sin_motivo.json").write_text(json.dumps({"respuestas": BUENAS[:2] + [
        {"seccion": "2", "respuesta": 3}, {"seccion": "9", "respuesta": 3, "motivo": "x"}]}), encoding="utf-8")
    sm = _script("mostrar_seccion.py", "--cuestionario", malo / "cuestionario.json",
                 "--faltan", malo / "sin_motivo.json")
    yield ("ni sin motivo, ni de una seccion que no existe",
           lambda: sm.returncode == 2 and "sin motivo" in sm.stdout and "«9» no existe" in sm.stdout)

    yield ("lib_uso_ia.py es identico en todos los skills que lo llevan", copias_iguales)


def _sin_texto_ia(xlsx) -> bool:
    from openpyxl import load_workbook

    libro = load_workbook(str(xlsx))
    return not any(isinstance(c.value, str) and ("Uso de IA" in c.value or "⟦IA:" in c.value)
                   for ws in libro.worksheets for fila in ws.iter_rows() for c in fila)


def main() -> int:
    salida_utf8()
    p = argparse.ArgumentParser()
    p.add_argument("--papel", help="un papel ya generado, para comprobar su apartado de uso de IA")
    args = p.parse_args()

    fallos = 0
    with tempfile.TemporaryDirectory(prefix="probar_cuestionario_") as tmp:
        for nombre, prueba in casos(Path(tmp)):
            try:
                bien = bool(prueba())
            except Exception as exc:                       # noqa: BLE001
                bien, nombre = False, nombre + "  [" + type(exc).__name__ + ": " + str(exc)[:80] + "]"
            print(("  ok   " if bien else "  FALLA ") + nombre)
            fallos += 0 if bien else 1

    if args.papel:
        print("\nPapel: " + args.papel)
        for nombre, prueba in (
                ("(a) lleva el apartado de uso de IA", lambda: tiene_apartado(args.papel)),
                ("(b) huecos de la aplicacion: " + ", ".join(HUECOS),
                 lambda: huecos_docx(args.papel) == HUECOS),
                ("(c) los 11 apartados del equipo vacios", lambda: celdas_equipo(args.papel) == (11, 0))):
            try:
                bien = bool(prueba())
            except Exception as exc:                       # noqa: BLE001
                bien, nombre = False, nombre + "  [" + type(exc).__name__ + ": " + str(exc)[:80] + "]"
            print(("  ok   " if bien else "  FALLA ") + nombre)
            fallos += 0 if bien else 1

    print("\n" + ("Todo bien." if not fallos else str(fallos) + " comprobación(es) fallan."))
    return 0 if not fallos else 1


if __name__ == "__main__":
    sys.exit(main())
