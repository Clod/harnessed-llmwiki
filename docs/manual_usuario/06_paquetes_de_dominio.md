# 6. Paquetes de dominio y la pestaña Herramientas

Un usuario pregunta «¿Cuánta proteína y cuánta fibra dan 150 g de lentejas y 200
g de leche descremada?». Las tablas de datos tienen las cifras cada 100 g, así
que la respuesta necesita una cuenta: 9,02 g × 1,5 más 3,37 g × 2. Un modelo que
hace esa cuenta de memoria puede equivocarse, y nada mostraría el error. Un
paquete de dominio agrega herramientas de cálculo que el chat llama. El código
calcula las cifras con las tablas, y agrega el resultado a la respuesta como una
tabla.

## La pestaña Herramientas

La pestaña **Herramientas** lista las herramientas que el modelo puede llamar,
en dos grupos:

- **Herramientas genéricas**: las cuatro herramientas de toda wiki. Leen una
  página, buscan en las páginas, buscan en los documentos y leen una tabla de
  datos.
- **Una sección por paquete de dominio**: las herramientas que agrega el
  paquete, sus requisitos de los datos y sus funciones de cálculo, con su
  código.

Cada herramienta muestra su estado, su descripción y una tabla con sus
argumentos. Una herramienta «Inactiva» dice la razón. Por ejemplo,
`query_dataset`, que lee una tabla de datos, está inactiva en una wiki sin
tablas de datos, y en una wiki cuyo paquete de dominio trae sus propias
herramientas para leerlas.

La aplicación viene con dos paquetes. Este capítulo describe `nutrition`. El
otro, `finance_argentina`, compara inversiones argentinas, y la wiki de ejemplo
`finanzas-argentinas` lo habilita. Su sección en la pestaña **Herramientas**
describe sus herramientas y los datos que necesita cada una.

## Qué agrega el paquete de nutrición

El paquete de nutrición agrega cuatro herramientas.

| Herramienta | Qué calcula | Pregunta que responde |
|---|---|---|
| `meal_totals` | los nutrientes de una comida: cada alimento con su peso en gramos | «¿Cuánta proteína dan 150 g de lentejas y 200 g de leche descremada?» |
| `rank_foods` | los alimentos ordenados por un nutriente, cada 100 g o cada 100 kcal | «¿Qué fruta tiene más vitamina C?» |
| `grams_for_target` | los gramos de un alimento que dan una cantidad buscada de un nutriente | «¿Cuántos gramos de espinaca dan 5 mg de hierro?» |
| `daily_share` | la cantidad diaria recomendada de un nutriente para cada etapa de la vida y, cuando la pregunta nombra un alimento, la parte que da una porción | «¿Cuánto hierro necesita una mujer de 30 años por día?», «¿Qué parte del calcio diario cubren 200 g de yogur?» |

Cada herramienta lleva el rótulo «Textual: el código agrega su resultado a la
respuesta.». El modelo escribe las oraciones de la respuesta. Debajo de esas
oraciones, el código agrega la tabla que devolvió la herramienta, tal como la
devolvió. La descripción y los argumentos de cada herramienta están en inglés,
también con la interfaz en castellano.

## Habilitar el paquete en una wiki

Un paquete corre solo en una wiki cuyo dueño lo habilita. Las wikis de ejemplo
`nutricion` y `nutrition` vienen con el paquete habilitado.

1. Abrir la pestaña **Herramientas**. La sección de cada paquete muestra su
   nombre y el estado «Habilitado en la wiki» o «No habilitado en la wiki».
2. Pulsar el nombre del paquete para abrir su sección.
3. Marcar **Habilitado en esta wiki**, o desmarcarlo para deshabilitar el
   paquete.
4. Pulsar **Guardar**. La elección se escribe en `wiki_config.toml`, en la lista
   `enabled` de la sección `[domains]`. Vale desde la pregunta siguiente.

