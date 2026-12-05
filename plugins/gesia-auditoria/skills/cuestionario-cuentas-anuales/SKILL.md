---
name: cuestionario-cuentas-anuales-gesia
description: >
  Rellena el cuestionario de revisión del contenido de la memoria de un expediente de
  Gesia a partir de las cuentas anuales del cliente en PDF —un Excel con el formato de
  exportación de Gesia, listo para importar, y un papel en Word que justifica cada
  respuesta— y cuadra las cifras del PDF (balance, pérdidas y ganancias y cuadros de la
  memoria) con el saldo auditado del expediente, en un apartado de incorrecciones. Úsalo si
  piden revisar la memoria, contestar el cuestionario de cuentas anuales, comprobar qué
  desgloses faltan o si las cuentas anuales del cliente cuadran con Gesia, o dicen "revisa
  la memoria", "rellena el AG)20" o "checklist de la memoria". NO es para el diario
  contable, ni para ratios o revisión analítica. SI SOLO DICEN «CUENTAS ANUALES», NO
  LANCES NADA: este revisa EL PDF DEL CLIENTE y lo necesita; estados-financieros revisa LAS
  CIFRAS del expediente, sin PDF. Pregunta cuál quieren. Requiere el servidor API de Gesia
  arrancado y las cuentas anuales en PDF.
---

# Revisión del contenido de la memoria (Gesia)

Produce un papel de trabajo, no una publicación. Los dos ficheros se escriben **siempre**
en `<expediente>\AsistenteIA\CuestionarioCuentasAnuales\` —la regla del proyecto de una
subcarpeta por skill, para que el auditor sepa dónde buscar sin preguntar— y **nunca se
publican** en ninguna URL: contienen las cuentas anuales de un cliente auditado.

Los dos scripts de generación crean esa carpeta si no existe. No hace falta `mkdir`.

---

## Antes de empezar: ¿te han pedido la memoria, o las cifras?

**«Cuentas anuales» no es este skill, ni es el otro: son las dos cosas.** Aquí se revisa **el
PDF del cliente**: el contenido de la memoria contra el cuestionario, y sus cifras contra el
expediente. Las cifras del expediente por sí mismas —balance, resultados, patrimonio neto y
flujos— las revisa `estados-financieros`, que no necesita PDF.

Si la petición no distingue, **pregunta antes de tocar nada** y ofrece las dos. La pista más
fiable: **sin PDF del cliente este skill no puede trabajar**, y el otro no lo necesita. Esa pista
sirve para distinguir los dos skills, **no para ir a buscar el PDF**: si es este, el PDF lo da el
auditor (paso 1).

---

## Cuatro reglas que gobiernan todo

**1. Ante la duda, `4`.** Un `4` (Pendiente) de más le cuesta al auditor un minuto de
revisión. Un `1` (Sí) de más es un desglose que ya no vuelve a mirar nadie. **No se
responde `1` sin poder citar dónde está el desglose en la memoria.**

**2. Esto propone, no concluye.** El auditor revisa el Excel antes de importarlo y es
quien firma. El papel de trabajo lo dice explícitamente, y esa frase no se quita.

**3. `Disponible = False` no se toca.** Es una decisión del auditor sobre qué aplica al
encargo. Un skill que la ignora está deshaciendo trabajo hecho.

**4. La importancia relativa no filtra los hallazgos.** Si el desglose falta, va un `2`
aunque el importe sea ridículo. Se revisa si el desglose **está**, no si la cifra mueve la
opinión. Medido: de los cuatro hallazgos que en el expediente de calibración el modelo
marcó y el auditor
no, el auditor confirmó los cuatro — y dos eran de 4.875 € y 239 €. Un umbral de importe habría
borrado la mitad de lo que este skill aporta.

---

## Dónde están los scripts

Al cargarse, el runtime indica el **directorio base de este skill**. Todas las rutas
`scripts/…` son relativas a ese directorio, no al directorio de trabajo. Guárdalo al
empezar:

```bash
SKILL="<directorio base indicado al cargar el skill>"
TRABAJO="$(mktemp -d "${TMPDIR:-/tmp}/cuestionario-XXXX")" && echo "$TRABAJO"
```

**Un directorio de trabajo nuevo en cada ejecución**, en la carpeta temporal del sistema y
nunca en `AsistenteIA`: así no se mezcla con lo que dejó una ejecución anterior. **No hagas
`cd` a él**; trabaja con rutas completas. Al final se borra desde fuera, y el entorno no deja
borrar el directorio en el que estás.

**Anota la ruta que imprime**: si el entorno no conserva variables entre llamadas, vuelve a
escribir `TRABAJO="<esa ruta>"` al principio de cada orden —y lo mismo `SKILL` y `DATOS`—, sin
crear otro. Esa ruta anotada es también la que se borra al final, escrita literal (paso 9).

**El dato entra por el MCP, siempre.** Los scripts no hablan con el API de Gesia: lo
hicieron hasta el 23/08/2026 y eso hacía el skill inservible en Cowork, porque ni el
sandbox ni el `device_bash` alcanzan el `localhost` del auditor. El cuestionario entra
en una sola llamada a `exportar_consulta`, que lo deja en disco: son 154 filas en la memoria
PYME y unas 510 en la normal, de ~94.000 caracteres para arriba —`consultar_gesia` cortaría en
60.000—, y tú lees de ese fichero solo la sección que estás contestando.

**Dónde se exporta depende del entorno**, porque quien exporta y quien calcula no
siempre son la misma máquina (ver `docs/arquitectura.md`):

```bash
# En la máquina del auditor: MCP y scripts comparten disco.
DATOS="$TRABAJO"

