# 2. Hacer preguntas

Un usuario le pregunta a un modelo de chat «¿Cuánto calcio necesita un adulto
por día?» y recibe una cifra sin fuente. El usuario no puede saber si la cifra
sale de un documento o del modelo. El chat de una wiki responde con las páginas
de la wiki y cita el documento de cada afirmación. El chat también marca las
oraciones y las cifras que ningún documento respalda.

## Hacer una pregunta

La conversación es el panel de la derecha de la pestaña **Leer**.

1. Abrir una página de la wiki en la pestaña **Leer**. La pregunta puede ser
   sobre esa página o sobre la wiki entera.
2. Escribir la pregunta en el campo «Preguntá algo…». Enter la envía, y
   Mayúsculas+Enter agrega una línea. Una conversación vacía también lista
   preguntas de ejemplo: un clic envía una.
3. Elegir el **Modo** antes de enviar. La sección siguiente compara los tres
   modos.
4. Elegir la **Búsqueda**, si la wiki tiene vectores. La sección [Las tres
   búsquedas](#las-tres-búsquedas) las compara.
5. Para comprobar cada oración de la respuesta, marcar **Verificar las
   oraciones**.
6. Pulsar **Enviar**.

La conversación conserva las preguntas anteriores, así que una segunda pregunta
puede decir «¿y para las mujeres mayores de 50?». **Limpiar** olvida la
conversación. Una pestaña nueva del navegador empieza una conversación nueva.

## Los tres modos

| Modo | Quién busca en la wiki | Qué comprueba el código |
|---|---|---|
| **Recuperación previa** | el código busca en la base de datos de la wiki antes de llamar al modelo, y le pasa al modelo los textos que encontró | que la respuesta salga de los textos que recibió el modelo |
| **Agente con comprobación de evidencia** | el modelo busca en la wiki con herramientas, y decide qué leer | que al menos una herramienta haya devuelto evidencia; si ninguna la devolvió, el código le pregunta una vez más al modelo, y después la respuesta lleva un aviso |
| **Sin verificación** | el modelo busca en la wiki con herramientas | nada: la respuesta aparece tal como la escribe el modelo |

La recuperación previa es el modo recomendado para las preguntas sobre las
páginas. El modo agente sirve para las preguntas que necesitan una herramienta
de cálculo ([capítulo 6](06_paquetes_de_dominio.md)).

En el modo de recuperación previa, el grupo «Comprobar que las páginas responden
la pregunta» agrega una comprobación de la respuesta:

- **Ninguna**: la respuesta se muestra tal como la escribió el modelo.
- **Cita de evidencia**: el modelo copia la oración de las páginas que responde
  la pregunta, y el código busca esa oración en las páginas.
- **Juez**: una llamada aparte al modelo dice si las páginas responden la
  pregunta.

Una comprobación fallida conserva la respuesta y la muestra con un aviso que
nombra la comprobación. **Jev — sin implementar** está deshabilitado: nombra una
alternativa que no está construida.

## Las tres búsquedas

Un usuario pregunta «¿Cómo castigaron a la reina al final de Blancanieves?». El
cuento dice que la reina tuvo que bailar con zapatos de hierro, y no usa la
palabra «castigo». La búsqueda por palabras no le pasa ese fragmento al modelo.
La búsqueda vectorial sí, porque compara significados.

| Búsqueda | Qué fragmentos recibe el modelo |
|---|---|
| **Por palabras** | los que tienen las palabras de la pregunta, o sus raíces |
| **Vectorial** | los de significado más cercano, aunque no compartan ninguna palabra con la pregunta |
| **Híbrida** | uno de la lista vectorial, uno de la lista por palabras, y así hasta completar la cantidad |

La aplicación, y no la base de datos, une las dos listas de la búsqueda híbrida
([capítulo 7](07_mantener.md#un-rag-de-bolsillo)).

La búsqueda vectorial compara vectores. Un vector es una lista de números que un
modelo calcula a partir de un texto. Dos textos de significado parecido tienen
vectores cercanos.

Las opciones **Vectorial** e **Híbrida** aparecen deshabilitadas hasta que se
instala la búsqueda vectorial y se calculan los vectores de la wiki ([capítulo
7](07_mantener.md#la-búsqueda-vectorial)). El texto emergente del selector dice
qué falta. El chat empieza con la búsqueda que fija la wiki ([capítulo
10](10_configuracion.md)).

**El riesgo de la búsqueda vectorial: siempre encuentra fragmentos.** La pregunta
«¿Cómo se repara una canilla que gotea?», hecha en la wiki de cuentos, no tiene
respuesta. La búsqueda por palabras no encuentra nada. La búsqueda vectorial trae
los fragmentos más cercanos, sobre cuentos. El modelo decide si responden. El
código no descarta ninguno por su distancia, porque las distancias de las
preguntas propias y ajenas a la wiki se superponen.

Para ver el riesgo:

1. Elegir la búsqueda **Vectorial**.
2. Hacer una pregunta ajena a la wiki.
3. Abrir «Fragmentos que recibió el modelo (N)», debajo de la respuesta.

**Cada búsqueda se equivoca para un lado distinto.** La diferencia se ve en el
modo **Recuperación previa**, con dos preguntas hechas en la wiki de cuentos:

| Pregunta | Por palabras | Vectorial o Híbrida |
|---|---|---|
| «¿Quién fue Wilhelm Grimm?» La wiki tiene la página «Hermanos Grimm» | El código rechaza la pregunta antes de buscar, porque no nombra ningún tema de la wiki | La búsqueda encuentra la página, y el modelo puede responder |
| «Dame una receta de empanadas.» La wiki no tiene ninguna | El código rechaza la pregunta antes de buscar | La búsqueda trae fragmentos de cuentos, y el modelo decide si responden |

La búsqueda por palabras rechaza de más. La búsqueda vectorial acepta de más: la
negativa depende del modelo, y el código no la garantiza. La lista negra rechaza
la pregunta en las tres búsquedas.

## Leer la respuesta

![La pregunta «¿Cuánto calcio necesita un adulto por día?» y su respuesta: 1.000
mg de calcio por día entre los 19 y los 50 años, y una lista por edad y sexo,
con las citas ods-calcium.md, dga-fiber-calcium-vitamin-d.md y
wiki/concepts/calcio.md, y al final un aviso de documento
fuente.](imagenes/02_1-respuesta.png)

- **Citas.** Cada afirmación termina con el nombre de su documento, como
  `ods-calcium.md`, o con la página que lo resume, como
  `wiki/concepts/calcio.md`. Los dos nombres son enlaces.
- **La línea debajo de la respuesta** nombra el modo y cuenta los tokens del
  turno y de la conversación entera.
- **Aviso de documento fuente.** En el modo de recuperación previa, cuando el
  modelo no encuentra la respuesta en las páginas, el código busca en los
  documentos de `sources/`. Después llama otra vez al modelo con esos pasajes.
  La respuesta termina entonces con el aviso «Esta respuesta proviene de un
  documento fuente sin página curada del wiki; verificá.». También busca en los
  documentos cuando la respuesta dice, en cualquier parte, que no encontró el
  dato. La segunda respuesta reemplaza a la primera. Pero si la segunda es un
  rechazo y la primera no empezaba con esa frase, se muestra la primera. En las
  preguntas siguientes, el modelo vuelve a leer las respuestas anteriores sin
  esa frase; la pantalla no cambia.
- **Oraciones sin respaldo.** Con **Verificar las oraciones** marcado, el
  verificador local compara cada oración de la respuesta con los pasajes que
  leyó el modelo. Una oración que ningún pasaje respalda aparece con fondo
  amarillo. Una línea como «2 de 5 oraciones sin respaldo» sigue a la respuesta.
- **Cifras sin respaldo.** En los modos Recuperación previa y Agente con
  comprobación de evidencia, una cifra de la respuesta que ningún pasaje, tabla
  ni pregunta respalda aparece con fondo rojo. Su texto emergente nombra la
  cifra más cercana de las fuentes. Una línea como «1 cifra sin respaldo» sigue
  a la respuesta.
- **Fragmentos que recibió el modelo.** Un bloque plegado debajo de la respuesta
  lista cada fragmento: su documento, su número, la búsqueda que lo encontró y su
  distancia a la pregunta. Una distancia menor indica un significado más cercano.
  Una respuesta equivocada con el fragmento correcto en la lista es un problema
  del modelo. Sin ese fragmento en la lista, es un problema de la búsqueda.
- **Aviso de la búsqueda vectorial.** El aviso «La búsqueda por palabras no
  encontró ningún fragmento. La búsqueda vectorial trajo los más cercanos, que
  pueden no responder.» aparece cuando ningún fragmento tiene las palabras de la
  pregunta. El aviso no cubre todas las preguntas ajenas: una sola palabra en
  común lo evita. En Recuperación previa, no aparece cuando la pregunta nombra
  una clave de una tabla de datos, como «blue»: la respuesta sale de las filas
  de esa clave.
- **Aviso de que la búsqueda usó las palabras.** Con la búsqueda Vectorial o
  Híbrida, dos avisos dicen que se usó la búsqueda por palabras en su lugar. «La
  búsqueda vectorial falló» indica un error. «Una búsqueda no tenía vectores para
  comparar» indica que falta calcular vectores: se calculan desde
  **Mantener**.
- **Datos que recibió el modelo.** Cuando el modelo recibió filas de una tabla
  de datos, un bloque plegado «Datos que recibió el modelo (N filas)» debajo de
  la respuesta tiene esas filas ([capítulo 4](04_tablas_de_datos.md)).
- **Los botones Criterio, Fuentes (N) y Respuesta**, encima del campo de la
  pregunta, abren la página de auditoría de la última respuesta en una pestaña
  nueva ([capítulo 11](11_trazas.md)).

Las marcas no cambian la respuesta guardada: al recargar la página, la respuesta
aparece sin ellas.

## Guardar una conversación como página

1. Pulsar **Guardar** en el encabezado de la conversación.
2. Escribir el «Título de la página» y pulsar **Guardar**. El modelo redacta una
   página con la conversación entera, y el diálogo «Revisar la página» muestra
   el borrador. Todavía no se escribe nada.
3. Editar el Markdown del borrador. **Vista previa** muestra cómo va a quedar la
   página.
4. Si se quiere, pulsar **Verificar el borrador**. El verificador marca las
   oraciones del borrador que ningún pasaje leído en la conversación respalda.
   El borrador no cambia.
5. Pulsar **Guardar en la wiki**. La página se escribe tal como está en el
   editor, y la wiki hace un commit ([capítulo 9](09_historial.md)).

Cuando ya existe una página con ese título, el diálogo lo avisa. El borrador
incorpora la conversación a esa página, y guardar la reemplaza.

## Ejemplo

La captura muestra la pregunta «¿Cuánto calcio necesita un adulto por día?»,
hecha en la wiki `nutricion`, en la página Calcio, en el modo de recuperación
previa. «1.000 mg de calcio por día» y las cifras por edad citan
`ods-calcium.md`, la ficha que resume la página Calcio. La respuesta termina con
el aviso de documento fuente: la respuesta salió de los pasajes del documento, no
de una página. La línea debajo de la respuesta dice «Recuperación previa ·
turno: 18.141 tokens».

## Lo que el chat no hace

- **Probar que una respuesta es correcta.** Para el verificador local, una
  oración sin marca está respaldada por un pasaje. El verificador es un modelo,
  y puede equivocarse. Una oración con marca puede ser verdadera.
- **Comprobar algo en el modo Sin verificación.** **Verificar las oraciones**
  está deshabilitado en ese modo, las cifras no reciben marca, y ningún bloque
  de fragmentos ni de filas de datos sigue a la respuesta.
- **Verificar sin el verificador local.** **Verificar las oraciones** y
  **Verificar el borrador** están deshabilitados hasta que el verificador se
  instala desde la pestaña **Mantener** ([capítulo 7](07_mantener.md)).
- **Escribir en la wiki por su cuenta.** El modelo no tiene ninguna herramienta
  que escriba una página. Una página del chat se escribe solo cuando el usuario
  pulsa **Guardar en la wiki**.
