# -*- coding: utf-8 -*-
"""El cuadre de las cuentas anuales del cliente con el expediente: lo comun.

Dos comparaciones, y las dos contra el saldo AUDITADO de Gesia (`SaldoAuditoria`: el del
cliente con los ajustes y las reclasificaciones aprobados; decision del auditor, 01/12/2026):

  * Estados. Cada linea del balance y de la cuenta de perdidas y ganancias que presenta el
    PDF, en sus dos columnas, contra la misma linea de la estructura de Gesia.
  * Cuadros. Los saldos inicial y final de los cuadros de la memoria contra las cuentas, o la
    linea, que el modelo dice que les corresponden. Las altas, bajas y traspasos no: el
    expediente no las guarda por cuenta.

El modelo transcribe y este modulo compara. Lo que sale son DIFERENCIAS entre dos cifras; si
alguna es una incorreccion lo decide el auditor (regla 2 del proyecto). No imprime nada:
devuelve datos, y el `main` de cada script imprime.

Lo que no es evidente y aqui se respeta:

  * El signo. La estructura de Gesia guarda el saldo crudo, Debe menos Haber: el activo en
    positivo, el patrimonio neto y el pasivo en negativo, y en la cuenta de resultados los
    ingresos en negativo y los gastos en positivo (lo confirman las dos consultas del MCP que
    ya se contrastaron contra Gesia: la de cifras del balance y la de la revision analitica de
    la PyG). Las cuentas anuales presentan el activo, el patrimonio neto y el pasivo en
    positivo, y en la cuenta de resultados los ingresos en positivo y los gastos en negativo.
    Asi que lo presentado es el crudo en el activo y el crudo cambiado de signo en todo lo
    demas. Es la regla del modelo oficial del PGC, no la de la revision analitica de Gesia, que
    da los epigrafes de resultados en magnitud.
  * Las columnas `SaldoAuditoria1..5` son posicionales: la 1 es el ejercicio mas reciente. El
    año sale siempre de `Auditorias`, nunca de la posicion.
  * Solo suman las cuentas asignadas a un epigrafe (`AsignadaCCAA`) y solo las lineas que
    admiten cuentas (`CuentasAsignables`): las mismas dos reglas de estados-financieros, porque
    el plan repite cada cuenta a varios niveles y la estructura trae sus propios subtotales.
  * Los subtotales se recalculan solo si se sabe de que se componen, y eso se comprueba contra
    la cifra que guarda Gesia, no se supone (regla 3 del proyecto).
"""

from __future__ import annotations

import io
import json
import re
import sys
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

ESTADO_BALANCE = "Balance"
ESTADO_PYG = "PyG"
ESTADOS = (ESTADO_BALANCE, ESTADO_PYG)

# La unidad en que presenta el PDF: (euros que vale una unidad, tolerancia en euros). La
# tolerancia es UNA unidad de presentacion: una cifra en euros no puede quedar a menos de
# medio euro de la exacta, y el ajuste a mano con que se cuadran los totales mueve una linea
# una unidad. Con centimos, la tolerancia es el centimo.
UNIDADES = {
    "centimos": (1.0, 0.01),
    "euros": (1.0, 1.0),
    "miles": (1000.0, 1000.0),
}

# Hasta cuantas unidades de presentacion una diferencia se marca «probable redondeo» cuando el
# PDF no lleva centimos. Las cuentas en euros o en miles se redondean linea a linea y el total
# se cuadra a mano, asi que un total puede separarse de la suma exacta en unas pocas unidades
# sin que haya error. Se marca, no se filtra: el auditor ve todas.
REDONDEO_UNIDADES = 5

# La diferencia trivial: el 5 % de la importancia relativa de trabajo (regla 7 del proyecto).
# Marca, no filtra (decision del auditor, 01/12/2026): la regla 4 del skill ya dice que la
# importancia relativa no borra hallazgos.
TRIVIAL_SOBRE_IR = 0.05

# Las comprobaciones internas del expediente son al centimo: son sumas de Gesia contra sumas
# de Gesia, sin redondeo de presentacion de por medio.
TOLERANCIA_EXPEDIENTE = 0.01

# Lo que se cita de una lista larga en un mensaje. Lo justo para localizarlo; el resto se cuenta.
MAX_CITA = 6

# La cuenta del resultado del ejercicio y los grupos de la cuenta de resultados, del PGC. Gesia
# lleva a la 129 el efecto de los ajustes de la PyG (ver ajustes_aprobados).
CUENTA_RESULTADO = "129"
GRUPOS_PYG = ("6", "7")

CUADRA = "cuadra"
SIGNO = "signo"
DIFERENCIA = "diferencia"
SIN_DATO = "sin_dato"

# En la PyG, dentro de un mismo numero de orden, primero el detalle y despues los subtotales
RANGO_CLASE = {"I": 0, "ST": 1, "T": 2}


class TranscripcionInvalida(Exception):
    """La transcripcion del modelo no se puede usar tal cual: hay que corregirla y repetir."""

    def __init__(self, errores: list):
        super().__init__("; ".join(errores))
        self.errores = errores


# ── utilidades, las mismas que lib_eeff de estados-financieros ──────────────────

def salida_utf8() -> None:
    """La consola de Windows es cp1252 y se atraganta con los acentos."""
    for flujo in ("stdout", "stderr"):
        f = getattr(sys, flujo, None)
        if f is not None and hasattr(f, "reconfigure"):
            try:
                f.reconfigure(encoding="utf-8")
            except Exception:
                pass


def leer_json(ruta: str):
    with io.open(ruta, encoding="utf-8-sig") as fh:
        return json.load(fh)


def filas_de(crudo) -> list:
    """exportar_consulta deja la lista pelada; se acepta tambien {"filas": [...]}."""
    if isinstance(crudo, dict):
        crudo = crudo.get("filas") or crudo.get("rows") or []
    return list(crudo or [])