# En Cowork: exportar DENTRO de una carpeta conectada -una ruta del sandbox o
# del $TEMP de Windows no sirve-, subirla con device_stage_files, y leer la
# copia que aparece en el sandbox.
#   exportar_consulta(..., ruta = "<raíz conectada>/_tmp_cowork/cuestionario.json")
# Lo subido cuelga de una subcarpeta con el nombre de la carpeta conectada, como en
# los demás skills del plugin.
DATOS="/mnt/user-data/uploads/<carpeta conectada>/_tmp_cowork"
```

---

## Secuencia

### Paso 1 — Expediente, y pedir las cuentas anuales

```
configurar(perfil = "cuestionario-cuentas-anuales")
contexto_expediente()
```

**Pide ya el PDF de las cuentas anuales**, en este paso, junto al expediente: puede subirlo o
decirte dónde está. **Pídelo con una pregunta de opciones**<!-- solo-cowork --> (`AskUserQuestion`)<!-- /solo-cowork -->
—«lo subo a la conversación» o «está en esta ruta», con hueco para escribirla—, **no con un
mensaje en el chat**: un mensaje suelto no detiene nada, se pierde entre los avances que vienen
detrás y el auditor no lo contesta (registro del 04/12/2026: hubo que pedirlo dos veces). Si el
entorno no tiene preguntas de opciones, pídelo y **espera la respuesta** antes de seguir.
**No lo busques en las tablas de Gesia ni recorras la carpeta del expediente**: el PDF lo tiene
el auditor, y buscarlo así tarda y no aporta nada (medido: el modelo se ponía a buscarlo en Gesia
antes de pedirlo). **Lo que sí se hace, si la carpeta del expediente ya está accesible**<!-- solo-cowork:alt=, --> —en
Cowork, conectada: compruébalo antes de preguntar, como dice el final de este paso—,<!-- /solo-cowork --> **es una sola
búsqueda por nombre**, la del primer tiempo del paso 3, para llevar lo que salga a esa misma
pregunta:

- **De uno a tres candidatos**: cada uno es una opción, con su nombre, carpeta, tamaño y fecha,
  junto a «lo subo a la conversación»; otra ruta va en el hueco para escribirla. **Aunque salga
  uno solo, elige él**: un borrador o las cuentas del año anterior tienen el mismo nombre.
- **Más de tres, o ninguno**: la pregunta va sin candidatos; si son más, dile cuántos hay.

Ahorra una vuelta: en el segundo registro del 05/12/2026, de unos quinientos PDF el filtro dejó
tres y el auditor eligió a la primera. En el paso 3 se confirma.

**El perfil va lo primero**: marca el comienzo del procedimiento, y desde ahí el MCP lleva
la cuenta de lo que se facilita a la herramienta, que es lo que el papel de trabajo dirá en su
apartado de uso de IA. Este perfil no seudonimiza nada: el cuestionario es texto del máster y no
lleva terceros. Las cuentas anuales en PDF no pasan por el MCP —las lees tú directamente, en
claro— y por eso el papel las declara aparte (paso 8).

**`contexto_expediente()` va siempre, después del perfil, aunque ya lo tengas en la
conversación.** Lo que se leyó antes con otro perfil cuenta para aquel procedimiento, no para
este: si no lo vuelves a pedir, el apartado de uso de IA no lo lista como facilitado y el papel
dice menos de lo que se usó. **Anota de su respuesta la importancia relativa de trabajo
(`IR_T`)**: el cuadre del paso 5 bis la necesita para marcar las diferencias triviales.

Si falta `gs3_file`, **pide la ruta al usuario**. No la adivines. Si `configurar` dice que el
servidor API no responde, **llama a `arrancar_api`**: lo levanta en el equipo del auditor y
sigues. Solo si eso falla, díselo al auditor.

**Si `configurar` —o cualquier otra llamada del MCP— avisa de que otra conversación está
trabajando con otro expediente o con otro perfil en el mismo servidor**, díselo al auditor tal
cual y **no sigas hasta que confirme**. Las conversaciones abiertas a la vez comparten el MCP:
cada `configurar` cambia el expediente y el perfil de todas, y lo que una exporta o sella puede
acabar en el papel de la otra sin que nada lo avise.

**Si avisa de «otro MCP de Gesia en marcha desde otra instalación»**, díselo al auditor **en ese
momento**, en una línea y con la carpeta que nombra, no al entregar (primer registro del 05/12/2026: se
dijo al final). Lo que hagas después depende de esa carpeta:

- **De otra aplicación** —una carpeta `.codex`, que es ChatGPT, cuando trabajas en Claude, o una
  de Claude cuando trabajas en ChatGPT—: cada aplicación habla con su propio MCP, así que aquí
  contesta este, y `version_plugin` de `configurar` dice cuál es. **No obliga a parar**: avisa y
  sigue. Lo que comparten es el servidor API de Gesia; que el auditor no trabaje a la vez en las
  dos. El aviso dice «no se sabe cuál contesta», y en este caso no es así.
- **De esta misma aplicación** —dos instalaciones de la misma, típicamente el plugin de producción
  y el de pruebas—: los dos ofrecen las mismas herramientas y no se sabe cuál contesta cada
  llamada. **Para** hasta que el auditor deje uno solo.

<!-- solo-cowork -->**En Cowork, mira ya qué carpetas tiene conectadas la sesión** (`device_list_dir`).
Este skill necesita dos: **la que contiene el expediente** —la carpeta del `gs3_file` que devuelve
`configurar`, donde se escriben los dos ficheros y suele estar el PDF— y **la de la exportación
temporal**, la raíz conectada de la que cuelga `_tmp_cowork` (paso 4). Si la del expediente no
está conectada, pide acceso con `device_request_folder_access` sobre esa carpeta, y si
`_tmp_cowork` va a ir en otra, pídelo también para esa. **Pídelo ahora, no al entregar**:
sin acceso ni se sube el cuestionario ni se escribe el papel, y descubrirlo después de contestar
ciento y pico preguntas es perder la sesión. Si el auditor no lo concede, **para** y dilo.

<!-- /solo-cowork -->
### Paso 2 — Localizar el cuestionario

Es el `Referencias` con `CodigoTipoGuia = 'CCC'`, `CodigoReferencia LIKE 'AG)20/%'` y
`Disponible = True`.

```sql
SELECT CodigoReferencia, Referencia, Disponible
FROM Referencias
WHERE CodigoTipoGuia = 'CCC' AND CodigoReferencia LIKE 'AG)20/%'
ORDER BY CodigoReferencia
```

Las cuatro modalidades —PYME, abreviada, normal y consolidada— **existen siempre las
cuatro**; el auditor activa la que aplica. Si hay **ninguna disponible o más de una,
pídele la referencia al usuario**. No elijas tú.

> **Ojo, dos cosas, y las dos muerden** (medido el 01/09/2026 en dos expedientes):
>
> 1. `AG)20` es solo el nodo del índice y **tiene cero filas**. El contenido cuelga de
>    sus hijos. Ni su título ni la numeración de los hijos son fijos: se llama
>    «ESTADOS FINANCIEROS (CUENTAS ANUALES)» en un expediente y «MEMORIA Y CUENTAS
>    ANUALES» en otro, y la memoria PYME es `AG)20/01` en uno y `AG)20/05` en otro.
>    **Nunca fijes el código**: localiza por tipo, título y `Disponible`.
> 2. **Puede haber más de un `CCC` con `Disponible = True`.** En un expediente real
>    salían dos: la revisión de la memoria (154 filas) y una «Revisión de las cuentas
>    anuales» de 23. Si la consulta devuelve varias, **pregunta cuál**, o quédate con la de
>    más filas y **dilo en ese momento**, en una línea —«hay dos cuestionarios activos;
>    trabajo sobre el de la memoria, `<referencia>`, que es el que tiene las preguntas»—, no al
>    entregar: si no es el que quería, lo corrige antes de que se conteste nada. Lo que no vale
>    es coger la primera en silencio.

### Paso 3 — Confirmar y preparar las cuentas anuales

**Sin el PDF no se responde nada, y el PDF lo indica el usuario.** Si todavía no te ha dicho
cuál es, vuelve a pedírselo —puede subirlo o indicarte dónde está— **aunque veas un candidato obvio en la
carpeta del expediente**: un borrador sin firmar, las cuentas del ejercicio anterior o una
versión reformulada tienen el mismo aspecto, y contestar contra el documento equivocado da un
cuestionario entero que parece bueno. Si lo eligió entre los candidatos del paso 1, ese es: no
se le vuelve a preguntar.

**Si hay más de una copia** —o más de un PDF que pueda serlo—, lístalas con su nombre, su
carpeta, su tamaño y su fecha de modificación, y pide que confirme cuál. No elijas tú por la
fecha ni por el tamaño. El que confirme es el que pasas a `--pdf` en el paso 8, y el papel lo
dice en su ficha.

**Si te indica una carpeta en vez del fichero** —o contesta «está por ahí», que es la carpeta del
expediente—, no recorras el árbol entero ni vuelques la lista: la carpeta de un expediente
acumula cientos de PDF —facturas, seguros sociales, actas, informes de años anteriores— y
listarlos todos cuesta contexto y no ayuda a elegir. **Busca en dos tiempos, y cuenta antes de
listar:**

1. **Primero por el nombre**: los PDF de esa carpeta y sus subcarpetas cuyo nombre, o el de su
   carpeta, lleva `ccaa`, `cuentas`, `anuales`, `memoria` o `formul`, sin distinguir mayúsculas.
   Casi siempre basta (primer registro del 05/12/2026: de unos 450 PDF, el filtro por nombre
   dejó cinco).
2. **Solo si eso no da nada**, los del ejercicio: los que llevan el año del cierre en el nombre o
   en el de su carpeta, o se modificaron después del cierre.

Ofrece los candidatos con nombre, carpeta, tamaño y fecha, y que elija él. Si salen más de diez,
no los listes: dile cuántos son y pídele el nombre o la subcarpeta. Si no hay ninguno, díselo y
pide el fichero; no amplíes la búsqueda por tu cuenta.

**Si el primer tiempo ya lo hiciste en el paso 1 sobre esa misma carpeta, no lo repitas**: usa
lo que dio —los que pasaban de tres se listan ahora, si no son más de diez— y, si no dio nada,
pasa al segundo.

**Lee el PDF directamente: el skill no trae ningún script para convertirlo.** La herramienta de lectura
abre PDFs, y los abre igual de bien cuando son un escaneo — que es el caso normal, no la
excepción: las cuentas anuales que el auditor archiva son el ejemplar **firmado**, y en
el expediente de calibración eran 31 páginas con **cero** caracteres extraíbles.

Van en tramos de 20 páginas como máximo por lectura, así que unas cuentas anuales normales
son dos lecturas.

**Pero no todas las cuentas son un escaneo**, y el método se elige por el PDF que haya. Lo dices
en el paso 8 con `--lectura-pdf`, y el papel lo pone en su ficha: el revisor tiene que saber cómo
se leyó para saber qué mirar.

| El PDF | Cómo se reconoce | Cómo se lee | `--lectura-pdf` |
|---|---|---|---|
| **Escaneo** (lo normal: el ejemplar firmado) | no tiene texto extraíble | con la herramienta de lectura, como imagen, en tramos de 20 páginas | `imagen` |
| **Escaneo con capa OCR** (la multifunción le pasa OCR al escanear) | `pdftotext` devuelve texto, pero las cifras salen alteradas: espacios dentro del número, letras o paréntesis por dígitos (`12, 345. 678, 9(`), el último dígito de una columna cortado. `pdfinfo` suele dar como `Creator` o `Producer` la multifunción o el programa de escaneo | el texto, para la narrativa de la memoria y para localizar las páginas; **las cifras de los estados y de los cuadros, desde la imagen de la página**, nunca del texto. Si además va a dos columnas en dos idiomas, el texto de la columna del cuestionario, como en la última fila | `ocr` |
| **Con texto, en un idioma** (exportado de Word o similar) | `pdftotext -l 2` devuelve texto legible, con las cifras limpias | extrayendo el texto con `pdftotext -layout`, que da las cifras exactas y cuesta menos que la imagen; o como imagen, si lo prefieres | `texto` (o `imagen`) |
| **Con texto, bilingüe a dos columnas** | la extracción sale con los dos idiomas en paralelo o entrelazados | el texto corrido, solo la columna en castellano —el idioma del cuestionario—, recortando la página (`pdftotext -layout -x … -W …`, con el ancho que da `pdfinfo`); **las páginas con tablas, a ancho completo** | `columna` |

**Antes de leer cifras del texto, mira dos o tres del balance**: si alguna sale con espacios o
caracteres raros, es un escaneo con OCR y las cifras van desde la imagen. Un dígito mal leído no
se ve en el texto, que parece bueno: aparece en el cuadre del paso 5 bis como una diferencia de
céntimos, y se resuelve releyendo esa cifra en la imagen (segundo registro del 05/12/2026).

**La extracción de texto va a `$TRABAJO/pdf/`**, nunca a la carpeta personal ni a la del
expediente: es el texto íntegro de las cuentas, página a página, y lo que queda fuera del
directorio de trabajo no lo borra nadie (segundo registro del 05/12/2026: se dejó en la carpeta
personal del equipo y hubo que borrarlo a mano).<!-- solo-cowork --> En Cowork, si `pdftotext`
corre en el equipo del auditor (`device_bash`) —el PDF está allí y `$TRABAJO`, en el sandbox—,
crea allí un directorio propio en la carpeta temporal, `mktemp -d "${TMPDIR:-/tmp}/ccaa-XXXX"`,
**anota su ruta** como la de `$TRABAJO` y extrae dentro: el paso 9 lo borra con ella.<!-- /solo-cowork -->

En el bilingüe, **el recorte parte las tablas que ocupan todo el ancho** —balance, pérdidas y
ganancias, cambios en el patrimonio neto, flujos de efectivo y los cuadros de la memoria— y se
pierden columnas. Esas páginas se sacan enteras; si una página recortada sale con una tabla a
medias, vuelve a sacarla sin recortar (registro del 04/12/2026).

Con texto extraído, **mira además como imagen la portada, una página del balance y la de
firmas**: la portada para comprobar que es esta sociedad (el párrafo siguiente), el balance para ver qué
columna es el ejercicio y cuál el anterior —la extracción no siempre las deja en su sitio—, y la
de firmas porque es la que dice si el documento es el formulado. Si el entorno no tiene
`pdftotext`, se lee como imagen, sea el PDF que sea.

**Que el PDF es de esta sociedad se comprueba en la imagen de la página, no en el texto
extraído.** La cabecera con el nombre de la sociedad va a menudo como **logotipo**, que es una
imagen y no sale en la extracción de texto: buscar la razón social de `contexto_expediente` en
el texto da cero coincidencias aunque el nombre esté impreso en todas las hojas (registro del
21/10/2026). Mira la portada y la cabecera de las páginas como imagen; solo si tampoco ahí
aparece el nombre, o aparece otro, pregúntale al auditor.

Léelas **todas** antes de contestar la primera pregunta.

**Y en cuanto acabes de leerlas, escribe tus notas en disco**, en
`$TRABAJO/memoria_notas.md`: qué notas tiene la memoria, en qué página del PDF empieza cada
una, y los datos que ya sepas que vas a necesitar —importes del balance, criterios de la
nota 4, lo que aparezca y lo que no—.

**Las páginas se citan siempre por la numeración del fichero PDF**: la primera página del
fichero es la 1, aunque sea la portada y el documento imprima otro número. Es la que usa la
lectura por tramos, la única que existe también en un escaneo sin numerar, y la que encuentra
el auditor al abrir el fichero. La numeración impresa no suele coincidir —portada, índice y
hojas de firmas no la llevan—: en las notas puedes apuntarla para orientarte, pero en
`evidencia` va siempre la del PDF (`"Nota 9, p. 14"`). El papel declara esta numeración en
una línea de su ficha.

No es burocracia: **contestar 137 preguntas es una sesión larga y el contexto se compacta a
mitad.** Cuando pasa, sin esas notas hay que releer el PDF entero otra vez. Medido en
cliente el 23/08/2026: la segunda lectura de 33 páginas costó unos cinco minutos de sesión,
y era evitable. Con las notas en disco, tras una compactación relees el fichero y sigues;
solo vuelves al PDF para lo que las notas no resuelvan.

> Aquí había un `preparar_memoria.py` que rendería las páginas con PyMuPDF. Se quitó el
> 22/08/2026: obligaba al cliente a instalar Python y `pymupdf` para hacer algo que el
> modelo ya hace solo. Ver `DISENO.md`, «Lo que se ejecuta y dónde».

### Paso 4 — Traer el cuestionario

**El dato entra por el MCP, siempre.** Los scripts de este skill no hablan con el API de
Gesia<!-- solo-cowork:alt=. -->: lo hicieron hasta el 23/08/2026 y eso lo hacía inservible en Cowork, porque ni el
contenedor ni el `device_bash` alcanzan el `localhost` del auditor.<!-- /solo-cowork -->

**Primero, el código del cuestionario**: el `CodigoGuia` de `DetalleGuias`, que es lo que
filtra la exportación. Se saca de la propia `DetalleGuias`, agrupando por la referencia del
paso 2:

```
consultar_gesia(sql =
  "SELECT CodigoGuia, Count(*) AS Filas
   FROM DetalleGuias
   WHERE CodigoGuia LIKE '<la referencia del paso 2>%'
   GROUP BY CodigoGuia")
```

Sale una fila por cuestionario cuyo código empiece así, con su número de filas: pocas por
construcción. Quédate con la que **coincide con la referencia**; si ninguna coincide, o hay
más de una que podría ser, enséñaselas al usuario y que diga cuál. Si no sale ninguna, el
cuestionario no tiene contenido en este expediente: **para** y dilo.

**No lo busques por otro camino**, que ya se ha intentado: `Referencias` no tiene columna
`CodigoGuia`, y `Guias` no tiene `CodigoReferencia`. JET no responde «columna desconocida»
sino **«No se han especificado valores para algunos parámetros»**, que no dice qué falla. En el
único expediente donde se ha medido, el código coincidía con la referencia (`AG)20/01` →
`AG)20/01`); es una sola medida, así que compruébalo con la consulta y no lo des por hecho.

**Después, el cuestionario: una sola consulta, y a fichero.** El cuestionario no cabe en una
respuesta —el PYME son unos 129.000 bytes y `consultar_gesia` corta en 60.000—, pero eso da igual porque
`exportar_consulta` escribe en disco y a ti solo te devuelve el recuento:

```
exportar_consulta(
  sql = "SELECT Prioritaria, CodigoArea, CodigoGuia, CodigoOrden, Punto,
                DesglosePunto, Descripcion, CodigoClaseReferencia,
                CodigoReferencia, CodigoRealizado, Respuesta, Comentario
         FROM DetalleGuias
         WHERE CodigoGuia = '<el CodigoGuia de la consulta anterior>'
         ORDER BY Val(CodigoOrden)",
  ruta = "<en local: $TRABAJO/cuestionario.json — en Cowork: <raíz conectada>/_tmp_cowork/cuestionario.json>")