![La sección nutrition de la pestaña Herramientas: la casilla «Habilitado en esta
wiki» marcada, la línea «Categorías que cumplen los requisitos: dairy, fruits,
legumes, recommended_amounts, vegetables», y las herramientas meal_totals,
rank_foods y grams_for_target, cada una marcada
«Activa».](imagenes/06_1-herramientas.png)

## Las comprobaciones de los datos

Un paquete habilitado comprueba las tablas de datos de la wiki antes de activar
una herramienta. Para el paquete de nutrición, cada tabla de la wiki es de una
de tres clases:

- **Una tabla de alimentos** declara `per: 100 g` en sus ajustes y tiene filas.
  Las herramientas la usan.
- **La tabla de cantidades recomendadas**, `recommended_amounts.md`, tiene la
  cifra `amount` y las columnas `nutrient` y `unit` en sus filas. `daily_share`
  la necesita.
- **Cualquier otra tabla** el paquete no la usa.

La sección del paquete lista las «Categorías que cumplen los requisitos», y las
«Categorías excluidas» con la razón de cada una. La tabla «Requisitos de los
datos» muestra cada categoría con el valor que declara su archivo y el estado
«Cumple» o «No cumple».

Una herramienta está «Activa» cuando el chat la puede llamar en esta wiki. Las
herramientas están activas cuando al menos una tabla de alimentos pasa su
comprobación. `daily_share` también necesita que pase la tabla de cantidades
recomendadas. El encabezado de la sección cuenta las herramientas activas, por
ejemplo «4 de 4 activas».

## Hacer una pregunta que necesita una cuenta

1. En la pestaña **Leer**, elegir el modo **Agente con comprobación de
   evidencia**.
2. Hacer una pregunta que nombre los alimentos, sus pesos y los nutrientes.
3. Leer la tabla que agregó el código debajo de las oraciones del modelo.

![La respuesta a «¿Cuánta proteína y cuánta fibra dan 150 g de lentejas y 200 g
de leche descremada?»: las oraciones del modelo, la nota sobre quién escribió
cada parte, la tabla «Totales de la comida» con una fila por alimento y un
total, y la línea «Datos: datasets/legumes.md (al 2018-04-01); datasets/dairy.md
(al 2018-04-01).».](imagenes/06_2-respuesta-herramienta.png)

Entre las oraciones y la tabla, una nota dice quién escribió cada parte: «Las
cifras del texto anterior las escribió el modelo, y el código las comparó con
los datos consultados. Las cifras de la tabla siguiente las calculó el código
con los datos que la tabla cita.»

## Ejemplo

La pregunta de la captura, en la wiki `nutricion`, llamó a `meal_totals`. Para
150 g de lentejas cocidas, la tabla «Totales de la comida» da 13.53 g de
proteína y 11.85 g de fibra: 9,02 g y 7,9 g cada 100 g, por 1,5. Para 200 g de
leche descremada da 6.74 g de proteína (3,37 g cada 100 g, por 2). El total es
20.27 g de proteína. La tabla de la leche descremada no tiene la cifra de
fibra, y la línea debajo de la tabla lo dice: «Fibra: la tabla de Leche
descremada no tiene el valor; el total no lo incluye.» La tabla escribe las
cifras con punto decimal, y las oraciones del modelo, con coma.

## Lo que un paquete de dominio no hace

- **Comprobar las oraciones del modelo.** La nota lo dice: las cifras de las
  oraciones de arriba de la tabla salen del modelo. Las cifras confiables son
  las de la tabla.
- **Correr en una wiki que no lo habilita.** Una wiki que tiene tablas de
  alimentos pero no lista `nutrition` en `[domains] enabled` no recibe ninguna
  herramienta de nutrición. El chat igual lee sus filas
  ([capítulo 4](04_tablas_de_datos.md)).
- **Dar consejo médico.** Las cantidades recomendadas son valores generales de
  referencia de la Office of Dietary Supplements de los NIH, por etapa de la
  vida.
