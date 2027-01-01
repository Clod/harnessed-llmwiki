# 2. Hacer preguntas

Un usuario le pregunta a un modelo de chat «¿Cuánto calcio necesita un adulto
por día?» y recibe una cifra sin fuente. El usuario no puede saber si la cifra
sale de un documento o del modelo. El chat de una wiki responde con las páginas
de la wiki y cita el documento de cada afirmación. El chat también marca las
oraciones y las cifras que ningún documento respalda.

## Hacer una pregunta

La conversación es el panel de la derecha de la pestaña **Leer**.

1. Abrir una página de la wiki en la pestaña **Leer**. La pregunta puede ser
   sobre esa página o sobre la wiki entera. Para preguntar sobre la wiki entera
   sin una página abierta, usar la pantalla de inicio ([capítulo
   1](01_primeros_pasos.md#la-pantalla-de-una-wiki)).
2. Escribir la pregunta en el campo «Preguntá algo…». Enter la envía, y
   Mayúsculas+Enter agrega una línea. Una conversación vacía también lista hasta
   cuatro preguntas de ejemplo: un clic envía una.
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
| **Recuperación previa** | el código busca en la base de datos de la wiki antes de llamar al modelo, y le pasa al modelo los textos que encontró | que la respuesta salga de los textos que recibió el modelo, y la cita de cada oración |
| **Agente con comprobación de evidencia** | el modelo busca en la wiki con herramientas, y decide qué leer | que al menos una herramienta haya devuelto evidencia; si ninguna la devolvió, el código le pregunta una vez más al modelo, y después la respuesta lleva un aviso |
| **Sin verificación** | el modelo busca en la wiki con herramientas | nada: la respuesta aparece tal como la escribe el modelo |

La recuperación previa es el modo recomendado para las preguntas sobre las
páginas. El modo agente sirve para las preguntas que necesitan una herramienta
de cálculo ([capítulo 6](06_paquetes_de_dominio.md)).

En el modo de recuperación previa, el grupo «Comprobar que las páginas responden
la pregunta» agrega una comprobación de la respuesta:

- **Ninguna**: la respuesta se muestra tal como la escribió el modelo.
- **Cita de evidencia**: el modelo copia la oración de las páginas que responde
  la pregunta, y el código busca esa oración en las páginas. La respuesta
  empieza con la oración, en una línea «Evidencia: …». La línea dice «Evidencia:
  ninguna» cuando el modelo no encontró una oración.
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
modo **Recuperación previa**, con dos preguntas hechas en la wiki de ejemplo
`cuentos-de-hadas`:

| Pregunta | Por palabras | Vectorial o Híbrida |
|---|---|---|
| «¿Quién fue Wilhelm Grimm?» La wiki tiene la página «Hermanos Grimm» | El código rechaza la pregunta antes de buscar, porque no nombra ningún tema de la wiki. La negativa sugiere la página «Hermanos Grimm» | La búsqueda encuentra la página, y el modelo puede responder |
| «Dame una receta de empanadas.» La wiki no tiene ninguna | El código rechaza la pregunta antes de buscar | La búsqueda trae fragmentos de cuentos, y el modelo decide si responden |

La búsqueda por palabras rechaza de más. La búsqueda vectorial acepta de más: la
negativa depende del modelo, y el código no la garantiza. La lista negra rechaza
la pregunta en las tres búsquedas.

## Leer la respuesta

![La pregunta «¿Por qué conviene tomar el calcio y el hierro en momentos
diferentes?» y su respuesta: el calcio puede interferir con la absorción del
hierro. Los números de cita 1 y 2 siguen a cada oración, y debajo aparece la línea
«Referencia según las citas del modelo: calcio.md».](imagenes/02_1-respuesta.png)

- **Citas.** En el modo Recuperación previa, un número pequeño después de una
  oración es un enlace a su página o a su documento. En los otros dos modos, el
  modelo escribe el nombre del documento, como `ods-calcium.md`, o el de la página,
  como `wiki/concepts/calcio.md`. Los nombres son enlaces.
- **La línea debajo de la respuesta** nombra el modo y cuenta los tokens del
  turno, con su entrada y su salida, y los de la conversación entera.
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
- **Número de cita.** En el modo Recuperación previa, el modelo escribe el
  número del fragmento que usó, y el código comprueba que existe y que contiene
  las cifras. Un fragmento es un trozo numerado del texto que el código le pasa
  al modelo. El código quita de la respuesta el número que escribió el modelo, y
  muestra después de la oración un número propio: 1, 2, 3, en el orden en que la
  respuesta usa los fragmentos. El número es un enlace a la página o al
  documento, y su texto emergente muestra la oración del fragmento más parecida a
  la oración de la respuesta. Un fragmento de una tabla de datos no tiene enlace.
  La tabla que está después de esta lista dice qué puede aparecer después de una
  oración.
- **La línea «Referencia según las citas del modelo»** nombra las páginas de los
  fragmentos citados. Con **Verificar las oraciones** marcado, la línea dice
  «Referencia según las citas comprobadas», y nombra solo las páginas de las
  oraciones respaldadas, o «ninguna».
- **Colores de las oraciones.** Con **Verificar las oraciones** marcado, el
  verificador local compara cada oración con el fragmento citado. Si ese
  fragmento no alcanza, la compara con los otros pasajes que leyó el modelo.
  Cuando otro fragmento la respalda, el número pasa a ser el de ese fragmento.
  Una oración respaldada no tiene color. Las otras tienen uno de dos:
  - **Amarillo, «no confirmada».** La oración tiene un origen posible, casi
    siempre una cita válida, y el verificador no la confirma. El verificador
    puede equivocarse: conviene leer el fragmento.
  - **Naranja, «sin soporte»**, con subrayado doble. La oración no tiene una
    cita válida, y el verificador no encontró un texto que la respalde.

  Una línea como «1 de 3 oraciones sin confirmar; 1 sin soporte» sigue a la
  respuesta. La línea cuenta además las citas corregidas, es decir, las citas
  cuyo número pasó a ser el de otro fragmento. En el modo Agente con
  comprobación de evidencia, la oración sin respaldo aparece en amarillo, y la
  línea dice «2 de 5 oraciones sin respaldo».

  Una oración con subrayado punteado tiene como único respaldo la descripción de
  una imagen, un texto que escribió el modelo de visión. Un enlace después de la
  oración abre la imagen, y la línea cuenta esas oraciones: «1 respaldada por
  una descripción de imagen».
- **Cifras sin respaldo.** En los modos Recuperación previa y Agente con
  comprobación de evidencia, una cifra de la respuesta que ningún pasaje, tabla
  ni pregunta respalda aparece con fondo rojo. Su texto emergente nombra la
  cifra más cercana de las fuentes. Una línea como «1 cifra sin respaldo» sigue
  a la respuesta. La comprobación tiene tres límites:
  - No comprueba una fecha, un número escrito en palabras, ni un número entero
    de 0 a 12 sin signo de porcentaje ni moneda. «10 g» no se comprueba.
  - Compara la unidad cuando la respuesta y la fuente escriben una: «500 mg» en
    una página no respalda «500 g».
  - Acepta una cifra que está en cualquier texto que recibió el modelo, también
    cuando ese texto habla de otra cosa.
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

La pantalla conserva los números de cita y los colores al recargar la página.
Una respuesta en curso no se interrumpe cuando el usuario sale de la pestaña
**Leer**: al volver, la conversación muestra la respuesta, o su avance.
El historial que recibe el modelo y las páginas guardadas no tienen los números
de cita.

| Después de la oración | Qué significa |
|---|---|
| `1` | cita válida: el fragmento existe y contiene las cifras de la oración |
| `1?` | cita dudosa: el fragmento citado no contiene una cifra de la oración. Con el verificador, también una oración que el verificador no respalda |
| `?` | el modelo citó un fragmento que no existe |
| `sin cita` | el modelo no dijo de dónde salió la oración |
| `aviso`, en gris | un aviso del modelo que el código no puede comprobar: el modelo dice que los textos no traen un dato |
| nada | la oración toma el origen de otra oración de su párrafo, o puede salir de una herramienta. Un título tampoco lleva nada |

Con el verificador, una oración sin número del modelo que un fragmento
respalda recibe el número de ese fragmento.

Sin el verificador, una línea como «3 de 5 oraciones con cita válida; 1 cita
dudosa; 1 sin cita» sigue a la respuesta cuando hay una cita dudosa o una
oración sin cita. Los números de cita se apagan en el archivo
`wiki_config.toml` de la wiki, con `[pre_retrieval] citation_marks = false`
([capítulo 10](10_configuracion.md)).

![Una respuesta de cuatro oraciones: la primera con el número 1, la segunda con
fondo amarillo y «1?», la tercera con fondo naranja, subrayado doble y «sin
cita», y la cuarta con «aviso» en gris. Debajo, la línea «1 de 3 oraciones sin
confirmar; 1 sin soporte».](imagenes/02_2-citas.png)

La respuesta de esta captura está escrita a mano, y el verificador es
simulado. La captura muestra cada caso, y no es la respuesta de un modelo.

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
5. Pulsar **Guardar en la wiki**. La página se escribe entre las páginas de
   concepto, tal como está en el editor, y la wiki hace un commit ([capítulo
   9](09_historial.md)).

Cuando ya existe una página con ese título, el diálogo lo avisa. El borrador
incorpora la conversación a esa página, y guardar la reemplaza.

## Ejemplo

La captura muestra la pregunta «¿Por qué conviene tomar el calcio y el hierro en
momentos diferentes?», hecha en la wiki `nutricion`, en la página Calcio, en el
modo de recuperación previa. Los números 1 y 2 después de cada oración son
enlaces a la página Calcio. El modelo escribió además `ods-iron.md`, el
documento que cita esa página. La línea debajo de la respuesta empieza con
«Recuperación previa · turno: 9.879 tokens».

## Lo que el chat no hace

- **Probar que una respuesta es correcta.** Una cita válida no prueba que el
  fragmento diga lo mismo, y «sin soporte» no prueba que la oración sea falsa.
  El verificador local es un modelo, y puede equivocarse al respaldar una
  oración y al no confirmarla.
- **Comprobar algo en el modo Sin verificación.** **Verificar las oraciones**
  está deshabilitado en ese modo, las cifras no reciben marca, y ningún bloque
  de fragmentos ni de filas de datos sigue a la respuesta.
- **Verificar sin el verificador local.** **Verificar las oraciones** y
  **Verificar el borrador** están deshabilitados hasta que el verificador se
  instala desde la pestaña **Mantener** ([capítulo 7](07_mantener.md)).
- **Escribir en la wiki por su cuenta.** El modelo no tiene ninguna herramienta
  que escriba una página. Una página del chat se escribe solo cuando el usuario
  pulsa **Guardar en la wiki**.