```

<!-- solo-cowork -->**En Cowork, súbelos con `device_stage_files` cuando hayas hecho también las
cuatro exportaciones del cuadre que vienen más abajo: los cinco juntos** (`cuestionario.json`,
`ejercicios.json`, `estructura.json`, `cuentas.json` y `ajustes.json`, nombrados uno a uno), y
trabaja con la copia del sandbox. Un fichero exportado después de la subida no está en el
sandbox. Si exportas a una ruta que no esté bajo una carpeta conectada, no
se puede subir y el fichero no le sirve al script: hay que reexportarlo.

Si `device_stage_files` falla por permisos, pide acceso con `device_request_folder_access`
sobre la raíz conectada y repite la subida **una sola vez**. Si vuelve a fallar, **para** y
díselo al auditor con la ruta del fichero: sin él en el sandbox no hay cuestionario que
contestar, y reintentar en bucle no lo arregla.<!-- /solo-cowork -->

Las doce columnas y en ese orden: son las del export de Gesia y `generar_xlsx.py` las copia
literales.

Dos detalles que cuestan una vuelta si se olvidan:

- **`ORDER BY Val(CodigoOrden)`, no `ORDER BY CodigoOrden`.** El campo es texto, así que sin
  `Val()` ordena 1, 10, 100, 101… y las secciones salen entrelazadas.
- **`Punto` es numérico** y va sin comillas si alguna vez lo filtras.

**Comprueba el recuento que te devuelve** y quédatelo: es con lo que se compara luego si el
contrato avisa de que faltan preguntas. El PYME son 154 filas; el de la memoria normal, unas
510 —442 preguntas en 67 secciones—, tres veces más. Con el normal, la sección entera del paso 6
es lo que hace la sesión llevadera.

**No abras `cuestionario.json`.** Lo leen los scripts, y es justo el fichero que no tiene
que pasar por tu contexto: son 129 KB de texto del máster que no aportan nada hasta que hay
que contestar una sección concreta, y para eso está `mostrar_seccion.py`.

**Y en la misma tanda, lo que necesita el cuadre de las cifras (paso 5 bis)**: cuatro
exportaciones más, a la misma carpeta que `cuestionario.json`.

```
exportar_consulta(sql = "SELECT CodigoAuditoria, Año FROM Auditorias",
                  ruta = "<la carpeta de cuestionario.json>/ejercicios.json")

