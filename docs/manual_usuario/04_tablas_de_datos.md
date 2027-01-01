# 4. Tablas de datos

Un usuario pregunta «¿Cuánta proteína tienen las lentejas cada 100 g?». Una
página de la wiki puede decir «las lentejas son ricas en proteína». Una página
es prosa que escribió un modelo, y un modelo puede copiar mal una cifra. Una
tabla de datos guarda las cifras tal como se publicaron, una fila por alimento.
El chat lee la fila y cita la tabla, y ningún modelo reescribe las cifras en el
camino.

## Qué es una tabla de datos

Una tabla de datos es un archivo Markdown en la carpeta `datasets/` de la wiki,
un archivo por categoría. El archivo tiene dos partes: un bloque de ajustes
entre dos líneas de `---`, y una tabla Markdown. El principio de
`datasets/legumes.md`, de la wiki `nutricion`:

```markdown
---
type: dataset
category: legumes
format: long
key: food
key_languages:
  es: alimento
metrics:
  energy: kcal
  protein: g
  fibre: g
  iron: mg
dimensions: [fdc_id]
as_of: 2018-04-01
source: USDA FoodData Central, SR Legacy (April 2018), CC0 1.0
per: 100 g
---

| food | alimento | energy | protein | fibre | iron | fdc_id |
|---|---|---|---|---|---|---|
| Lentils, cooked | Lentejas cocidas | 116 | 9.02 | 7.9 | 3.33 | 172421 |
| Chickpeas, cooked | Garbanzos cocidos | 164 | 8.86 | 7.6 | 2.89 | 173757 |
```

Cada ajuste hace una sola cosa:

- **type**: `dataset`. Un archivo sin este ajuste no es una tabla de datos.
- **category**: el nombre de la tabla. Es igual al nombre del archivo sin `.md`.
- **format**: `long`, una fila por clave con una columna por cifra, como arriba.
  El otro valor, `matrix`, arma una grilla. Su primera columna tiene la clave, y
  el encabezado de cada otra columna es un valor de una dimensión, como un plazo
  en días.
- **key**: la columna que nombra cada fila, acá `food`.
- **key_languages**: opcional. Nombra una columna de nombres más por idioma. Una
  wiki en inglés muestra los nombres de `food`, y una wiki en castellano
  muestra los nombres de `alimento`. Las dos wikis comparten un archivo. El chat
  acepta cualquiera de los dos nombres.
- **metrics**: cada columna que tiene una cifra, con su unidad.
- **dimensions**: columnas que describen una fila pero no son cifras, acá el
  identificador de cada alimento en FoodData Central.
- **as_of** y **source**: la fecha y el origen de las cifras. El chat cita los
  dos.
- **per**: un ajuste del dominio de nutrición, no de toda tabla. Las tablas de
  alimentos declaran `per: 100 g` ([capítulo 6](06_paquetes_de_dominio.md)).

Cada ajuste también se puede escribir en castellano (`categoria`, `formato`,
`clave`, etc.). Un archivo que escribe el mismo ajuste en los dos idiomas se
rechaza. La referencia del formato para programadores es
[`docs/contracts/datasets-format.md`](../contracts/datasets-format.md), en
inglés.

## Agregar una tabla de datos

1. Escribir el archivo, con sus ajustes y su tabla. Guardarlo como
   `datasets/<categoría>.md` dentro de la carpeta de la wiki.
2. Abrir la pestaña **Datos** y comprobar que el archivo no tiene ninguna marca.
   La marca «no válido» significa que el chat no usa el archivo. La marca
   «incompleto» significa que el chat lo usa sin algunos valores. Un clic en el
   archivo muestra cada razón, como «fecha no válida «abril 2018» (se espera
   AAAA-MM-DD)».
3. Abrir la pestaña **Ingestar** y pulsar **Escanear sources/**. El escaneo
   genera los otros nombres de los términos nuevos, para revisarlos en la
   pestaña **Vocabulario** ([capítulo 5](05_vocabulario.md)).

Una tabla de datos nunca se ingiere en páginas: el escaneo lee sus ajustes y sus
filas, y ningún modelo las reescribe.

## Leer una tabla en la pestaña Datos

La pestaña **Datos** lista los archivos de datos a la izquierda. Un clic en un
archivo muestra sus ajustes, tal como los escribe el archivo, y su tabla, una
fila por clave. Las cifras no se redondean: `0.0254` aparece como `0.0254`. Solo
se quitan los ceros del final, así que `9.50` aparece como `9.5`.

![La pestaña Datos de la wiki nutricion: la lista «Archivos de datos · 5» a la
izquierda y, a la derecha, los ajustes de datasets/dairy.md y su tabla, con los
nombres en castellano de cada alimento y las columnas energy, protein, calcium,
vitamin_d y fdc_id.](imagenes/04_1-datos.png)

La pestaña **Datos** solo lee. Los archivos se editan con un editor de texto. La
aplicación registra esos cambios cuando el usuario abre la pestaña
**Historial**, como el punto «datasets: data files edited by hand» ([capítulo
9](09_historial.md)).

## Pedir una cifra

1. En la pestaña **Leer**, hacer una pregunta que nombre el alimento y la cifra.
   Por ejemplo: «¿Cuánta proteína tienen las lentejas cada 100 g?».
2. Leer la cifra y su cita en la respuesta.
3. Abrir el bloque «Datos que recibió el modelo (N filas)» debajo de la
   respuesta. Comparar las filas que recibió el modelo con la cifra de la
   respuesta.

![La respuesta a «¿Cuánta proteína tienen las lentejas cada 100 g?»: «Las
lentejas cocidas tienen 9,02 g de proteína por cada 100 g», con la fecha, la
fuente y datasets/legumes.md, y el bloque abierto «Datos que recibió el modelo
(5 filas)».](imagenes/04_2-cifra.png)

En el modo de recuperación previa, el código lee las filas que nombra la
pregunta y se las pasa al modelo con las páginas. En el modo agente, el modelo
pide las filas con una herramienta. La página de auditoría de la respuesta
muestra cuál de los dos caminos siguió una pregunta
([capítulo 11](11_trazas.md)).

## Ejemplo

La captura muestra la pregunta «¿Cuánta proteína tienen las lentejas cada 100
g?» en la wiki `nutricion`, en el modo de recuperación previa. La respuesta da
«9,02 g de proteína por cada 100 g», con la fecha «abril de 2018», y cita
`datasets/legumes.md`. La fila `Lentejas cocidas` del archivo de arriba tiene
`9.02` en la columna `protein`.

## Lo que una tabla de datos no hace

- **Calcular.** El chat lee las filas tal como están. Una suma, como la proteína
  de una comida, necesita un paquete de dominio
  ([capítulo 6](06_paquetes_de_dominio.md)).
- **Comprobar la prosa de la respuesta.** El modelo escribe la oración alrededor
  de la cifra. Una cifra que ninguna fila, pasaje ni pregunta respalda recibe la
  marca roja del [capítulo 2](02_hacer_preguntas.md).
- **Actualizarse sola.** Las cifras valen a la fecha de `as_of`. Las cifras
  nuevas necesitan una versión nueva del archivo.
