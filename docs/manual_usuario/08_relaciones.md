# 8. Relaciones

Un usuario lee la página Calcio y quiere saber qué otras páginas hablan del
calcio, y qué documentos las respaldan. La lista «Véase también» de la página
nombra unas pocas páginas, pero no los documentos, ni las páginas que enlazan a
Calcio. La pestaña **Ver relaciones** dibuja la wiki como un grafo, en el que
cada página y cada documento es un nodo. Cada línea une una página con una
página a la que enlaza, o con un documento que cita.

![La pestaña Ver relaciones de la wiki nutricion: un grafo de 35 nodos y 107
relaciones, con grupos alrededor de Potasio, Calcio, Hierro y Vitamina D, y a la
izquierda el campo «Buscar una página…», las casillas «Mostrar resúmenes» y
«Mostrar fuentes», y la leyenda Concepto, Resumen y
Fuente.](imagenes/08_1-relaciones.png)

## Leer el grafo

- **Los nodos azul oscuro** son páginas de concepto, **los nodos azul claro**
  páginas de resumen, y **los nodos amarillos** documentos de `sources/`. Un
  nodo más grande tiene más líneas.
- **La línea al pie del panel** cuenta los nodos y las relaciones que se ven en
  ese momento.
- Las páginas `index`, `overview` y `log` no son nodos.

## Usar el grafo

1. Abrir la pestaña **Ver relaciones**.
2. Escribir el título de una página en el campo «Buscar una página…» y pulsar
   Enter. El grafo se centra en la página y la resalta.
3. Marcar **Mostrar fuentes** para agregar los documentos. Desmarcar **Mostrar
   resúmenes** para ocultar las páginas de resumen.
4. Usar los botones de la esquina superior derecha para acercar y alejar, y
   **Encuadrar** para ver el grafo entero.
5. Pulsar un nodo de página para abrir la página. Pulsar un nodo de documento
   para abrir el documento en una pestaña nueva.

## El grafo de una página

**Relaciones**, en la barra de una página de la pestaña **Leer**, muestra solo
esa página y las páginas relacionadas con ella. **Profundidad 1** deja las
páginas enlazadas en forma directa. **Profundidad 2** agrega las páginas a las
que enlazan esas páginas. Este grafo muestra los documentos desde el principio:
desmarcar **Mostrar fuentes** los oculta. **Ver todo el grafo** vuelve al grafo
de la wiki, y **Leer la página** vuelve a la página.

## Ejemplo

En la wiki `nutricion`, el grafo de la captura tiene 35 nodos y 107 relaciones.
El nodo Calcio está entre Vitamina D, Carbonato de calcio, Osteoporosis y
Hemocromatosis. Las páginas del potasio forman un grupo aparte, arriba a la
derecha: Potasio, Hipopotasemia, Hiperpotasemia, Hipertensión arterial y el
nodo de resumen Ods Potassium. Ninguna línea une ese grupo con las páginas del
calcio. Los nodos de resumen llevan el nombre en inglés de su documento, como
Ods Iron para `ods-iron.md`.

## Lo que el grafo no hace

- **Editar enlaces.** El grafo solo lee. Los enlaces cambian cuando una página se
  edita, se ingiere o se repara.
- **Pesar una relación.** Una línea dice que una página enlaza a una página o
  cita un documento. La línea no dice cuánto de la página depende de esa página
  o de ese documento.