def redondear(v: float) -> float:
    """Redondeo contable al centimo, el medio centimo hacia arriba. Sin el -0,00."""
    try:
        r = float(Decimal(str(v)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    except (InvalidOperation, ValueError):
        return 0.0
    return r + 0.0


def a_float(v) -> float:
    """Los importes del expediente llegan como numero o como texto con coma decimal."""
    if v is None or v == "":
        return 0.0
    if isinstance(v, (int, float)):
        return float(v)
    t = str(v).strip().replace(" ", "").replace("€", "")
    if "," in t and "." in t:
        t = t.replace(".", "").replace(",", ".")
    elif "," in t:
        t = t.replace(",", ".")
    try:
        return float(t)
    except ValueError:
        return 0.0


def es_si(v) -> bool:
    return str(v).strip().lower() in ("true", "sí", "si", "-1", "1", "yes")


def texto(v) -> str:
    return "" if v is None else str(v).strip()


def euros(v) -> str:
    """1234567.8 -> «1.234.567,80». Con signo menos delante si es negativo."""
    if v is None:
        return "—"
    s = f"{abs(redondear(v)):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return ("-" if redondear(v) < 0 else "") + s


def _citar(cosas: list) -> str:
    t = ", ".join(str(x) for x in cosas[:MAX_CITA])
    return t + (f" y {len(cosas) - MAX_CITA} más" if len(cosas) > MAX_CITA else "")


# ── el orden del modelo oficial, como estados-financieros ───────────────────────

def _tramo(v) -> tuple:
    t = texto(v)
    if not t:
        return (0, 0, "")
    if re.fullmatch(r"-?\d+", t):
        return (1, int(t), "")
    return (2, 0, t.lower())


def clave_orden(fila: dict) -> tuple:
    """El orden del modelo oficial, no el alfabetico. Ver lib_eeff._clave_orden: la PyG trae
    el suyo en `CodigoOrdenI` y el balance se reconstruye con sus tramos."""
    return (ESTADOS.index(texto(fila.get("Estado"))) if texto(fila.get("Estado")) in ESTADOS else 9,
            texto(fila.get("Activo_Pasivo")),
            _tramo(fila.get("CodigoOrdenI")),
            RANGO_CLASE.get(texto(fila.get("CodigoClase")).upper(), 0),
            _tramo(fila.get("CodigoSeccion")),
            _tramo(fila.get("CodigoEpigrafe")),
            _tramo(fila.get("CodigoDesglose")),
            _tramo(fila.get("CodigoSubDesglose")),
            texto(fila.get("CodigoCCAA")))


# ── los ejercicios ─────────────────────────────────────────────────────────────

def ejercicios(filas_auditorias: list) -> dict:
    """{'2025': '1', '2024': '2', ...}: el año de cada CodigoAuditoria."""
    res = {}
    for f in filas_auditorias or []:
        cod = texto(f.get("CodigoAuditoria"))
        anio = texto(f.get("Año") or f.get("Anio") or f.get("Ano"))
        if cod and anio:
            res[anio[:4]] = cod
    return res


# ── la estructura de los estados ───────────────────────────────────────────────

def presentado(fila: dict, crudo: float) -> float:
    """El saldo crudo de Gesia con el signo con que lo presentan las cuentas anuales."""
    if texto(fila.get("Estado")) == ESTADO_BALANCE and texto(fila.get("CodigoClase")).upper() == "A":
        return redondear(crudo)
    return redondear(-crudo)


class Estructura:
    """Las lineas del balance y de la PyG, con lo que vale cada una y de que se compone."""

    def __init__(self, filas: list):
        self.filas = sorted([f for f in filas or [] if texto(f.get("CodigoCCAA"))], key=clave_orden)
        self.por_codigo: dict = {}
        self.duplicados: list = []
        for f in self.filas:
            cod = texto(f.get("CodigoCCAA"))
            if cod in self.por_codigo:
                self.duplicados.append(cod)
            self.por_codigo[cod] = f
        self.hojas = [f for f in self.filas if es_si(f.get("CuentasAsignables"))]
        self._componentes: dict = {}

    def fila(self, codigo: str) -> dict | None:
        return self.por_codigo.get(texto(codigo))

    @staticmethod
    def es_cabecera(fila: dict) -> bool:
        """Las cabeceras de seccion de la PyG -«operaciones continuadas», «operaciones
        interrumpidas»- llevan `CodigoEpigrafe` '0' y arrastran el resultado TOTAL, no una cifra
        propia: en un expediente real, la de operaciones interrumpidas valia el resultado entero
        en una empresa que no tiene ninguna (medido el 01/12/2026). No son lineas: no se cuadran."""
        return (texto(fila.get("Estado")) == ESTADO_PYG and texto(fila.get("CodigoEpigrafe")) == "0"
                and not es_si(fila.get("CuentasAsignables")))

    @staticmethod
    def crudo(fila: dict, idx: str) -> float:
        return redondear(a_float(fila.get("SaldoAuditoria" + str(idx))))

    def candidatos(self, fila: dict) -> list:
        """Las composiciones posibles de una linea que no admite cuentas, de mas a menos obvia.

        Balance y epigrafes de la PyG: las lineas cuyo codigo empieza por el suyo -«Activo A)I.»
        abarca «Activo A)I.1.», y el punto final evita que abarque «Activo A)II.»-; y si no hay
        ninguna y es del balance, todo su lado, que es lo que vale un «TOTAL ACTIVO». Subtotales
        de la PyG: o las lineas desde el subtotal anterior (el resultado de explotacion, el
        financiero) o todas las anteriores (el resultado antes de impuestos, el del ejercicio).
        """
        cod, estado = texto(fila.get("CodigoCCAA")), texto(fila.get("Estado"))
        clase = texto(fila.get("CodigoClase")).upper()
        hojas = [h for h in self.hojas if texto(h.get("Estado")) == estado]
        if estado == ESTADO_PYG and clase in ("T", "ST"):
            pyg = [f for f in self.filas if texto(f.get("Estado")) == ESTADO_PYG]
            pos = pyg.index(fila)
            anteriores = [f for f in pyg[:pos] if es_si(f.get("CuentasAsignables"))]
            inicio = max((i for i, f in enumerate(pyg[:pos])
                          if texto(f.get("CodigoClase")).upper() in ("T", "ST")), default=-1)
            bloque = [f for f in pyg[inicio + 1:pos] if es_si(f.get("CuentasAsignables"))]
            return [c for c in (bloque, anteriores) if c]
        por_prefijo = [h for h in hojas if texto(h.get("CodigoCCAA")).startswith(cod)
                       and texto(h.get("CodigoCCAA")) != cod]
        if por_prefijo:
            return [por_prefijo]
        if estado == ESTADO_BALANCE:
            lado = [h for h in hojas if texto(h.get("Activo_Pasivo")) == texto(fila.get("Activo_Pasivo"))]
            return [lado] if lado else []
        return []

    def componentes(self, fila: dict, indices: list) -> list | None:
        """Las lineas con cuentas que suman lo que Gesia guarda en esta linea, comprobado en
        cada ejercicio de `indices`. None si ninguna composicion lo reproduce."""
        cod = texto(fila.get("CodigoCCAA"))
        if es_si(fila.get("CuentasAsignables")):
            return [fila]
        clave = (cod, tuple(indices))
        if clave in self._componentes:
            return self._componentes[clave]
        elegido = None
        for comp in self.candidatos(fila):
            if all(abs(redondear(sum(self.crudo(h, i) for h in comp)) - self.crudo(fila, i))
                   <= TOLERANCIA_EXPEDIENTE for i in indices):
                elegido = comp
                break
        self._componentes[clave] = elegido
        return elegido

    @staticmethod
    def presentada(hoja: str, transcritos: set) -> bool:
        """Si el PDF presenta una linea con cuentas, ella misma, desglosada o agregada.

        La presenta si la transcribe, si transcribe algun desglose suyo, o si su epigrafe mas
        cercano transcrito no se desglosa en el PDF: es el modelo abreviado, que da «I.
        Inmovilizado intangible» sin sus partidas. Pero si ese epigrafe SI se desglosa y la linea
        no esta entre sus partidas, no esta presentada: el PDF da «A) ACTIVO NO CORRIENTE», su I y
        su II, y la III con saldo en Gesia falta, por mucho que el total la abarque.
        """
        if hoja in transcritos or any(t.startswith(hoja) for t in transcritos):
            return True
        ancestros = [t for t in transcritos if hoja.startswith(t)]
        if not ancestros:
            return False
        cercano = max(ancestros, key=len)
        return not any(t != cercano and t.startswith(cercano) for t in transcritos)


def balance_cuadra(est: Estructura, idx: str) -> float:
    """Activo + Pasivo sobre las lineas con cuentas. En crudo, un balance cuadrado suma cero."""
    return redondear(sum(Estructura.crudo(h, idx) for h in est.hojas
                         if texto(h.get("Estado")) == ESTADO_BALANCE))


# ── el plan de cuentas ─────────────────────────────────────────────────────────

class Plan:
    """El plan de cuentas de un ejercicio, con lo que vale cada cuenta.

    El plan repite la misma cuenta a varios niveles —«21», «211», «2110», «21100001»—, y cada
    nivel lleva el saldo de lo que cuelga de el MAS lo suyo propio: el auditor apunta los ajustes
    y reclasificaciones a la cuenta de tres o cuatro digitos, no a la subcuenta, y ese importe
    esta en la cuenta y no en ninguna de sus subcuentas (medido el 01/12/2026: casi todas las
    cuentas que no valen la suma de sus subcuentas lo explica su propio ajuste; las demas son
    la 129 y la contrapartida del grupo 0). Por eso, para un prefijo se toma la cuenta que se
    llama asi si existe, que lo lleva todo; y si no existe, las cuentas mas altas que empiezan
    por el, avisando si por encima hay un importe propio que no se puede repartir.
    """

    def __init__(self, saldos: dict):
        self.saldos = {texto(k): redondear(v) for k, v in saldos.items() if texto(k)}
        self._padre: dict = {}
        for c in self.saldos:
            padre = None
            for n in range(len(c) - 1, 0, -1):
                if c[:n] in self.saldos:
                    padre = c[:n]
                    break
            self._padre[c] = padre
        self._hijos: dict = {}
        for c, p in self._padre.items():
            if p is not None:
                self._hijos.setdefault(p, []).append(c)

    def cuentas_de(self, prefijos: list) -> list:
        """Las cuentas que suman lo de los prefijos, cada importe una sola vez."""
        limpios = sorted({texto(p) for p in prefijos if texto(p)}, key=len)
        # un prefijo dentro de otro ya esta contado: «21» y «211» son «21»
        propios = [p for i, p in enumerate(limpios) if not any(p.startswith(q) for q in limpios[:i])]
        res = []
        for p in propios:
            if p in self.saldos:
                res.append(p)
                continue
            res += [c for c in self.saldos if c.startswith(p)
                    and (self._padre[c] is None or not self._padre[c].startswith(p))]
        return sorted(set(res))

    def suma(self, prefijos: list) -> tuple:
        """(importe, cuentas sumadas). Importe None si ninguna cuenta del plan empieza asi."""
        cuentas = self.cuentas_de(prefijos)
        if not cuentas:
            return None, []
        return redondear(sum(self.saldos[c] for c in cuentas)), cuentas

    def propio(self, cuenta: str) -> float:
        """Lo que una cuenta lleva ademas de sus subcuentas: su ajuste o reclasificacion."""
        if cuenta not in self._hijos:
            return 0.0
        return redondear(self.saldos[cuenta] - sum(self.saldos[h] for h in self._hijos[cuenta]))

    def propio_encima(self, prefijos: list) -> list:
        """[(cuenta, importe)] de las cuentas por encima de un prefijo SIN cuenta propia que
        llevan un importe suyo: no se sabe a que subcuenta corresponde, asi que la suma del
        prefijo no lo incluye. Vacia si todos los prefijos tienen cuenta propia."""
        res = []
        for p in {texto(x) for x in prefijos if texto(x)}:
            if p in self.saldos:
                continue
            for n in range(len(p) - 1, 0, -1):
                a = p[:n]
                if a in self.saldos and abs(self.propio(a)) > TOLERANCIA_EXPEDIENTE:
                    res.append((a, self.propio(a)))
        return sorted(set(res))


def planes(filas_cuentas: list) -> tuple:
    """({CodigoAuditoria: Plan auditado}, Plan del cliente del ejercicio, {CodigoAuditoria: filas}).

    `SaldoCliente`, `SaldoAj` y `SaldoRec` son de `Cuentas`, que es del ejercicio en curso: solo
    valen en las filas de CodigoAuditoria 1."""
    filas: dict = {}
    for f in filas_cuentas:
        filas.setdefault(texto(f.get("CodigoAuditoria")) or "1", []).append(f)
    auditado = {k: Plan({texto(f.get("Cuenta")): a_float(f.get("SaldoAuditoria")) for f in v})
                for k, v in filas.items()}
    cliente = Plan({texto(f.get("Cuenta")): a_float(f.get("SaldoCliente")) for f in filas.get("1", [])})
    return auditado, cliente, filas


def asignadas_por_linea(actuales: list, campo: str) -> dict:
    """{CodigoCCAA: suma cruda de las cuentas ASIGNADAS a esa linea} del ejercicio en curso."""
    res: dict = {}
    for c in actuales:
        if not es_si(c.get("AsignadaCCAA")):
            continue
        cod = texto(c.get("CodigoCCAA"))
        if cod:
            res[cod] = redondear(res.get(cod, 0.0) + a_float(c.get(campo)))
    return res


# ── el contrato: lo que se asume, comprobado en ejecucion ──────────────────────

def contrato(est: Estructura, ejer: dict, filas_por_ej: dict, ajustes: list, indices: list) -> dict:
    """Comprueba lo que el cuadre da por cierto. Devuelve:

        {"aborta": motivo o "", "avisos": [...], "comprobaciones": [...], "cliente": bool}

    Aborta lo que haria falsas todas las cifras; avisa de lo que solo resta alcance.
    """
    avisos, hechas = [], []
    anios = {v: k for k, v in ejer.items()}
    actuales = filas_por_ej.get("1", [])
    if not actuales:
        return {"aborta": "la exportación de cuentas no trae ninguna del ejercicio en curso "
                          "(CodigoAuditoria 1): sin ellas no se puede comprobar el expediente",
                "avisos": [], "comprobaciones": [], "cliente": False}
    if "1" not in anios:
        return {"aborta": "la tabla Auditorias no dice qué año es el ejercicio en curso "
                          "(CodigoAuditoria 1): sin eso no se sabe con qué columna comparar",
                "avisos": [], "comprobaciones": [], "cliente": False}
    if not est.hojas:
        return {"aborta": "la estructura del balance y la cuenta de pérdidas y ganancias no tiene "
                          "ninguna línea que admita cuentas", "avisos": [], "comprobaciones": [],
                "cliente": False}
    if est.duplicados:
        return {"aborta": "la estructura repite códigos de línea (" + _citar(sorted(set(est.duplicados)))
                          + "): no se puede saber a cuál corresponde cada línea de las cuentas",
                "avisos": [], "comprobaciones": [], "cliente": False}

    for i in indices:
        d = balance_cuadra(est, i)
        if abs(d) > TOLERANCIA_EXPEDIENTE:
            return {"aborta": f"el balance del expediente de {anios.get(i, i)} no cuadra: el activo y "
                              f"el patrimonio neto + pasivo difieren en {euros(d)} €. Con el balance de "
                              "Gesia descuadrado no hay contra qué comparar", "avisos": [],
                    "comprobaciones": [], "cliente": False}
    hechas.append("El balance del expediente cuadra en " + ", ".join(anios.get(i, i) for i in indices)
                  + ": activo = patrimonio neto + pasivo.")

    asignado = asignadas_por_linea(actuales, "SaldoAuditoria")
    rotas = []
    for h in est.hojas:
        cod = texto(h.get("CodigoCCAA"))
        if abs(asignado.get(cod, 0.0) - Estructura.crudo(h, "1")) > TOLERANCIA_EXPEDIENTE:
            rotas.append(texto(h.get("CodigoAMostrar")) or cod)
    if rotas:
        return {"aborta": f"{len(rotas)} líneas de los estados del expediente no valen la suma de las "
                          f"cuentas asignadas a ellas ({_citar(rotas)}): Gesia no ha recalculado los "
                          "estados después del último cambio. Hay que recalcularlos en Gesia y repetir",
                "avisos": [], "comprobaciones": [], "cliente": False}
    hechas.append(f"Cada línea de los estados del expediente de {anios['1']} ({len(est.hojas)} con "
                  "cuentas) vale la suma de las cuentas asignadas a ella.")
    # Los ejercicios anteriores: si no casan, solo se avisa. La asignacion de cuentas a lineas
    # puede haber cambiado de un año a otro, y eso no hace falsa la cifra que Gesia guarda.
    for i in indices:
        if i == "1" or not filas_por_ej.get(i):
            continue
        asig = asignadas_por_linea(filas_por_ej[i], "SaldoAuditoria")
        malas = [texto(h.get("CodigoAMostrar")) or texto(h.get("CodigoCCAA")) for h in est.hojas
                 if abs(asig.get(texto(h.get("CodigoCCAA")), 0.0) - Estructura.crudo(h, i))
                 > TOLERANCIA_EXPEDIENTE]
        if malas:
            avisos.append(f"En {anios.get(i, i)}, {len(malas)} líneas de los estados del expediente no "
                          f"valen la suma de las cuentas asignadas a ellas en ese ejercicio "
                          f"({_citar(malas)}): se compara con la cifra que guarda Gesia en la línea.")

    cliente = True

    def cadena(c: dict) -> float:
        return redondear(a_float(c.get("SaldoCliente")) + a_float(c.get("SaldoAj")) + a_float(c.get("SaldoRec")))

    rotas = [c for c in actuales if abs(cadena(c) - a_float(c.get("SaldoAuditoria"))) > TOLERANCIA_EXPEDIENTE]
    cadena_rota = [texto(c.get("Cuenta")) for c in rotas]
    if cadena_rota:
        cliente = False
        # Con las cifras de cada cuenta y los apuntes que tiene el expediente: sin eso, el aviso no
        # dejaba ver de donde podia venir, y con cero asientos se lee de otra manera (registro del
        # 04/12/2026). Se describe; la causa la mira el auditor en la cuenta.
        n_apuntes = sum(int(a_float(a.get("Apuntes"))) for a in ajustes or [])
        cifras = "; ".join(f"{texto(c.get('Cuenta'))}: auditado {euros(a_float(c.get('SaldoAuditoria')))}, "
                           f"cliente + ajustes + reclasificaciones {euros(cadena(c))}" for c in rotas[:4])
        avisos.append(f"En {len(cadena_rota)} cuentas el saldo auditado no es cliente + ajustes + "
                      f"reclasificaciones ({cifras}" + ("; …" if len(rotas) > 4 else "") + "). "
                      + ("El expediente no tiene ningún asiento de ajuste ni de reclasificación del "
                         "auditor. " if not n_apuntes else
                         f"Los asientos del auditor suman {n_apuntes} apuntes en el expediente. ")
                      + "No se dice qué diferencias coinciden con el saldo del cliente antes de ajustes.")
    else:
        hechas.append(f"En las {len(actuales)} cuentas del ejercicio, saldo auditado = cliente + "
                      "ajustes + reclasificaciones.")

    veredicto = ajustes_aprobados(actuales, ajustes)
    if veredicto["aborta"]:
        return {"aborta": veredicto["aborta"], "avisos": avisos, "comprobaciones": hechas,
                "cliente": False}
    if veredicto["aviso"]:
        avisos.append(veredicto["aviso"])
    if veredicto["comprobacion"]:
        hechas.append(veredicto["comprobacion"])
    return {"aborta": "", "avisos": avisos, "comprobaciones": hechas, "cliente": cliente}


def ajustes_aprobados(actuales: list, ajustes: list) -> dict:
    """Que el saldo auditado recoja los ajustes APROBADOS y no los demas.

    Se contrasta, cuenta a cuenta, el ajuste que guarda Gesia (`SaldoAj`, y con las
    reclasificaciones `SaldoAj` + `SaldoRec`) con los apuntes de los asientos de ajuste, los
    aprobados por un lado y los no aprobados por otro. Si el saldo recoge solo los aprobados,
    bien. Si recoge tambien los no aprobados, el cuadre compararia contra una cifra que no es la
    del expediente auditado: aborta. Y si no casa con ninguna de las dos, avisa: no se ha podido
    comprobar, pero tampoco hay prueba de que este mal.
    """
    aprob: dict = {}
    no_aprob: dict = {}
    for a in ajustes or []:
        cta = texto(a.get("Cuenta"))
        neto = a_float(a.get("Debe")) - a_float(a.get("Haber"))
        destino = aprob if es_si(a.get("Aprobado")) else no_aprob
        destino[cta] = redondear(destino.get(cta, 0.0) + neto)
    por_cta = {texto(c.get("Cuenta")): c for c in actuales}
    cuentas = sorted(set(aprob) | set(no_aprob))
    hay_no_aprobados = any(abs(v) > TOLERANCIA_EXPEDIENTE for v in no_aprob.values())
    if not cuentas:
        movidas = [c for c, f in por_cta.items()
                   if abs(a_float(f.get("SaldoAj"))) > TOLERANCIA_EXPEDIENTE]
        if not movidas:
            return {"aborta": "", "aviso": "", "comprobacion":
                    "El expediente no tiene asientos de ajuste: el saldo auditado es el del cliente, "
                    "más las reclasificaciones si las hay."}
        return {"aborta": "", "comprobacion": "", "aviso":
                "Hay cuentas con ajuste en Gesia pero ningún asiento de ajuste en el expediente: no se "
                "ha podido comprobar que el saldo auditado recoja solo los ajustes aprobados."}

    def neto(origen: dict, cta: str) -> float:
        """El ajuste que se espera en una cuenta. En la del resultado, Gesia le suma el efecto de
        todos los ajustes de la PyG (grupos 6 y 7) a los apuntes que la tocan directamente: medido
        el 01/12/2026, al centimo, en un expediente real."""
        v = origen.get(cta, 0.0)
        if cta == CUENTA_RESULTADO:
            v += sum(x for c, x in origen.items() if c[:1] in GRUPOS_PYG)
        return v

    def casa(campo_rec: bool, con_no_aprobados: bool) -> bool:
        for cta in cuentas:
            f = por_cta.get(cta)
            if f is None:
                return False
            guardado = a_float(f.get("SaldoAj")) + (a_float(f.get("SaldoRec")) if campo_rec else 0.0)
            esperado = neto(aprob, cta) + (neto(no_aprob, cta) if con_no_aprobados else 0.0)
            if abs(redondear(guardado) - redondear(esperado)) > TOLERANCIA_EXPEDIENTE:
                return False
        return True

    if casa(True, False) or casa(False, False):
        if hay_no_aprobados:
            return {"aborta": "", "aviso": "", "comprobacion":
                    f"El saldo auditado recoge los ajustes aprobados y no los que están sin aprobar: "
                    f"comprobado cuenta a cuenta en las {len(cuentas)} cuentas con asientos de ajuste."}
        return {"aborta": "", "aviso": "", "comprobacion":
                f"El saldo auditado recoge los ajustes del expediente, todos aprobados: comprobado "
                f"cuenta a cuenta en las {len(cuentas)} cuentas con asientos de ajuste."}
    if hay_no_aprobados and (casa(True, True) or casa(False, True)):
        sin = [c for c in cuentas if abs(no_aprob.get(c, 0.0)) > TOLERANCIA_EXPEDIENTE]
        return {"aviso": "", "comprobacion": "", "aborta":
                f"el saldo auditado de Gesia recoge también ajustes sin aprobar (cuentas {_citar(sin)}), y "
                "el cuadre tiene que hacerse contra el saldo después de los ajustes aprobados. Hay que "
                "revisar en Gesia la casilla de aprobado de esos asientos y repetir"}
    return {"aborta": "", "comprobacion": "", "aviso":
            "No se ha podido comprobar que el saldo auditado recoja solo los ajustes aprobados: el "
            "ajuste que guarda Gesia no coincide, cuenta a cuenta, con los apuntes de los asientos "
            "de ajuste. Las cifras se comparan igualmente contra el saldo auditado de Gesia."}


# ── la transcripcion del modelo ────────────────────────────────────────────────

def _anio(v) -> str:
    t = texto(v)
    return t if re.fullmatch(r"\d{4}", t) else ""


def _numero(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def codigos(v) -> list:
    """El `codigo` (o la `linea`) de una transcripcion como lista. Una linea del PDF puede ser
    la suma de varias de Gesia: unas cuentas del modelo PYME contra un expediente con la
    estructura del normal, donde «Otros acreedores» son cinco lineas (medido el 01/12/2026)."""
    if v is None:
        return []
    if isinstance(v, list):
        return [texto(x) for x in v]
    return [texto(v)]


def rotulo_de(filas: list, rotulo_pdf: str = "") -> str:
    """El rotulo de una o varias lineas de Gesia. Una: la linea entera. Varias: el rotulo del
    PDF, que es lo que el auditor busca en las cuentas, y los codigos de Gesia que suma —con
    los conceptos de cinco lineas no cabe en una celda—."""
    def uno(f):
        return rotulo({"estado": texto(f.get("Estado")), "codigo": texto(f.get("CodigoCCAA")),
                       "mostrar": texto(f.get("CodigoAMostrar")), "concepto": texto(f.get("Concepto"))})
    if len(filas) == 1:
        return uno(filas[0])
    lado = uno(filas[0]).split(" ", 1)[0]
    refs = []
    for f in filas:
        partes = texto(f.get("CodigoCCAA")).split(" ", 1)
        if texto(f.get("Estado")) == ESTADO_PYG:
            ref = _ref_pyg(f.get("CodigoCCAA"), f.get("CodigoAMostrar"))
        else:
            ref = texto(f.get("CodigoAMostrar")) if len(partes) < 2 else partes[1]
        refs.append(ref)
    nombre = texto(rotulo_pdf) or texto(filas[0].get("Concepto"))
    return f"{lado} {nombre} (líneas {' + '.join(refs)})"


def validar(cifras: dict, est: Estructura) -> list:
    """Los errores de la transcripcion, en frases que dicen que corregir. Vacia si vale."""
    errores = []
    if not isinstance(cifras, dict):
        return ["la transcripción tiene que ser un objeto con «unidad», «estados» y «cuadros»"]
    if texto(cifras.get("unidad")) not in UNIDADES:
        errores.append("«unidad» tiene que ser una de " + ", ".join(UNIDADES)
                       + f" (dice «{texto(cifras.get('unidad'))}»)")
    estados = cifras.get("estados")
    if not isinstance(estados, list) or not estados:
        errores.append("«estados» tiene que ser la lista de líneas del balance y la cuenta de "
                       "pérdidas y ganancias del PDF, y está vacía o falta")
        estados = []
    vistos: dict = {}
    for n, e in enumerate(estados, start=1):
        donde = f"estados[{n}]"
        if not isinstance(e, dict):
            errores.append(donde + " no es un objeto")
            continue
        estado, cod = texto(e.get("estado")), e.get("codigo")
        if estado not in ESTADOS:
            errores.append(f"{donde}: «estado» tiene que ser Balance o PyG")
        if isinstance(cod, list) and not cod:
            errores.append(f"{donde}: «codigo» es una lista vacía: pon null si no tiene equivalente")
        for c in codigos(cod):
            fila = est.fila(c)
            if fila is None:
                errores.append(f"{donde}: el código «{c}» no es de ninguna línea de Gesia "
                               "(cópialo de mostrar_estructura.py, o pon null si no tiene equivalente)")
            elif texto(fila.get("Estado")) != estado:
                errores.append(f"{donde}: el código «{c}» es de {texto(fila.get('Estado'))}, "
                               f"no de {estado}")
            elif Estructura.es_cabecera(fila):
                errores.append(f"{donde}: «{c}» es una cabecera de sección de la PyG, no una "
                               "línea: arrastra el resultado total. Si el PDF le pone importe, va con null")
            else:
                if c in vistos:
                    errores.append(f"{donde}: el código «{c}» ya lo lleva {vistos[c]}. "
                                   "Una línea de Gesia, una línea transcrita")
                vistos[c] = donde
        if not texto(e.get("texto")):
            errores.append(f"{donde}: falta «texto», el rótulo de la línea tal como lo imprime el PDF")
        if not (isinstance(e.get("pagina"), int) and not isinstance(e.get("pagina"), bool)
                and e.get("pagina") >= 1):
            errores.append(f"{donde}: «pagina» tiene que ser el número de página del fichero PDF")
        imp = e.get("importes")
        if not isinstance(imp, dict) or not imp:
            errores.append(f"{donde}: «importes» tiene que ser {{\"<año>\": <importe>}}, con las dos "
                           "columnas del PDF")
            continue
        for k, v in imp.items():
            if not _anio(k):
                errores.append(f"{donde}: «{k}» no es un año de cuatro cifras")
            if not _numero(v):
                errores.append(f"{donde}: el importe de {k} tiene que ser un número, no «{v}»")
    cuadros = cifras.get("cuadros", [])
    if not isinstance(cuadros, list):
        errores.append("«cuadros» tiene que ser una lista (vacía si la memoria no trae ninguno)")
        cuadros = []
    for n, c in enumerate(cuadros, start=1):
        donde = f"cuadros[{n}]"
        if not isinstance(c, dict):
            errores.append(donde + " no es un objeto")
            continue
        for campo in ("nota", "cuadro", "concepto"):
            if not texto(c.get(campo)):
                errores.append(f"{donde}: falta «{campo}»")
        if not (isinstance(c.get("pagina"), int) and not isinstance(c.get("pagina"), bool)
                and c.get("pagina") >= 1):
            errores.append(f"{donde}: «pagina» tiene que ser el número de página del fichero PDF")
        if not _anio(c.get("anio")):
            errores.append(f"{donde}: «anio» tiene que ser el año del cierre al que corresponde el "
                           "saldo (el saldo inicial de 2025 es el cierre de 2024)")
        if not _numero(c.get("importe")):
            errores.append(f"{donde}: «importe» tiene que ser un número")
        cuentas, linea = c.get("cuentas"), c.get("linea")
        if (cuentas is None) == (linea is None):
            errores.append(f"{donde}: lleva «cuentas» o «linea», una de las dos")
        elif cuentas is not None:
            if not (isinstance(cuentas, list) and cuentas
                    and all(re.fullmatch(r"\d+", texto(x)) for x in cuentas)):
                errores.append(f"{donde}: «cuentas» tiene que ser una lista de prefijos de cuenta, "
                               "solo cifras («21», «281»)")
        elif not codigos(linea):
            errores.append(f"{donde}: «linea» es una lista vacía")
        else:
            for c in codigos(linea):
                if est.fila(c) is None:
                    errores.append(f"{donde}: la línea «{c}» no es de ninguna línea de Gesia")
                elif Estructura.es_cabecera(est.fila(c)):
                    errores.append(f"{donde}: «{c}» es una cabecera de sección de la PyG, no una línea")
    return errores


# ── la comparacion ─────────────────────────────────────────────────────────────

def comparar(pdf: float, gesia: float | None, tol: float, magnitud: bool = False) -> tuple:
    """(clase, diferencia). La diferencia es PDF menos Gesia, en euros.

    En los estados cuenta el signo, porque el PDF lo presenta; si solo difiere el signo, se dice
    aparte. En los cuadros de la memoria se compara en valor absoluto: un cuadro de inmovilizado
    da la amortizacion acumulada en positivo o entre parentesis segun quien lo redacte."""
    if gesia is None:
        return SIN_DATO, None
    if magnitud:
        d = redondear(abs(pdf) - abs(gesia))
        return (CUADRA if abs(d) <= tol + 1e-9 else DIFERENCIA), d
    d = redondear(pdf - gesia)
    if abs(d) <= tol + 1e-9:
        return CUADRA, d
    if abs(abs(pdf) - abs(gesia)) <= tol + 1e-9:
        return SIGNO, d
    return DIFERENCIA, d


def observar(item: dict, cliente: float | None, tol: float, factor: float, trivial: float | None,
             unidad: str, magnitud: bool = False) -> None:
    """Las marcas de una diferencia: lo que la explica o la situa. Ninguna la borra."""
    if item["clase"] != DIFERENCIA:
        return
    pdf, d = item["pdf"], item["diferencia"]
    if cliente is not None:
        item["cliente"] = cliente
        cerca = abs(abs(pdf) - abs(cliente)) if magnitud else abs(pdf - cliente)
        item["coincide_cliente"] = cerca <= tol + 1e-9
    if trivial is not None:
        item["trivial"] = abs(d) < trivial
    if unidad != "centimos":
        item["redondeo"] = abs(d) <= REDONDEO_UNIDADES * factor + 1e-9


def cuadrar(estructura: list, filas_ejercicios: list, filas_cuentas: list, filas_ajustes: list,
            cifras: dict, ir_t: float | None) -> dict:
    """El cuadre entero. Lanza TranscripcionInvalida si hay que corregir la transcripcion; si
    es el expediente el que no permite cuadrar, devuelve {"estado": "no_realizado", ...}."""
    est = Estructura(estructura)
    errores = validar(cifras, est)
    if errores:
        raise TranscripcionInvalida(errores)

    unidad = texto(cifras.get("unidad"))
    factor, tol = UNIDADES[unidad]
    ejer = ejercicios(filas_ejercicios)
    trivial = redondear(ir_t * TRIVIAL_SOBRE_IR) if ir_t and ir_t > 0 else None
    base = {"unidad": unidad, "tolerancia": tol, "ir_t": ir_t, "trivial": trivial,
            "ejercicios": ejer}

    anios_pdf = sorted({_anio(k) for e in cifras["estados"] for k in e["importes"]}, reverse=True)
    indices = [ejer[a] for a in anios_pdf if a in ejer] or (["1"] if "1" in ejer.values() else [])
    planes_aud, plan_cli, filas_por_ej = planes(filas_cuentas)
    actuales = filas_por_ej.get("1", [])
    con = contrato(est, ejer, filas_por_ej, filas_ajustes, sorted(set(indices)))
    if con["aborta"]:
        return {**base, "estado": "no_realizado", "motivo": con["aborta"], "avisos": con["avisos"],
                "comprobaciones": con["comprobaciones"]}
    avisos = list(con["avisos"])
    if trivial is None:
        avisos.append("No se ha indicado la importancia relativa de trabajo: las diferencias no "
                      "llevan la marca de trivialidad.")
    con_cliente = con["cliente"]
    cli_linea = asignadas_por_linea(actuales, "SaldoCliente") if con_cliente else {}

    def valor_linea(fila: dict, idx: str) -> float:
        return presentado(fila, Estructura.crudo(fila, idx))

    def cliente_linea(fila: dict) -> float | None:
        if not con_cliente:
            return None
        comp = est.componentes(fila, sorted(set(indices)))
        if comp is None:
            return None
        return presentado(fila, sum(cli_linea.get(texto(h.get("CodigoCCAA")), 0.0) for h in comp))

    def suma_lineas(filas: list, idx: str) -> float:
        return redondear(sum(valor_linea(f, idx) for f in filas))

    def cliente_lineas(filas: list) -> float | None:
        valores = [cliente_linea(f) for f in filas]
        return None if any(v is None for v in valores) else redondear(sum(valores))

    # ── los estados ──
    lineas, sin_corr = [], []
    for e in cifras["estados"]:
        filas = [est.fila(c) for c in codigos(e.get("codigo"))]
        for anio in sorted(e["importes"], reverse=True):
            pdf = redondear(e["importes"][anio] * factor)
            if not filas:
                # una linea sin equivalente y a cero no dice nada: el «-» de la columna comparativa
                if abs(pdf) > tol:
                    sin_corr.append({"estado": e["estado"], "texto": texto(e["texto"]),
                                     "pagina": e["pagina"], "anio": anio, "pdf": pdf})
                continue
            idx = ejer.get(anio)
            gesia = suma_lineas(filas, idx) if idx else None
            clase, d = comparar(pdf, gesia, tol)
            item = {"estado": e["estado"], "codigo": " + ".join(codigos(e["codigo"])),
                    "mostrar": texto(filas[0].get("CodigoAMostrar")),
                    "concepto": texto(filas[0].get("Concepto")),
                    "rotulo": rotulo_de(filas, texto(e["texto"])),
                    "texto": texto(e["texto"]), "pagina": e["pagina"], "anio": anio, "pdf": pdf,
                    "gesia": gesia, "clase": clase, "diferencia": d}
            observar(item, cliente_lineas(filas) if idx == "1" else None, tol, factor, trivial, unidad)
            lineas.append(item)

    # ── lo que Gesia tiene y el PDF no presenta ──
    no_presentadas = []
    for anio in anios_pdf:
        idx = ejer.get(anio)
        if not idx:
            continue
        for h in est.hojas:
            v = valor_linea(h, idx)
            if abs(v) <= tol:
                continue
            estado, cod = texto(h.get("Estado")), texto(h.get("CodigoCCAA"))
            transcritos = {c for e in cifras["estados"] for c in codigos(e.get("codigo"))
                           if texto(e["estado"]) == estado and anio in e["importes"]}
            if Estructura.presentada(cod, transcritos):
                continue
            no_presentadas.append({"estado": estado, "codigo": cod, "mostrar": texto(h.get("CodigoAMostrar")),
                                   "concepto": texto(h.get("Concepto")), "anio": anio, "gesia": v})

    # ── las diferencias que se compensan: clasificacion entre lineas ──
    # El mismo importe con signo contrario en dos lineas del mismo estado y ejercicio, con los
    # totales cuadrados, es una partida presentada en otra linea que la de Gesia: medido el
    # 01/12/2026, los saldos con empresas del grupo presentados en «Otros deudores» y «Otros
    # acreedores» dieron cuatro parejas exactas. Se dice; no se borra ninguna.
    # Solo dentro del mismo epigrafe -clientes y otros deudores, proveedores y otros
    # acreedores-: entre lineas cualesquiera, dos diferencias iguales por casualidad se
    # emparejarian sin serlo. Y solo si la pareja es unica.
    def misma(x: dict, y: dict) -> bool:
        return (y["estado"] == x["estado"] and y["anio"] == x["anio"]
                and epigrafe(y.get("codigo")) == epigrafe(x.get("codigo")))

    difs = [x for x in lineas if x["clase"] == DIFERENCIA]
    for x in difs:
        pareja = [y for y in difs if y is not x and misma(x, y)
                  and abs(x["diferencia"] + y["diferencia"]) <= tol + 1e-9]
        if len(pareja) == 1:
            x["compensa"] = rotulo(pareja[0])

    # La misma partida cuando Gesia la tiene en una linea que el PDF no presenta: la otra mitad
    # de la pareja no sale como diferencia sino entre las no presentadas, y la diferencia de la
    # linea del PDF es exactamente el saldo de esa (registro del 04/12/2026, en los ingresos
    # financieros). Mismo epigrafe y pareja unica por los dos lados.
    def recoge(x: dict, n: dict) -> bool:
        return misma(x, n) and abs(x["diferencia"] - n["gesia"]) <= tol + 1e-9

    libres = [x for x in difs if not x.get("compensa")]
    for n in no_presentadas:
        cand = [x for x in libres if recoge(x, n)]
        if len(cand) == 1 and sum(1 for m in no_presentadas if recoge(cand[0], m)) == 1:
            cand[0]["recoge"] = rotulo(n)
            n["presentada_en"] = rotulo(cand[0])

    # ── los cuadros de la memoria ──
    cuadros = []
    for c in cifras.get("cuadros", []):
        anio = _anio(c["anio"])
        idx = ejer.get(anio)
        pdf = redondear(c["importe"] * factor)
        item = {"nota": texto(c["nota"]), "pagina": c["pagina"], "cuadro": texto(c["cuadro"]),
                "concepto": texto(c["concepto"]), "anio": anio, "pdf": pdf}
        gesia, cliente, aviso = None, None, ""
        if c.get("linea") is not None:
            filas = [est.fila(x) for x in codigos(c["linea"])]
            item["referencia"] = ("línea " if len(filas) == 1 else "líneas ") + rotulo_de(filas)
            if idx:
                gesia = suma_lineas(filas, idx)
                cliente = cliente_lineas(filas) if idx == "1" else None
        else:
            prefijos = [texto(x) for x in c["cuentas"]]
            item["referencia"] = ("cuenta " if len(prefijos) == 1 else "cuentas ") + ", ".join(prefijos)
            plan = planes_aud.get(idx) if idx else None
            if plan is not None:
                gesia, _ = plan.suma(prefijos)
                if gesia is None:
                    aviso = "ninguna cuenta del plan del expediente empieza por " + ", ".join(prefijos)
                else:
                    encima = plan.propio_encima(prefijos)
                    if encima:
                        aviso = ("no incluye el importe propio de " + ", ".join(
                            f"la cuenta {c} ({euros(v)})" for c, v in encima)
                                 + ", un ajuste o reclasificación de ese nivel que no se puede "
                                   "atribuir a una subcuenta")
                    if idx == "1" and con_cliente:
                        cliente, _ = plan_cli.suma(prefijos)
        clase, d = comparar(pdf, gesia, tol, magnitud=True)
        item.update({"gesia": gesia, "clase": clase, "diferencia": d})
        if aviso:
            item["aviso"] = aviso
        if idx is None:
            item["aviso"] = f"el expediente no tiene el ejercicio {anio}"
        observar(item, cliente, tol, factor, trivial, unidad, magnitud=True)
        cuadros.append(item)

    def cuenta(lista, clase):
        return sum(1 for x in lista if x["clase"] == clase)

    if not any(texto(e["estado"]) == ESTADO_PYG for e in cifras["estados"]):
        avisos.append("La transcripción no trae ninguna línea de la cuenta de pérdidas y ganancias.")
    sin_ej = [a for a in anios_pdf if a not in ejer]
    if sin_ej:
        avisos.append("El expediente no tiene el ejercicio " + ", ".join(sin_ej)
                      + ": esa columna del PDF no se ha podido comparar.")
    return {**base, "estado": "realizado", "avisos": avisos, "comprobaciones": con["comprobaciones"],
            "anios_pdf": anios_pdf, "estados": lineas, "no_presentadas": no_presentadas,
            "sin_correspondencia": sin_corr, "cuadros": cuadros,
            "resumen": {
                "estados": {"comparadas": len(lineas), CUADRA: cuenta(lineas, CUADRA),
                            DIFERENCIA: cuenta(lineas, DIFERENCIA), SIGNO: cuenta(lineas, SIGNO),
                            SIN_DATO: cuenta(lineas, SIN_DATO),
                            "cliente": sum(1 for x in lineas if x.get("coincide_cliente"))},
                "cuadros": {"comparadas": len(cuadros), CUADRA: cuenta(cuadros, CUADRA),
                            DIFERENCIA: cuenta(cuadros, DIFERENCIA), SIN_DATO: cuenta(cuadros, SIN_DATO),
                            "cliente": sum(1 for x in cuadros if x.get("coincide_cliente"))},
                "no_presentadas": len(no_presentadas), "sin_correspondencia": len(sin_corr)}}


def _ref_pyg(codigo, mostrar) -> str:
    """El numeral de una linea de la PyG: «14.a)1.» de «Ingresos B)14.a)1.». CodigoAMostrar solo
    trae el ultimo nivel («1.»), que se repite en 14.a), 14.b) y 15.: un «PyG 1. De terceros»
    no dice de que epigrafe es. Si el codigo no tiene esa forma, CodigoAMostrar."""
    m = re.match(r"^\S+ [A-Z]\)(\d+\..*)$", texto(codigo))
    return m.group(1) if m else texto(mostrar)


def epigrafe(codigo) -> str:
    """El epigrafe de una linea: «Ingresos B)14.» de «Ingresos B)14.a)1.», «Activo B)III.» de
    «Activo B)III.1.». Si el codigo suma varias, el de la primera; sin esa forma -masas, totales,
    cabeceras-, el codigo entero, que solo se empareja consigo mismo."""
    primero = texto(codigo).split(" + ")[0]
    m = re.match(r"^(.+?\)[^.)]+\.)", primero)
    return m.group(1) if m else primero


def rotulo(item: dict) -> str:
    """«Activo A)II. Inmovilizado material», «PyG 4. Aprovisionamientos».

    En el balance, el codigo de Gesia sin su primera palabra es el camino entero de la linea
    («A)II.»): un «1. Terrenos» suelto no dice de que epigrafe es. En la PyG el codigo empieza
    por «Ingresos» tambien en los gastos (medido el 01/12/2026), asi que va «PyG» y el numeral de
    `CodigoAMostrar`. Si el concepto ya trae el numeral, no se repite."""
    if item.get("rotulo"):
        return texto(item["rotulo"])
    concepto, estado = texto(item.get("concepto")), texto(item.get("estado"))
    partes = texto(item.get("codigo")).split(" ", 1)
    if estado == ESTADO_PYG:
        lado, ref = ESTADO_PYG, _ref_pyg(item.get("codigo"), item.get("mostrar"))
    elif len(partes) < 2:
        lado, ref = partes[0], texto(item.get("mostrar"))
    else:
        lado, ref = partes
    if concepto.upper().startswith("TOTAL"):
        ref = ""                                   # «TG)» no le dice nada a nadie
    ultimo = re.search(r"[^.)]+[.)]$", ref)
    if ultimo and concepto.startswith(ultimo.group(0)):
        # el concepto ya lleva el numeral: «A)» + «II. Inmovilizado material»
        return " ".join(x for x in (lado, ref[:ultimo.start()] + concepto) if x)
    return " ".join(x for x in (lado, ref, concepto) if x)


def observaciones(item: dict) -> str:
    """Las marcas de una diferencia en una frase corta, para el papel y la pantalla."""
    partes = []
    if item.get("compensa"):
        partes.append("se compensa con «" + item["compensa"] + "», la misma cifra con signo contrario: "
                      "una partida presentada en otra línea que la de Gesia")
    if item.get("recoge"):
        partes.append("es el saldo de «" + item["recoge"] + "», que las cuentas anuales no presentan: "
                      "una partida presentada en otra línea que la de Gesia")
    if item.get("presentada_en"):
        partes.append("su saldo es la diferencia de «" + item["presentada_en"] + "»: las cuentas "
                      "anuales lo presentan en esa línea")
    if item.get("coincide_cliente"):
        partes.append("coincide con el saldo del cliente antes de ajustes ("
                      + euros(item.get("cliente")) + "): las cuentas anuales no recogen los ajustes "
                      "o reclasificaciones aprobados")
    if item.get("redondeo"):
        partes.append("probable redondeo")
    if item.get("trivial"):
        partes.append("inferior al umbral de trivialidad")
    if item.get("aviso"):
        partes.append(item["aviso"])
    return "; ".join(partes)