exportar_consulta(
  sql = "SELECT CodigoCCAA, 'Balance' AS Estado,
                IIf(CodigoClase='A','ACTIVO','PASIVO') AS Activo_Pasivo, CodigoClase,
                CodigoAMostrar, Concepto, CuentasAsignables, CodigoSeccion, CodigoEpigrafe,
                CodigoDesglose, CodigoSubDesglose, Null AS CodigoOrdenI,
                SaldoAuditoria1, SaldoAuditoria2, SaldoAuditoria3, SaldoAuditoria4,
                SaldoAuditoria5
         FROM EstructuraBalance
         UNION ALL
         SELECT CodigoCCAA, 'PyG', '', CodigoClase, CodigoAMostrar, ConceptoIngresos,
                CuentasAsignables, CodigoSeccion, CodigoEpigrafe, CodigoDesglose,
                CodigoSubDesglose, CodigoOrdenI, SaldoAuditoria1, SaldoAuditoria2,
                SaldoAuditoria3, SaldoAuditoria4, SaldoAuditoria5
         FROM EstructuraPyG WHERE CodigoClase IN ('I','T','ST')",
  ruta = "<la carpeta de cuestionario.json>/estructura.json")

exportar_consulta(
  sql = "SELECT ca.Cuenta, ca.CodigoAuditoria, ca.Digitos, ca.CodigoCCAA, ca.AsignadaCCAA,
                ca.SaldoAuditoria, c.SaldoCliente, c.SaldoAj, c.SaldoRec
         FROM CuentasAuditorias AS ca LEFT JOIN Cuentas AS c ON ca.Cuenta = c.Cuenta
         WHERE ca.CodigoAuditoria IN ('1','2','3')",
  ruta = "<la carpeta de cuestionario.json>/cuentas.json")

exportar_consulta(
  sql = "SELECT p.Cuenta, a.Aprobado, Sum(p.Debe) AS Debe, Sum(p.Haber) AS Haber,
                Count(*) AS Apuntes
         FROM Asientos AS a INNER JOIN Apuntes AS p ON a.NumeroAsiento = p.NumeroAsiento
         GROUP BY p.Cuenta, a.Aprobado",
  ruta = "<la carpeta de cuestionario.json>/ajustes.json")
```

Tal cual, y tampoco se abren. Tres detalles que son a propósito:

- **El plan va sin la columna `Nombre`.** Las cuentas de proveedores y clientes se llaman
  como el tercero, y el cuadre compara importes por código de cuenta: no necesita ningún
  nombre, así que no viaja ninguno.
- **`CodigoAuditoria` va entrecomillado**: el campo es texto, y sin comillas Access responde
  que no coinciden los tipos. El 1 es el ejercicio en curso, el 2 el anterior y el 3 el de
  antes, que es el que da el saldo inicial del cuadro comparativo de la memoria. **El año de
  cada uno sale de `ejercicios.json`**, nunca de la posición.
- **Los ajustes van agregados por cuenta y por la casilla de aprobado**: decenas de filas. El
  script comprueba con ellos que el saldo auditado recoge los ajustes aprobados y no los
  demás.

### Paso 5 — Verificar el contrato (puede abortar)

```bash
python "$SKILL/scripts/verificar_contrato.py" \
    --cuestionario "$DATOS/cuestionario.json" --guia "<el CodigoGuia del paso 4>"
```

Salida `2` → **para**. No se genera nada. Salida `1` son avisos, y **todos se le trasladan al
auditor**, también los que no piden decidir nada: el **C07**, por ejemplo, dice que hay
cabeceras de sección que traen respuesta en el expediente y que en el Excel de importación van
vacías, y eso tiene que saberlo antes de importar (registro del 04/12/2026: se trasladó el C12 y
el C07 se quedó por el camino). El que pide decisión es el **C12**, que dice si el cuestionario
ya tenía respuestas. Si las tenía, **pregunta al usuario, antes de seguir, cuál de las tres
quiere**:

| Salida | Cómo se contesta | Papel |
|---|---|---|
| **Rellenar los huecos** | solo las preguntas sin respuesta; las demás conservan la del expediente | como siempre |
| **Rehacer** | todas, **sin mirar las que había**: `mostrar_seccion.py --sin-respuestas` | como siempre |
| **Rehacer y comparar** | igual que rehacer | con `--comparar` en el paso 8: una sección que dice en qué se separan las dos |

Con «rehacer», que la revisión sea a ciegas no es un detalle: si la respuesta previa está a la
vista, la propuesta se arrima a ella y la comparación deja de medir nada.

**Y si en `<expediente>\AsistenteIA\CuestionarioCuentasAnuales\` ya hay un Excel o un papel de
este cuestionario, la pregunta de qué hacer con ellos va ahora, junto a la del C12**, no en el
paso 7. Mira la carpeta en este momento<!-- solo-cowork --> —en Cowork, con `device_list_dir`; en
local, en el disco—<!-- /solo-cowork -->; las opciones están en el paso 7. Si se pregunta al
final, lo largo del procedimiento se queda esperando una respuesta que el auditor no ve porque
ya se ha ido: en el primer registro del 05/12/2026 la pregunta de los nombres llegó cuando el
cuestionario ya estaba contestado y la respuesta tardó 25 horas, y en ese tiempo el MCP se
reinició y el apartado de uso de IA se quedó sin constancia de lo facilitado (paso 9). Con todas
las preguntas al principio, lo que sigue corre de un tirón.

### Paso 5 bis — Transcribir las cifras y cuadrarlas con el expediente

Antes de contestar el cuestionario, con el PDF recién leído: el apartado «Incorrecciones» del
papel. Compara las cifras de las cuentas anuales con el **saldo auditado** del expediente
—`SaldoAuditoria`: el del cliente con los ajustes y reclasificaciones aprobados—. **Tú
transcribes; el script compara.** No restes ni sumes nada a mano.

**1. Los códigos de las líneas de Gesia, sin cifras:**

```bash
python "$SKILL/scripts/mostrar_estructura.py" --estructura "$DATOS/estructura.json"
```

Van sin importes a propósito: quien transcribe un escaneo sabiendo la cifra que espera tiende a
leer esa, y la diferencia real se queda sin ver. **No consultes los saldos del expediente ni
abras `estructura.json` o `cuentas.json` antes de transcribir.**

**2. El balance y la cuenta de pérdidas y ganancias, a `$TRABAJO/cifras_ccaa.json`:**

```json
{"unidad": "euros",
 "estados": [
  {"estado": "Balance", "codigo": "Activo A)II.", "texto": "II. Inmovilizado material",
   "pagina": 3, "importes": {"2025": 412300, "2024": 398750}},
  {"estado": "PyG", "codigo": "PyG 4.", "texto": "4. Aprovisionamientos",
   "pagina": 5, "importes": {"2025": -250100, "2024": -231900}},
  {"estado": "Balance", "codigo": null, "texto": "<rótulo sin equivalente en Gesia>",
   "pagina": 4, "importes": {"2025": 1500, "2024": 0}}
 ],
 "cuadros": []}
```

- **Todas las líneas con importe en alguna de las dos columnas, totales y subtotales
  incluidos**, mirando la imagen de la página.
- **`importes` tal como los imprime el PDF**: en su unidad, y en negativo si van entre
  paréntesis o con signo menos. Las claves son los años que encabezan las columnas.
- **`unidad`**: `centimos` si el PDF lleva céntimos, `euros` si no, `miles` si presenta en
  miles de euros. El script descuenta el redondeo de esa unidad.
- **`codigo`**: copiado de la lista del punto 1, tal cual. `null` si la línea no tiene
  equivalente en Gesia. **Una lista de códigos** cuando la línea del PDF suma varias de Gesia:
  pasa con unas cuentas del modelo PYME y un expediente con la estructura del normal, donde
  «Otros acreedores» del PYME son cinco líneas del normal (`["Pasivo C)V.3.", …, "Pasivo
  C)V.7."]`). Asigna por lo que el modelo del PDF pone en cada línea, no por lo que esperes que
  cuadre.
- **Una línea de Gesia, una línea transcrita.** Si una línea del PDF repite el importe de otra
  porque la desglosa en una sola partida —«Capital» y debajo «Capital escriturado»—, transcribe
  solo la que corresponde a la de Gesia. Ningún código puede ir en dos líneas.
- **Las cabeceras de sección de la PyG** («operaciones continuadas», «operaciones
  interrumpidas») no se transcriben: `mostrar_estructura.py` las marca, y en Gesia arrastran el
  resultado total.
- **Un «-» es un cero**: va como `0` si la otra columna tiene importe.
- **`pagina`**: la del fichero PDF, como en el resto del skill.

