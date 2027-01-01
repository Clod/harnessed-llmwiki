# 5. Vocabulario y alias

Un usuario de Argentina le pregunta a la wiki `nutricion` «¿Cuántas calorías
tiene la palta?». La tabla de datos llama a esa fruta «Aguacate», el nombre al que
se usa en España y en México. Sin ayuda, la wiki no sabe que «palta» y
«Aguacate» son la misma fruta. Un alias es otro nombre de un nombre que la wiki
cubre: con el alias «palta» de «Aguacate», la pregunta llega a la fila Aguacate.
La pestaña **Vocabulario** muestra los nombres que cubre la wiki y edita sus
alias.

![La pestaña Vocabulario de la wiki nutricion: los paneles «Padrón · 209»,
«Alias · 96», «Lista negra · 0», «Alias descartados · 0» y «Preguntas sobre
toda la wiki · 13».](imagenes/05_1-vocabulario.png)

## Los paneles

- **Padrón**: los nombres que cubre la wiki. Salen de cuatro lugares: las
  categorías y las claves de las tablas de datos, los títulos de las páginas de
  concepto, y los temas que declaran las páginas. Cada nombre muestra su origen:
  «dataset», «clave de dataset», «página» o «tema de página». Un clic en un
  nombre abre su página o su tabla de datos, y el campo «Buscar en el padrón…»
  filtra los nombres. En el modo Recuperación previa con la búsqueda por
  palabras, una pregunta que no nombra ninguno se rechaza. Las búsquedas
  vectorial e híbrida buscan igual ([capítulo
  2](02_hacer_preguntas.md#las-tres-búsquedas)). El padrón solo se lee: cambia
  con las páginas y con las tablas de datos.
- **Alias**: los otros nombres de cada nombre del padrón. Un alias marcado
  «generado» lo propuso el modelo durante una ingesta. Un alias marcado «manual»
  se escribió desde esta pestaña o en `wiki_config.toml`.
- **Lista negra**: términos que la wiki no cubre. Una pregunta que menciona uno
  se rechaza enseguida, antes de cualquier búsqueda.
- **Alias descartados**: alias que un nombre no debe tener nunca. La ingesta no
  los vuelve a escribir, y el chat no los usa.
- **Preguntas sobre toda la wiki**: expresiones como «este wiki» o «cada» que
  marcan una pregunta sobre la wiki entera. Una pregunta así recibe el panorama
  general y el índice de la wiki en lugar de unas pocas páginas. La lista
  empieza con las expresiones del idioma de la wiki. **Agregar** y **Quitar** la
  cambian, y el primer cambio escribe la lista entera en `wiki_config.toml`.
- **Pedidos de cálculo**: expresiones que marcan el pedido de un cálculo. El
  panel aparece solo cuando lo usa un paquete de dominio habilitado, como en la
  wiki `finanzas-argentinas` ([capítulo 6](06_paquetes_de_dominio.md)).

Encima de los paneles, «Hallazgos de la revisión del vocabulario» lista los
problemas que el código encontró en las listas. El bloque aparece solo cuando
hay alguno.

## Agregar un alias

1. Abrir la pestaña **Vocabulario**.
2. En el panel «Alias», escribir en el campo «Nombre del padrón» el nombre al que
   corresponde el alias. El campo sugiere los nombres del padrón.
3. Escribir el otro nombre en el campo «Alias».
4. Pulsar **Agregar**. El alias aparece como «manual».

## Quitar un alias equivocado

Un alias generado puede estar mal: dos palabras que se parecen pero nombran
cosas distintas, es decir, un falso sinónimo. Un alias que manda una pregunta al
nombre equivocado hace que el chat responda sobre otra cosa.

1. Buscar el alias en el panel «Alias».
2. Pulsar **Descartar** al lado de un alias generado, o **Quitar** al lado de
   uno manual.

Un alias descartado pasa al panel «Alias descartados», y la ingesta siguiente no
lo vuelve a proponer. **Volver a aceptar** anula el descarte. El alias vuelve
enseguida al panel «Alias», salvo que haya corrido una ingesta después del
descarte. En ese caso, vuelve cuando una ingesta lo propone otra vez.

## Dejar un tema afuera

1. En el panel «Lista negra», escribir el término en el campo «Término».
2. Pulsar **Agregar**.

La lista negra acepta solo un término que el padrón no tiene: un término que la
wiki cubre no puede ir a la lista negra.

Cada cambio de esta pestaña se escribe en `wiki_config.toml` como un commit de
la wiki, y vale desde la pregunta siguiente.

## Ejemplo

El archivo `wiki_config.toml` de la wiki `nutricion` tiene nombres regionales de
los alimentos, escritos a mano. Un fragmento:

```toml
[alias_datos]
"Aguacate" = ["palta"]
"Fresa" = ["frutilla"]
"Maíz dulce" = ["choclo", "elote"]
"Lentejas cocidas" = ["lentejas"]
```

La tabla `fruits.md` tiene la fila «Aguacate» en su columna de nombres en
castellano. El alias «palta» hace que la pregunta «¿Cuántas calorías tiene la
palta?», una de las preguntas de ejemplo de la wiki, llegue a esa fila. El panel
«Alias» de la captura también lista alias generados, como «Teens 14–18 years»
de la clave «Adolescentes de 14 a 18 años».

## Lo que el vocabulario no hace

- **Adivinar un nombre.** Un nombre regional que no es un alias no se reconoce
  como el nombre del padrón al que corresponde.
- **Editar el padrón.** El padrón cambia solo con las páginas, sus temas y las
  tablas de datos. Los temas de una página se editan en el editor de esa página.
- **Comprobar un alias generado.** El modelo propone los alias generados, y nada
  los comprueba. Cada alias nuevo aparece en la consola del escaneo para
  revisarlo ([capítulo 3](03_agregar_documentos.md)).
