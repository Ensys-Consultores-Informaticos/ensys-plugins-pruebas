"""Lectura y modelo de datos de los cuestionarios de Gesia (`DetalleGuias`).

No imprime nada: devuelve datos. Imprime el `main` de cada script, y acotado.

NO habla con el API de Gesia. Lo hizo hasta el 23/08/2026 —leia el
`http://localhost:{puerto}/gs3` directamente para no meter 94.455 caracteres en el
contexto del modelo— y eso hacia el skill INUTILIZABLE desde Cowork: ni el bash
del contenedor ni el `device_bash` del puente alcanzan el localhost del Windows
del auditor (comprobado con curl, exit 7, en cliente).

Ahora el dato entra por el MCP: el modelo lanza `consultar_gesia` troceado por
una sola consulta con `exportar_consulta`, que lo deja en `cuestionario.json`, y
el resto del flujo lee de disco. Se paga el texto en contexto, y se paga dos veces
(al leerlo y al escribirlo) hasta que el MCP tenga `exportar_consulta` — mejora 3
de `docs/mejoras-mcp.md`. Es el precio de que funcione donde tiene que funcionar.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def salida_utf8() -> None:
    """Fuerza UTF-8 en stdout/stderr.

    La consola de Windows usa cp1252 por defecto y convierte cada acento en un
    interrogante. Lo que lee el modelo son estos mensajes: si salen mutilados,
    los titulos de las secciones dejan de ser utilizables.
    """
    for flujo in (sys.stdout, sys.stderr):
        try:
            flujo.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass

# ── Columnas ──────────────────────────────────────────────────────────────────

# Orden EXACTO del fichero que exporta Gesia. No reordenar: el importador lo
# espera asi, y la comprobacion de fidelidad compara columna a columna.
COLUMNAS = [
    "Prioritaria",
    "CodigoArea",
    "CodigoGuia",
    "CodigoOrden",
    "Punto",
    "DesglosePunto",
    "Descripcion",
    "CodigoClaseReferencia",
    "CodigoReferencia",
    "CodigoRealizado",
    "Respuesta",
    "Comentario",
]

# Tipo con el que cada columna vuelve a escribirse en el .xlsx. Medido sobre el
# export real de AG)20/01 de un expediente el 22/08/2026.
BOOLEANAS = {"Prioritaria"}
ENTERAS = {"CodigoOrden", "Punto", "DesglosePunto", "CodigoRealizado", "Respuesta"}
TEXTO = {"CodigoGuia", "Descripcion", "Comentario"}
# Vacias en las 154 filas de AG)20/01: su tipo no se puede observar. Se deduce
# del valor (vacio -> celda vacia, digitos -> entero, resto -> texto). Si algun
# cuestionario las trae con contenido, esta es la linea que hay que revisar.
AUTO = {"CodigoArea", "CodigoClaseReferencia", "CodigoReferencia"}

# ── Codigos de respuesta ──────────────────────────────────────────────────────

# Confirmado en cliente. No estan en ninguna tabla del .gs3: la
# semantica vive en la aplicacion, asi que esta constante es la unica fuente.
RESPUESTAS = {1: "Si", 2: "No", 3: "No aplica", 4: "Pendiente"}

# El codigo que se pone cuando la memoria no permite responder. La regla es
# deliberadamente conservadora: un 4 de mas cuesta un minuto de revision al
# auditor; un 1 de mas es un desglose que ya no vuelve a mirar nadie.
RESPUESTA_ANTE_LA_DUDA = 4

# ── Consultas, para que el modelo las lance por el MCP ────────────────────────


SQL_REFERENCIAS_CCC = (
    "SELECT CodigoArea, CodigoReferencia, Referencia, CodigoTipoGuia, "
    "Disponible, Realizado, Verificado "
    "FROM Referencias WHERE CodigoTipoGuia = 'CCC' ORDER BY CodigoReferencia"
)


def sql_detalle(guia: str) -> str:
    """Filas de un cuestionario, en el orden del export.

    Se filtra SOLO por `CodigoGuia`, que es texto. Ni una comparacion mas en la
    consulta: `CodigoRealizado` y `DesglosePunto` son numericos y compararlos
    contra una cadena aborta la consulta entera, incluidas las columnas que no
    tenian nada que ver. Todo lo demas se filtra en Python.
    """
    guia_escapado = guia.replace("'", "''")
    return (
        "SELECT " + ", ".join(COLUMNAS) + " FROM DetalleGuias "
        f"WHERE CodigoGuia = '{guia_escapado}' ORDER BY CodigoOrden"
    )


def es_cabecera(fila: dict) -> bool:
    """Una fila con `Punto` pero sin `DesglosePunto` es el titulo del apartado.

    No es una pregunta: no se responde y su `Respuesta` queda vacia, igual que
    en el export de Gesia. Son 17 de las 154 filas de AG)20/01.
    """
    return not str(fila.get("DesglosePunto", "")).strip()


def partir_en_secciones(filas: list[dict]) -> list[dict]:
    """Agrupa las filas por `Punto`, con su titulo y sus preguntas.

    El modelo contesta seccion a seccion, no las 137 preguntas de golpe: cada
    `Punto` es un tema coherente que mapea contra una parte de la memoria.
    """
    secciones: dict[str, dict] = {}
    for fila in filas:
        punto = str(fila.get("Punto", "")).strip()
        seccion = secciones.setdefault(
            punto, {"punto": punto, "titulo": "", "preguntas": []}
        )
        if es_cabecera(fila):
            seccion["titulo"] = str(fila.get("Descripcion", "")).strip()
        else:
            seccion["preguntas"].append(fila)

    return [secciones[p] for p in sorted(secciones, key=lambda x: int(x) if x.isdigit() else 0)]


def orden_de(fila: dict) -> int:
    """El CodigoOrden como numero. -1 si no se puede leer."""
    try:
        return int(str(fila.get("CodigoOrden", "")).strip() or -1)
    except ValueError:
        return -1


def leer_cuestionario(ruta, guia: str = "") -> dict:
    """El cuestionario, venga como venga, con las cuentas ya hechas.

    Acepta dos formas y por una razon concreta: `exportar_consulta` deja en el
    fichero la LISTA de filas tal cual, mientras que antes habia un paso de
    fusion que escribia un objeto con metadatos. Aceptar las dos evita romper lo
    que ya funcionaba y ahorra una vuelta si el fichero se genero de otro modo.

    Las derivadas -secciones, recuento de preguntas, cuantas estan ya
    contestadas- se calculan aqui y no se leen del fichero: si se leyeran,
    bastaria un fichero mal escrito para que el papel dijera que hay 154
    preguntas cuando trae 120.
    """
    datos = json.loads(Path(ruta).read_text(encoding="utf-8"))
    if isinstance(datos, dict):
        filas = None
        for clave in ("filas", "rows", "resultado", "data"):
            if isinstance(datos.get(clave), list):
                filas = datos[clave]
                break
        if filas is None:
            raise RuntimeError(
                str(ruta) + ": es un objeto y no encuentro la lista de filas "
                "dentro (pruebo 'filas', 'rows', 'resultado', 'data')")
        guia = guia or str(datos.get("guia", "") or "")
    elif isinstance(datos, list):
        filas = datos
    else:
        raise RuntimeError(str(ruta) + ": se esperaba una lista de filas")

    if not filas:
        raise RuntimeError(str(ruta) + ": no trae ni una fila. Si la consulta "
                           "salio vacia, comprueba el CodigoGuia: en LIKE el "
                           "comodin es el porcentaje, no el asterisco.")

    filas = sorted(filas, key=orden_de)
    secciones = partir_en_secciones(filas)
    preguntas = [f for f in filas if not es_cabecera(f)]
    contestadas = [f for f in preguntas if str(f.get("Respuesta", "")).strip()]
    return {
        "guia": guia or str(filas[0].get("CodigoGuia", "") or ""),
        "n_filas": len(filas),
        "n_cabeceras": len(filas) - len(preguntas),
        "n_preguntas": len(preguntas),
        "n_contestadas": len(contestadas),
        "indice_secciones": [
            {"punto": s["punto"], "titulo": s["titulo"],
             "n_preguntas": len(s["preguntas"])}
            for s in secciones
        ],
        "secciones": secciones,
        "filas": filas,
    }


def huecos_de_orden(filas: list) -> list:
    """CodigoOrden que faltan entre el primero y el ultimo.

    Un hueco significa que el cuestionario llego incompleto, y eso no se nota al
    leerlo: un cuestionario al que le faltan doce preguntas se rellena igual de
    bien y el papel sale con la misma pinta. Cuando la consulta iba por tramos,
    el motivo tipico era un tramo cortado por el limite de caracteres; ahora
    viene de una sola consulta, pero la comprobacion sigue valiendo para
    cualquier otra causa de perdida.
    """
    claves = sorted({orden_de(f) for f in filas if orden_de(f) >= 0})
    if not claves:
        return []
    return [n for n in range(claves[0], claves[-1] + 1) if n not in set(claves)]


# Una seccion entera se puede contestar con una sola entrada, y solo como «No aplica»: en la
# memoria normal (unas 440 preguntas) hay secciones enteras que no tocan al cliente -fondo de
# comercio, combinaciones de negocios, derechos de emision, coberturas- y escribirlas pregunta a
# pregunta con el mismo motivo es copiar lo mismo cientos de veces (registro del 04/12/2026). Un «Sí»
# lleva su evidencia y un «No» su importe, distintos en cada pregunta: esos no van en bloque.
RESPUESTA_POR_SECCION = 3


class RespuestasInvalidas(ValueError):
    """respuestas.json trae algo que no se puede leer sin adivinar."""

    def __init__(self, errores: list):
        super().__init__("; ".join(errores))
        self.errores = errores


def cargar_respuestas(ruta, cuestionario: dict) -> list:
    """Las entradas de respuestas.json, con las de seccion entera desplegadas pregunta a pregunta.

    Una entrada es `{"orden": N, "respuesta": …}` o `{"seccion": "P", "respuesta": 3, "motivo": …}`.
    Las sueltas salen tal cual y en su orden -repetidas o ajenas al cuestionario incluidas: las
    comprobaciones del papel tienen que verlas-, y despues una por cada pregunta de la seccion que
    no tenga entrada suelta, marcada con `seccion_entera`. Lanza RespuestasInvalidas si una
    entrada de seccion no es «No aplica», no trae motivo o nombra una seccion que no existe."""
    try:
        crudo = json.loads(Path(ruta).read_text(encoding="utf-8"))
    except FileNotFoundError:
        crudo = []
    lista = crudo["respuestas"] if isinstance(crudo, dict) else crudo
    secciones = {s["punto"]: s for s in cuestionario["secciones"] if s["preguntas"]}
    sueltas, bloques, errores = [], {}, []
    for r in lista:
        if "orden" in r or "seccion" not in r:
            sueltas.append(r)
            continue
        punto = str(r.get("seccion", "")).strip()
        if punto not in secciones:
            errores.append(f"la sección «{punto}» no existe en el cuestionario")
        elif entero_o_none(r.get("respuesta")) != RESPUESTA_POR_SECCION:
            errores.append(f"la sección {punto} va entera con «{r.get('respuesta')}», y por sección "
                           f"solo se contesta {RESPUESTA_POR_SECCION} ({RESPUESTAS[RESPUESTA_POR_SECCION]})")
        elif not str(r.get("motivo") or "").strip():
            errores.append(f"la sección {punto} va entera sin motivo")
        elif punto in bloques:
            errores.append(f"la sección {punto} lleva dos entradas de sección entera")
        else:
            bloques[punto] = r
    if errores:
        raise RespuestasInvalidas(errores)
    ya = {str(r.get("orden")) for r in sueltas}
    desplegadas = []
    for punto, b in bloques.items():
        for f in secciones[punto]["preguntas"]:
            if str(f["CodigoOrden"]) not in ya:
                desplegadas.append({"orden": str(f["CodigoOrden"]), "respuesta": RESPUESTA_POR_SECCION,
                                    "motivo": str(b["motivo"]).strip(),
                                    "evidencia": str(b.get("evidencia") or "").strip(),
                                    "seccion_entera": punto})
    return sueltas + desplegadas


def entero_o_none(bruto) -> int | None:
    texto = str(bruto if bruto is not None else "").strip()
    if not texto:
        return None
    try:
        return int(float(texto.replace(",", ".")))
    except ValueError:
        return None


def valor_celda(columna: str, bruto) -> object:
    """Convierte el valor que devuelve el API al tipo que lleva el .xlsx.

    El vacio siempre es celda vacia (`None`), nunca cadena vacia: el export de
    Gesia lo hace asi y es lo que probablemente espere el importador.
    """
    texto = str(bruto if bruto is not None else "").strip()
    if not texto:
        return None

    if columna in BOOLEANAS:
        return texto.lower() in ("true", "1", "-1", "si", "sí", "verdadero")
    if columna in ENTERAS:
        return entero_o_none(texto)
    if columna in TEXTO:
        return str(bruto)
    # AUTO
    return int(texto) if texto.lstrip("-").isdigit() else str(bruto)


# ── Comparacion con las respuestas que ya tenia el expediente ─────────────────
# La usan probar_calibracion.py (medir el skill) y generar_papel.py --comparar (la
# seccion del papel cuando el auditor elige «rehacer y comparar», registro del
# 03/12/2026). Una sola implementacion, para que el papel y la medida no cuenten distinto.

# `1` y `3` colapsan: los dos dicen que la pregunta no arroja hallazgo. Cual de los dos se
# pone es convencion de quien contesta, no criterio, y no se deduce de la memoria.
EJE = {1: "sin hallazgo", 2: "hallazgo", 3: "sin hallazgo", 4: "pendiente"}


def comparar_respuestas(filas: list, propuestas: dict) -> dict:
    """Las respuestas propuestas frente a las que ya tenia el cuestionario exportado.

    `filas` son las del cuestionario tal como salio del expediente, con su `Respuesta`;
    `propuestas` es {orden: {"respuesta", "motivo", ...}}. Solo se comparan las preguntas que
    tenian respuesta. Devuelve los recuentos, la matriz (previa, propuesta) y los casos: los de
    `fondo` discrepan en si hay hallazgo; los de `convencion` solo entre «Si» y «No aplica».
    """
    preguntas = [f for f in filas if not es_cabecera(f)]
    previas = {str(f["CodigoOrden"]): f for f in preguntas
               if entero_o_none(f.get("Respuesta")) in RESPUESTAS}
    matriz: dict = {}
    fondo, convencion = [], []
    for orden, fila in sorted(previas.items(), key=lambda x: orden_de(x[1])):
        propuesta = propuestas.get(orden)
        if propuesta is None or entero_o_none(propuesta.get("respuesta")) not in RESPUESTAS:
            continue
        previa, nueva = entero_o_none(fila["Respuesta"]), entero_o_none(propuesta["respuesta"])
        matriz[(previa, nueva)] = matriz.get((previa, nueva), 0) + 1
        if previa == nueva:
            continue
        caso = {"orden": orden, "fila": fila, "previa": previa, "propuesta": nueva,
                "motivo": str(propuesta.get("motivo") or "")}
        (convencion if EJE[previa] == EJE[nueva] else fondo).append(caso)
    comparadas = sum(matriz.values())
    return {"preguntas": len(preguntas), "con_previa": len(previas), "comparadas": comparadas,
            "iguales": sum(n for (a, b), n in matriz.items() if a == b),
            "mismo_fondo": comparadas - len(fondo), "matriz": matriz,
            "fondo": fondo, "convencion": convencion}


def lectura_discrepancia(previa: int, propuesta: int) -> str:
    """Que separa las dos respuestas, dicho sin decidir cual vale."""
    if previa == 4:
        return "el expediente la tenía pendiente"
    if propuesta == 4:
        return "la propuesta la deja pendiente"
    if previa == 2:
        return "el expediente marca que el desglose falta y la propuesta no"
    return "la propuesta marca que el desglose falta y el expediente no"