**3. Los cuadros de la memoria, en `cuadros` del mismo fichero:**

```json
{"nota": "5", "pagina": 12, "cuadro": "Inmovilizado material",
 "concepto": "Amortización acumulada, saldo final", "anio": 2025, "importe": -86400,
 "cuentas": ["281"]},
{"nota": "5", "pagina": 12, "cuadro": "Inmovilizado material",
 "concepto": "Coste, saldo inicial", "anio": 2024, "importe": 486300, "cuentas": ["21"]},
{"nota": "9", "pagina": 16, "cuadro": "Existencias", "concepto": "Total",
 "anio": 2025, "importe": 61200, "linea": "Activo B)II."}
```

- **Solo saldos iniciales y finales**, de los cuadros cuyas cifras tienen equivalente en el
  expediente: inmovilizado intangible, material e inversiones inmobiliarias (coste,
  amortización y deterioro), existencias, fondos propios, deudas, el resultado del que arranca
  la conciliación con la base imponible y lo que sea una línea del balance. **Las altas, bajas
  y traspasos no**: el expediente no los guarda por cuenta.
- **`anio` es el año del cierre al que corresponde el saldo**: el saldo inicial de 2025 es el
  cierre de 2024. El cuadro comparativo de la memoria da también el saldo inicial de 2024, que
  es el cierre de 2023.
- **`cuentas`**: los prefijos del plan contable que recogen la cifra (`["21"]`, `["281"]`,
  `["211", "216"]`). **O `linea`**, con un código —o una lista— de la lista del punto 1, cuando
  la cifra es la de una línea del balance o de la PyG. Una de las dos.
- **Primero los totales de cada cuadro**: el coste y la amortización por grupo de cuentas, y
  **el valor neto contra la línea del balance** (`linea`), que es donde aparece lo que el cuadro
  deja fuera —un inmovilizado en curso que la nota no recoge—. El detalle por concepto
  (propiedad industrial, mobiliario) solo si estás seguro de la cuenta: el plan de un cliente no
  tiene por qué seguir el PGC, y entonces la diferencia es de la correspondencia, no de la
  memoria. Medido: los totales de un intangible cuadraban y su detalle por la cuenta del PGC no.
  **En una concesionaria, el coste del intangible no se cuadra por cuentas: solo el valor neto,
  por `linea`.** La activación financiera del intangible suele ir fuera del grupo 20, y cuadrar
  el coste contra `["20"]` da en todos los ejercicios una diferencia igual a ese componente: dos
  registros seguidos lo hicieron así y tuvieron que quitarlo después del primer cuadre. Y en
  general, con cualquier componente del coste que el plan del cliente lleve fuera de su grupo:
  si una diferencia del cuadro coincide con una de sus filas, cuadra el cuadro por `linea` y
  quita la cifra por cuentas.
- **Si no sabes con seguridad qué cuentas recogen una cifra, no la incluyas.** La
  correspondencia que pongas sale en el papel para que el auditor la revise: una dudosa es
  una diferencia falsa.

**4. El cuadre:**

```bash
python "$SKILL/scripts/cuadrar_ccaa.py" \
    --estructura "$DATOS/estructura.json" --ejercicios "$DATOS/ejercicios.json" \
    --cuentas "$DATOS/cuentas.json" --ajustes "$DATOS/ajustes.json" \
    --cifras "$TRABAJO/cifras_ccaa.json" --ir-t "<IR_T de contexto_expediente>" \
    --salida "$TRABAJO/cuadre.json"
```

| Salida | Qué hacer |
|---|---|
| `3` | **Corrige la transcripción** con lo que dice y repite. No ha escrito nada |
| `2` | **El expediente no permite cuadrar** —el balance de Gesia descuadra, los estados no están recalculados o el saldo auditado lleva ajustes sin aprobar—. Díselo al auditor con el motivo, tal cual, y **sigue con el cuestionario**: `cuadre.json` lo recoge y el papel lo dirá |
| `1` | Cuadre hecho, con avisos: van al auditor en la entrega, literales |
| `0` | Cuadre hecho |

**5. Relee cada diferencia en el PDF.** Para cada línea de «DIFERENCIAS» y de «SOLO DIFIERE EL
SIGNO», vuelve a la imagen de la página citada y mira la cifra. Si la transcribiste mal,
corrige `cifras_ccaa.json` y repite el punto 4. **Nunca cambies una cifra para que cuadre**: si
el PDF imprime eso, la diferencia es real y se queda. Y repasa «NO PRESENTADAS»: si el PDF sí
trae esa línea y te la saltaste, añádela.

Una diferencia que «coincide con el saldo del cliente antes de ajustes» es un ajuste aprobado
que las cuentas anuales no recogen; el mismo ajuste sale en cada subtotal y total que lo
arrastra. Dos diferencias del mismo importe y signo contrario en un mismo epígrafe salen como
«se compensa con…»: una partida presentada en otra línea que la de Gesia, con los totales
cuadrados. Si la otra línea es una que el PDF no presenta, la diferencia sale como «es el saldo
de…» y la no presentada como «su saldo es la diferencia de…»: es el mismo caso. Entre epígrafes
distintos no se relaciona nada, aunque el importe coincida. **La importancia relativa no filtra
nada**: las triviales se marcan y se quedan.

Dilo en una línea —«Cuadre hecho: 46 cifras, 3 diferencias, 2 de ellas por un ajuste no
recogido. Sigo con el cuestionario.»— y sigue. **El cuadre no cambia por sí solo ninguna
respuesta del cuestionario**: el cuestionario mira si el desglose está; el cuadre, si la cifra
coincide.

### Paso 6 — Responder, sección a sección

Recorre las secciones de una en una. Para cada una:

```bash
python "$SKILL/scripts/mostrar_seccion.py" --cuestionario "$DATOS/cuestionario.json" --punto 3
```

**Si el auditor eligió rehacer** (paso 5), añade `--sin-respuestas` en **todas** las secciones,
desde la primera: sin él, cada pregunta sale con `[ya respondida: N]`.

Con las preguntas de esa sección y la memoria delante, decide para cada pregunta:

| Código | Cuándo |
|---|---|
| `1` Sí | el desglose **está** en la memoria y puedes decir dónde |
| `2` No | el desglose **debería estar y no está** |
| `3` No aplica | lo que la pregunta nombra **no existe** en esta empresa |
| `4` Pendiente | **la memoria no permite decidirlo.** Es la respuesta por defecto |

**`1` y `3` significan lo mismo para el trabajo: esta pregunta no arroja hallazgo.** Cuál
de los dos se pone es convención del auditor que contesta, no criterio de auditoría, y por
eso `probar_calibracion.py` los colapsa: el número que mide el skill es el del eje
hallazgo/no hallazgo. **No gastes esfuerzo en afinar esa frontera.**

Se intentó dar una regla y no funciona. En la segunda calibración fueron 23 de 42 discrepancias —18 en
un sentido y 5 en el otro—, y no se deduce de la memoria: de las 55 respuestas `3` con
motivo negativo el auditor dio por buenas 39, así que voltearlas en bloque arreglaba 16 y
rompía 39.

La única pauta que ayuda: **si la memoria dice algo sobre la pregunta —aunque sea que la
circunstancia no se da—, pon `1`**; reserva `3` para cuando lo que la pregunta nombra no
existe en esta empresa y la memoria calla. Y si el expediente ya trae secciones
contestadas, copia la convención que siga de hecho.

**Y responde `4` siempre que contestar exija saber algo que no está en las cuentas
anuales.** Ejemplo real: «si hay proveedores con vencimiento superior a un año, la partida
se desglosa» no se puede responder leyendo el balance —donde no aparecen— porque la
pregunta es si *existen*, y eso lo sabe el auditor, no la memoria. Contestar `3` ahí borra
un hallazgo: es como se perdieron 4 de los 12 que había en el expediente de calibración.

**Antes de firmar un `2`, pasa estos cuatro filtros.** Salen de la tercera calibración
(19/09/2026), en la que el auditor revisó **13 respuestas `2` y las trece se cayeron**: doce
estaban mal y la decimotercera es cierta pero inmaterial. No es que el modelo marcara de más
por valiente: es que dio por incumplimiento cuatro cosas que no lo eran.

**(a) ¿Tu motivo empieza por «no se menciona», «no existe nota sobre» o «no informa de»?**
Entonces pregúntate si eso que falta **existiría en esta empresa**. Ocho de los trece eran
desgloses cuya circunstancia de fondo no se da: no hay capitalización de gastos financieros,
no hay costes de desmantelamiento, no hay deterioro de las inversiones en el grupo, la deuda
no tiene garantía real, no hay compromisos fuera de balance. La memoria no lo cuenta porque
no hay nada que contar. **Si no puedes saber desde las cuentas anuales si la circunstancia se
da, es `4`, no `2`.** Es la regla 1 de arriba, aplicada donde más se incumple.

**(b) ¿La pregunta es de presentación o de desglose?** Si versa sobre **cómo se presenta una
partida** en el balance o en la cuenta de pérdidas y ganancias —si el capital está inscrito,
si Aprovisionamientos separa los trabajos de otras empresas— no es una obligación de
información de la memoria y no se responde leyéndola: va `3`. Dos de los trece.

**(c) ¿Has mirado la memoria entera, o solo la nota que sugiere el cuestionario?** Dos de los
trece estaban informados **en otra nota**: el salto de Mobiliario lo explicaba la 8.1 cuando
el motivo decía que faltaba en la 6. Busca el dato por toda la memoria antes de decir que no
está.

**(d) ¿Estás dando por hecho algo del encargo que la memoria no dice?** Quién administra la
sociedad, quién es apoderado, quién debe firmar. El modelo dedujo de una nota que una persona
era administradora, montó dos hallazgos sobre su firma ausente, y resultó ser el director
general. **Los hechos del encargo no se deducen de la memoria: si hacen falta, es `4`.**

Y cuando el `2` pase los cuatro filtros, **ponle el importe en el motivo**. La regla 4 de
arriba sigue en pie —la importancia relativa no filtra hallazgos, y está medida: el auditor
confirmó hallazgos de 4.875 € y de 239 €—, pero con la cifra delante descartar uno inmaterial
le cuesta un vistazo en vez de una búsqueda.

**Dicho todo eso, no te vuelvas tímido.** En las dos primeras calibraciones los `2` fueron
buenos —nueve de nueve válidos en la primera, cero peligrosos en la segunda— y cuatro eran
desgloses que el auditor no había detectado. El coste de este skill sigue estando en los
hallazgos que **no** ve. Los filtros de arriba no dicen «marca menos»: dicen **«lo que no
puedas decidir leyendo las cuentas, déjalo en `4` y que se vea en el Word»**, que es para lo
que está el papel de trabajo. Este skill contesta de una pasada y deja escritas las dudas; no
se convierte en un interrogatorio al auditor.

Ve acumulando en `$TRABAJO/respuestas.json`:

```json
{"respuestas": [
  {"orden": 2, "respuesta": 1,
   "motivo": "La memoria incluye balance, PyG y memoria PYME",
   "evidencia": "Índice, p. 1"}
]}
```

`orden` es el `CodigoOrden` de la fila. **Toda pregunta lleva una entrada** — si no se
puede contestar, va un `4` con el motivo. Las **cabeceras de sección no se responden**:
`mostrar_seccion.py` ya no te las enseña.

`evidencia` es obligatoria para un `1`. Sin ella, la respuesta es `4`. Y la página que cite
es la del fichero PDF (paso 3), nunca la impresa.

**Una sección que no toca a la empresa se contesta entera, con una sola entrada.** En la memoria
normal hay secciones completas —fondo de comercio, combinaciones de negocios, derechos de
emisión, coberturas, valor razonable— que en la mayoría de las empresas no existen, y
contestarlas pregunta a pregunta es copiar el mismo motivo decenas de veces:

```json
{"seccion": 14, "respuesta": 3,
 "motivo": "La sociedad no tiene fondo de comercio: no figura en el balance ni en la nota de intangibles",
 "evidencia": "Balance, p. 3"}
```

`seccion` es el número que pasas a `mostrar_seccion.py --punto`. Los scripts la despliegan en
todas sus preguntas, con el mismo motivo, y el papel lo dice: en el detalle, el motivo de cada una
empieza por «Toda la sección». Tres reglas, y los scripts paran con `2` si no se cumplen:

- **Solo `3` (No aplica).** Un `1` lleva su evidencia y un `2` su importe, distintos en cada
  pregunta; un `4` es una duda concreta. Ninguno de los tres va en bloque.
- **Con motivo**, que diga por qué la sección entera no toca: lo que la pregunta nombra no existe.
- **Una pregunta suelta manda sobre la sección.** Si en una sección que no aplica hay una pregunta
  que sí se contesta —un `1` porque la memoria dice expresamente que no hay fondo de comercio—, va
  como entrada suelta con su `orden`, y la sección cubre el resto.

Antes de contestar en bloque, **lee la sección con `mostrar_seccion.py`**, como todas: hay
secciones que mezclan preguntas de una circunstancia que no se da con otras generales que sí. Y la
regla 1 vale aquí igual: si no puedes saber desde las cuentas si la circunstancia existe, es `4`,
y la sección no va en bloque.

**Da noticias al usuario al terminar cada bloque de secciones** —cada tres o cuatro secciones,
o unas treinta preguntas—, en una línea: «Secciones 1 a 4 contestadas: 38 de 137 preguntas, 2
en `2` y 6 en `4`. Sigo con la 5.» Y guarda `respuestas.json` en ese momento, no solo al final.
Contestar el cuestionario entero es la parte más larga del skill y no hay otra forma de que el
auditor sepa que avanza: en el registro del 21/10/2026 el entorno avisó cuatro veces de que el
usuario no tenía noticias, y la conversación acabó resumida a mitad. Con el avance en disco y
dicho en el chat, tras un resumen se sigue desde el último bloque.

**Al acabar la última sección, comprueba que no falta ninguna:**

```bash
python "$SKILL/scripts/mostrar_seccion.py" --cuestionario "$DATOS/cuestionario.json" \
    --faltan "$TRABAJO/respuestas.json"
```

Sale con `1` y la lista si queda alguna pregunta sin respuesta válida: contéstala y repite. Es más
fácil dejarse una escribiendo sección a sección que verlo en un JSON de ciento y pico entradas. Y
sale con `2` si una entrada de sección entera no vale —otra respuesta que `3`, sin motivo, o una
sección que no existe—: corrígela; el Excel y el papel tampoco se generarían con ella.

### Paso 7 — Generar el Excel

**Los nombres de los ficheros se decidieron en el paso 5**, en la misma pregunta que el C12. Si
entonces la carpeta `<expediente>\AsistenteIA\CuestionarioCuentasAnuales\` no tenía el Excel ni el
Word de este cuestionario y ahora sí, pregunta ahora, **una vez para los dos**. Las opciones,
según lo que haya:

- **Sobrescribir.** Si en la carpeta ya hay, además de los originales, una pareja « (rehecho …)» de
  hoy, ofrece las dos: sobrescribir la de hoy o los originales.
- **Guardar aparte**, con « (rehecho AAAA-MM-DD)» antes de la extensión y la fecha del día en que
  se decide. **Si ese nombre ya existe, « (rehecho AAAA-MM-DD 2)»**, y si también, « 3)»: el
  primer número libre.

Ni los sobrescribas sin preguntar ni inventes otro sufijo: al repetir un procedimiento el mismo
día, una ejecución pisó el papel y otra improvisó el nombre (registro del 21/10/2026), y un
segundo rehecho el mismo día obligó a preguntar con opciones que el skill no tenía (primer registro del
05/12/2026). Los nombres elegidos son los de todo lo que sigue —el `--xlsx` del paso 8<!-- solo-cowork -->, la
bajada al expediente<!-- /solo-cowork --> y el sello—.

<!-- solo-cowork -->**En Cowork, sobrescribir tiene un paso más.** `device_commit_files` va **sin `force`**, y
sobre un fichero que existe lo rechaza diciendo que esta conversación no ha leído su versión
actual. **Súbelo entonces con `device_stage_files`** —el que se va a sustituir, por su nombre—,
que devuelve su `mtimeMs`, y repite el commit con ese valor como `expectedMtimeMs`. Así se
sustituyó la pareja en el primer registro del 05/12/2026, sin `force`. **`force` solo si eso también
falla**, y díselo al auditor. Esas copias subidas quedan en el sandbox: el paso 9 dice qué hacer
con ellas.<!-- /solo-cowork -->

```bash
python "$SKILL/scripts/generar_xlsx.py" \
    --cuestionario "$DATOS/cuestionario.json" \
    --respuestas "$TRABAJO/respuestas.json" \
    --salida "<destino>/AG20-01_<CLIENTE>_<EJERCICIO>.xlsx"
```

Aborta si falta alguna pregunta por responder o si hay respuestas fuera de 1-4.

<!-- solo-cowork:alt=**El destino es la carpeta del expediente**, directamente: `<expediente>/AsistenteIA/CuestionarioCuentasAnuales/`. Vale igual para el papel de trabajo del paso siguiente. -->**El destino depende del entorno.** En la máquina del auditor, directamente
`<expediente>/AsistenteIA/CuestionarioCuentasAnuales/`. En Cowork el script escribe
en el sandbox, y luego se baja a esa carpeta del expediente con `device_commit_files`. Vale
igual para el papel de trabajo del paso siguiente. Hay dos formas de dárselo, y las dos están
medidas:

- **Con `stagedPath`**: el script escribe en `/mnt/user-data/outputs/<fichero>` (`--salida`) y
  `device_commit_files` lo toma de ahí. Así se bajaron el Excel y el Word en el registro del
  04/12/2026, sin rechazos. Es la directa, y no hace falta enseñar el fichero en el chat.
- **Con `fileUuid`**: el script escribe en `$TRABAJO`, `SendUserFile` lo envía y devuelve un
  `fileUuid`, y `device_commit_files` lo escribe con él. Es la que hay que usar si la primera
  falla —el 21/10/2026, en otro procedimiento, `stagedPath` devolvió 404—, y la que sirve además
  para enseñar el fichero en el chat.

Usa una, y si `device_commit_files` devuelve un error, la otra, **una sola vez**. Lo que cuenta es
su respuesta: los dos ficheros en `written` y `rejected` vacío. **Cada fichero por su nombre
exacto, nunca con un comodín**: en `$TRABAJO` están también las notas, las respuestas y el
cuestionario exportado, y nada de eso va al expediente.<!-- /solo-cowork -->

Copia once columnas literales del expediente y calcula una, `Respuesta`. En particular
**`CodigoRealizado` no se deduce**: hay expedientes con preguntas contestadas y esa
columna vacía, así que rellenarla sería inventar dato.

### Paso 8 — Generar el papel de trabajo

```bash
python "$SKILL/scripts/generar_papel.py" \
    --cuestionario "$DATOS/cuestionario.json" \
    --respuestas "$TRABAJO/respuestas.json" \
    --generado "<AAAA-MM-DD>" \
    --cliente "<razón social>" --cierre "<fecha de cierre>" \
    --xlsx "<el Excel que acaba de escribir el paso 7>" \
    --pdf "<el PDF confirmado en el paso 3, con su ruta en el equipo del auditor>" \
    --lectura-pdf <imagen | ocr | texto | columna> \
    --cuadre "$TRABAJO/cuadre.json" \
    --salida "<expediente>/AsistenteIA/CuestionarioCuentasAnuales/revision_memoria_<CLIENTE>_<EJERCICIO>.docx"
```

**Si el auditor eligió «rehacer y comparar»** (paso 5), añade `--comparar`. El papel lleva
entonces la sección «Comparación con las respuestas que ya tenía el expediente»: cuántas
coinciden, las discrepancias de fondo una a una —qué decía el expediente, qué dice la propuesta y
qué las separa— y aparte las que solo cambian entre «Sí» y «No aplica». Sale del
`cuestionario.json` exportado, que conserva las respuestas previas. **No la escribas tú en el
Word**: un papel retocado después de generarlo y antes de sellarlo ya no es el que comprobó el
script.

**`--cuadre` va siempre**, también si el cuadre salió con `2`: el papel dice entonces por qué
no se pudo hacer. Con él, el papel lleva el apartado «Incorrecciones» detrás del resumen —las
cifras que no cuadran, las líneas con saldo que el PDF no presenta y las que no tienen
equivalente en Gesia— y un anexo con todas las comparadas. Sin él, dice que el cuadre no se
hizo, con «ATENCIÓN».

`--generado` es obligatorio y lo pones tú: **nada en este skill lee el reloj**. Un papel de
trabajo tiene que poder regenerarse idéntico dentro de dos años.

**`--cliente` y `--cierre` salen de `contexto_expediente`** y hay que pasarlos. Si los
omites, la cabecera del papel sale en blanco: antes se leían del API y, cuando el API no
respondía, quedaba vacía sin decir nada. Ahora al menos el hueco se ve en el comando.

**El papel termina con el apartado «Utilización de herramientas de inteligencia artificial»**,
con una marca en la ficha de cabecera: la evidencia de que las respuestas se propusieron con una
herramienta de IA, de qué se le facilitó y de cómo debe verificarse. Dice que las respuestas, sus
motivos y las referencias a la memoria los ha redactado la herramienta, y que las mismas
respuestas van en el Excel de importación. **El apartado va solo en el Word**: el Excel no se
toca, porque lo lee el importador de Gesia y una hoja de más podría romper la importación.

- **`--xlsx`** es el Excel del paso 7: el script lo coteja con sus propias respuestas —una sola
  hoja, las columnas del expediente sin cambios y la misma `Respuesta` en cada pregunta— y deja
  el resultado entre sus comprobaciones. Sin él, el papel dice que no se ha cotejado.
- **`--pdf`** es obligatorio: el PDF de las cuentas anuales que confirmó el usuario en el paso
  3, con su ruta en el equipo del auditor (si lo subió a la conversación, su nombre). Sale tal
  cual en la ficha de cabecera, junto a la línea que dice cómo se numeran las páginas citadas,
  y sin él el script para con salida `2`. El MCP no lo ve, así que el apartado de uso de IA lo
  declara además como información facilitada en claro.
- **`--lectura-pdf`** es obligatorio: cómo leíste el PDF, según la tabla del paso 3 —`imagen`,
  `ocr`, `texto` o `columna`—. El papel lo dice en la ficha con una frase fija. Si lo leíste de dos
  formas, el que corresponda a la mayor parte del documento: unas páginas vistas como imagen para
  comprobar la portada o el balance no cambian que se leyera por el texto. **Un escaneo con OCR
  es `ocr` aunque vaya a dos columnas**: lo que el revisor tiene que saber es que las cifras salen
  de la imagen.

Las comprobaciones de la herramienta se calculan sobre lo que lleva el papel, y el script las
imprime al acabar. **Hay dos clases, y solo una se arregla regenerando:**

- **«ATENCIÓN»** es un fallo del papel —un «Sí» sin evidencia, una pregunta sin respuesta, un
  Excel que dice otra cosa, un cuadre que no se pasó—: **corrígelo y vuelve a generar**. Un papel
  con una ATENCIÓN no se entrega.
- **«Aviso del cuadre, para el auditor»** es algo del expediente o de las cuentas —que el cuadre
  no se pudo hacer, que en unas cuentas el saldo auditado no es cliente más ajustes—: regenerar no
  lo cambia. **Trasládaselo al auditor** tal cual al entregar, y sigue.

Los apartados de la
herramienta quedan con huecos que se rellenan al archivar (paso 9); los de verificación,
verificado por, efecto en la conclusión y revisión **son del equipo y salen en blanco**. No
escribas nada en ellos ni propongas texto para ellos.

### Paso 9 — Entregar

**Con el papel de trabajo ya en el disco del auditor**, en
`<expediente>\AsistenteIA\CuestionarioCuentasAnuales\`<!-- solo-cowork --> —en Cowork, después
de `device_commit_files`: la ruta del contenedor no vale—<!-- /solo-cowork -->, sella el Word:

```
sellar_uso_ia(ruta = "<expediente>/AsistenteIA/CuestionarioCuentasAnuales/<papel>.docx",
              modelo = "<el modelo con el que trabajas>",
              procedimiento = "cuestionario-cuentas-anuales")
```

Rellena en el apartado de uso de IA lo que solo sabe la aplicación: herramienta y versiones,
quién lo ejecutó, dónde corrieron los scripts y **qué información se facilitó y cómo**, según
lo que el MCP ha servido desde el paso 1. `procedimiento` es el mismo perfil del paso 1, y es
lo que le dice al MCP de qué procedimiento tiene que listar lo facilitado. En `modelo` pon el
nombre y la versión que te da tu propio contexto; si no lo sabes, déjalo vacío. **Solo sobre el
Word**: el Excel de importación no lleva el apartado y no se sella. **Sin esta llamada el papel
queda con huecos que dicen «pendiente»**: no se da por entregado.

**Lee en su respuesta `informacion_facilitada`.** Si es `0` y en el procedimiento sí se sirvieron
datos —`contexto_expediente`, las consultas, las exportaciones—, no es un sello normal: el papel
dice que la aplicación no tiene constancia de lo facilitado, que o no se sirvió nada o el MCP se
reinició a mitad, y remite a `AsistenteIA\RegistroEmision.jsonl`, donde constan las
exportaciones pero no las consultas. **Díselo al auditor así, como una carencia del papel**: el
apartado de uso de IA no lista lo que se le dio a la herramienta. Pasó en el primer registro del
05/12/2026, con 25 horas de pausa entre la última pregunta y la entrega.

**Si en algún momento el MCP avisó de otra conversación con otro expediente o perfil en el
mismo servidor** (paso 1) y el auditor decidió seguir, recuérdaselo al entregar: es lo primero
que tiene que mirar si el apartado de uso de IA lista algo que este procedimiento no usó.

Di la ruta completa de los dos ficheros —siempre
`<expediente>\AsistenteIA\CuestionarioCuentasAnuales\`—, **cuántas preguntas
quedaron en `2` y en `4`**, **qué secciones se contestaron enteras como «No aplica»** —son las
que puede revisar en bloque— y **cuántas diferencias tiene el apartado «Incorrecciones»** (o por
qué no se pudo cuadrar), que es el trabajo que le queda al auditor. Los avisos del cuadre, si
los hubo, van literales. Recuérdale que:

- el Excel se importa **desde Gesia**, y conviene revisarlo antes. El formato está
  comprobado contra el importador real (22/08/2026), así que si algo falla al importar es
  el contenido, no la estructura;
- las respuestas son una propuesta, y la revisión y la firma son suyas;
- las cifras del apartado «Incorrecciones» las ha transcrito la herramienta: cada diferencia se
  comprueba en el PDF, y si es una incorrección lo decide él;
- el apartado de uso de IA del papel deja la verificación, quién la hace, su efecto en la
  conclusión y la revisión en blanco para el equipo: mientras lo estén, el papel no es
  evidencia de auditoría.

**Los temporales.** Los volcados de `exportar_consulta` los borra
`limpiar_exportaciones(procedimiento = "cuestionario-cuentas-anuales")`, y esa es la vía:
funciona igual en local y en Cowork —lo borra el MCP, que corre en la máquina del usuario— y
borra lo que él escribió sin que haya que decirle cuál. **Con `procedimiento` borra lo de este
procedimiento y, además, lo abandonado**: lo que cualquier procedimiento exportó hace más de
12 horas. Lo reciente de otra conversación con el mismo servidor se queda donde está. Si en la
respuesta salen ficheros de otro procedimiento, son esos abandonados: dilo así al entregar, no
como un error. Si alguno no se deja, lo dice con su ruta.

El directorio de trabajo va aparte, **borrado desde fuera** —sin haber hecho `cd` a él: si lo
hiciste, sal antes—:

```bash
rm -rf "<!-- solo-cowork:alt=<TRABAJO> --><la ruta que anotaste al crearlo, literal><!-- /solo-cowork -->"
```

<!-- solo-cowork -->**Con la ruta escrita tal cual, nunca con una variable ni con `$(cat …)`**: si el
entorno no conserva variables, `"$TRABAJO"` llega vacío, y el control de seguridad del entorno
bloquea un `rm -rf` sobre una expansión como `"$(cat …)"` (registro del 21/10/2026).

**Si extrajiste el texto del PDF en el equipo del auditor** (paso 3), su directorio se borra
igual, con `device_bash` y su ruta anotada, literal. En el segundo registro del 05/12/2026 se dejó
borrar.

<!-- /solo-cowork -->**Y cuenta con que en Cowork no te dejen**: el puente no tiene permiso de borrado
en el equipo del usuario (comprobado el 25/08/2026). Por eso los volcados van a la
carpeta temporal del sistema y **nunca a `AsistenteIA`**, donde solo debe quedar
el entregable. Si el borrado falla, di las rutas exactas de lo que queda.

<!-- solo-cowork -->**Y en Cowork quedan además copias en el sandbox**, con datos del cliente, que ni
`limpiar_exportaciones` ni el `rm -rf` de arriba tocan (primer registro del 05/12/2026):

- en `/mnt/user-data/uploads/<carpeta conectada>/`, lo que subiste con `device_stage_files`: las
  exportaciones de `_tmp_cowork`, el PDF si lo leíste desde ahí, y los ficheros del expediente
  que subiste para sustituirlos (paso 7);
- en `/mnt/user-data/outputs/`, el Excel y el Word, si los bajaste con `stagedPath`.

Bórralos **por su nombre**, uno a uno —nunca la carpeta entera ni con comodín: en `uploads` puede
haber cosas que subió el auditor—, **después** de que `device_commit_files` haya devuelto los dos
ficheros en `written`. Lo de `uploads` no siempre se deja —en el segundo registro del 05/12/2026
se dejó, lo de `uploads` y lo de `outputs`—: si no, **dile al auditor qué queda y dónde**, con las
rutas, como lo que es —copias dentro del entorno de esta conversación, no en su equipo—. No lo des
por limpio sin haberlo intentado.

<!-- /solo-cowork -->

---

## Lo que este skill no hace

Decirlo importa: callar una limitación es peor que tenerla, y la conversación no va al
archivo del encargo. El papel de trabajo ya lo recoge, pero tenlo presente al explicarlo:

- **No escribe en el expediente.** El MCP solo lee; el auditor importa el `.xlsx` a mano.
- **No juzga si el texto de la memoria es correcto**: el cuestionario mira si el desglose
  **está**, y el cuadre, si las cifras coinciden con el expediente.
- **No dice si una diferencia es una incorrección.** La calcula y la describe; calificarla es
  del auditor.
- **No cuadra las altas, bajas y traspasos** de los cuadros de la memoria, ni los cuadros sin
  equivalente en el expediente (plantilla, partes vinculadas, información no financiera).
- **No contrasta las respuestas contra los saldos** del expediente. Una pregunta
  respondida «no aplica» sobre un epígrafe con saldo no se detecta hoy.
- **No cubre los demás cuestionarios `CCC`** (continuidad, independencia, control interno).
- **No verifica su propio resultado por el equipo.** Propone qué contrastar; la verificación,
  quién la hace y su efecto en la conclusión los escribe el equipo en el apartado de uso de IA.

## Degradación

| Situación | Qué sale |
|---|---|
| `configurar` dice que el servidor API no responde | `arrancar_api` y se repite; solo si eso falla, se le dice al auditor |
| El MCP avisa de otra conversación con otro expediente o perfil en el mismo servidor | se le dice al auditor tal cual y **no se sigue hasta que confirme** |
| El usuario no ha dicho qué PDF leer, o hay varias copias | se le pregunta, con la lista de copias (nombre, carpeta, tamaño, fecha); no se elige por él |
| La razón social no sale en el texto extraído del PDF | se mira en la imagen de la portada y las cabeceras (suele ser un logotipo); solo si tampoco está ahí, se pregunta |
| El PDF tiene texto, o es bilingüe a dos columnas | se lee por el texto —en el bilingüe, la columna del idioma del cuestionario y las tablas a ancho completo— y el papel lo dice (`--lectura-pdf`) |
| El PDF es un escaneo con capa OCR: tiene texto, pero las cifras salen alteradas | la narrativa, por el texto; las cifras de los estados y de los cuadros, desde la imagen; `--lectura-pdf ocr` |
| No sale ningún `CodigoGuia` para la referencia | **para**: el cuestionario no tiene contenido en el expediente |
| `cuadrar_ccaa.py` sale con `3` | la transcripción tiene un error que el script nombra: se corrige y se repite |
| `cuadrar_ccaa.py` sale con `2` (balance de Gesia descuadrado, estados sin recalcular, ajustes sin aprobar en el saldo) | se le dice al auditor con el motivo, se sigue con el cuestionario, y el papel dice por qué no hay cuadre |
| El expediente no tiene el ejercicio de la columna comparativa | esa columna sale «sin dato», con un aviso; la del ejercicio se cuadra igual |
| No hay `IR_T` en `contexto_expediente` | se cuadra sin la marca de trivialidad, con un aviso |
| El saldo auditado no casa, cuenta a cuenta, con los asientos de ajuste | se cuadra contra el saldo auditado igualmente, con un aviso que da las cifras de las cuentas y cuántos apuntes de ajuste tiene el expediente (o que no tiene ninguno); se traslada al auditor, no se regenera |
| Una entrada de sección entera de `respuestas.json` no vale (no es `3`, sin motivo, sección que no existe) | `--faltan`, `generar_xlsx.py` y `generar_papel.py` paran con `2` y dicen cuál: se corrige |
| `sellar_uso_ia` dice que no hay huecos | el papel ya estaba sellado o no es el que escribió el script: no lo repitas, dilo |
| `sellar_uso_ia` devuelve `informacion_facilitada: 0` en un procedimiento que sí sirvió datos | el MCP se reinició a mitad, casi siempre en una pausa larga: el papel dice que no hay constancia y remite a `RegistroEmision.jsonl`; se le dice al auditor como carencia del apartado de uso de IA |
| Al empezar, el MCP avisa de otro MCP de Gesia en otra instalación | se dice en ese momento; si es de otra aplicación (`.codex`), se sigue; si es de esta misma, se para hasta que quede uno |<!-- solo-cowork -->
| En Cowork quedan copias en `/mnt/user-data/uploads` y `/mnt/user-data/outputs` después de entregar | se borran por su nombre; lo que no se deja borrar se le dice al auditor con sus rutas |
| La carpeta del expediente no está conectada a la sesión (Cowork) | `device_request_folder_access` sobre la carpeta que contiene el `.gs3`, y sobre la de `_tmp_cowork` si es otra, **antes del paso 3**; si no se concede, **para** y se dice |
| `device_stage_files` falla por permisos (Cowork) | `device_request_folder_access` sobre la raíz conectada y un reintento; si vuelve a fallar, **para** y se dice |
| `device_commit_files` da error con una de las dos formas, `stagedPath` o `fileUuid` (Cowork) | se usa la otra, una vez; si también falla, se le dice al auditor con la ruta de los ficheros en el sandbox |
| El equipo del auditor se desconecta después de contestar (Cowork: «disconnected before responding», «not connected to the bridge») | se generan el Excel y el papel en el sandbox, se le envían con `SendUserFile` y se le dice que **faltan la copia al expediente, el sello y la limpieza**. Al reconectar, se hacen esos tres pasos sobre los mismos ficheros, sin regenerarlos |<!-- /solo-cowork -->
