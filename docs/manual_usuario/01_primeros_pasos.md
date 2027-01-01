# 1. Primeros pasos

Un usuario tiene una carpeta de PDF sobre nutrición y quiere hacerles
preguntas. Buscar en cada PDF a mano da una lista de pasajes, no una respuesta.
Una wiki guarda páginas que un modelo escribió a partir de esos documentos, y
cada oración de una página nombra el documento del que salió. Este capítulo
instala la aplicación, abre una wiki y muestra las pestañas de su pantalla.

## Instalar e iniciar

1. Descargar el proyecto desde GitHub (**Code → Download ZIP**) y extraerlo, o
   clonarlo con git.
2. Correr el instalador: `install.cmd` en Windows, `bash install.sh` en macOS y
   Linux.
3. Aceptar la carpeta de wikis que propone el instalador, o escribir otra. El
   instalador copia las wikis de ejemplo en esa carpeta.
4. Iniciar la aplicación: `open_web.cmd` en Windows, `bash open_web.sh` en macOS
   y Linux. El navegador abre <http://localhost:8765>.
5. Abrir una wiki, después la pestaña **Configuración**, y fijar el modelo del
   chat ([capítulo 10](10_configuracion.md)).

Las páginas de una wiki se leen sin modelo. El chat y la ingesta de documentos
necesitan uno. [`INSTALLER.md`](../../INSTALLER.md), en inglés, explica cada
paso del instalador, y [`README_ES.md`](../../README_ES.md) da la instalación
manual.

## Elegir una wiki

La primera pantalla, «Elegí una wiki», lista las wikis de la carpeta de wikis,
con su idioma y sus cantidades de fuentes y de páginas.

![La pantalla «Elegí una wiki»: una tabla con las wikis nutricion y nutrition,
y debajo la tabla «Wikis de ejemplo» con cinco ejemplos y los enlaces «Abrir» y
«Abrir una copia».](imagenes/01_1-selector.png)

1. Pulsar **Abrir** en la fila de una wiki. El rótulo «última abierta» marca la
   wiki que se abrió más recientemente.
2. Para probar un ejemplo, pulsar **Abrir una copia** en la tabla «Wikis de
   ejemplo». La aplicación copia el ejemplo en la carpeta de wikis y abre la
   copia. El ejemplo original no cambia. Cuando la copia ya existe, el botón
   dice **Abrir** y abre esa copia.
3. Para abrir una wiki que no está en la lista, pulsar **Abrir otra carpeta…** y
   elegir su carpeta. Escribir la ruta de la carpeta en el campo, o pulsar las
   subcarpetas, y después pulsar **Abrir esta carpeta**. **Crear carpeta** crea
   una carpeta dentro de la que se muestra.

Una wiki abierta desde otra carpeta queda en la lista. **Quitar de la lista** la
saca de la lista, y su carpeta sigue en el disco.

Una carpeta que todavía no tiene una wiki muestra **Crear una wiki aquí…** en
ese diálogo. El diálogo pide el **Idioma de la wiki**. **Crear la wiki** crea
las carpetas `wiki/`, `sources/` y `.llmwiki/` y el archivo `wiki_config.toml`.

La primera vez que se abre una wiki, la aplicación crea además un repositorio
git en su carpeta, para la pestaña **Historial** ([capítulo
9](09_historial.md)). Una wiki que tiene su propio repositorio lo conserva.

## La pantalla de una wiki

Una wiki abre en la pestaña **Leer**, en su pantalla de inicio. La pantalla de
inicio muestra el nombre de la wiki y la conversación. Una pregunta hecha ahí es
sobre la wiki entera: el chat no envía con ella ninguna página abierta.
**Inicio**, en la barra de una página, vuelve a esa pantalla. Una wiki sin
páginas abre en la pestaña **Ingestar**.

La captura muestra la misma pestaña con una página abierta.

![La pestaña Leer de la wiki nutricion: el encabezado con el selector de wiki y
nueve pestañas, la página Calcio en el centro, con citas como
dga-fiber-calcium-vitamin-d.md después de cada oración, y el panel de la
conversación a la derecha.](imagenes/01_2-leer.png)

El encabezado tiene, de izquierda a derecha:

- **llmwiki**: vuelve a la pantalla «Elegí una wiki».
- **El selector de wiki**: cambia a otra wiki sin volver a la lista.
- **Las nueve pestañas**, cada una con su capítulo:

  | Pestaña | Qué hace el usuario en ella | Capítulo |
  |---|---|---|
  | Leer | lee las páginas y hace preguntas | [2](02_hacer_preguntas.md) |
  | Ingestar | agrega documentos | [3](03_agregar_documentos.md) |
  | Mantener | revisa y repara la wiki | [7](07_mantener.md) |
  | Ver relaciones | ve el grafo de páginas y documentos | [8](08_relaciones.md) |
  | Vocabulario | edita los otros nombres de cada término | [5](05_vocabulario.md) |
  | Datos | lee las tablas de datos | [4](04_tablas_de_datos.md) |
  | Herramientas | ve y habilita las herramientas de cálculo | [6](06_paquetes_de_dominio.md) |
  | Historial | vuelve a un punto anterior | [9](09_historial.md) |
  | Configuración | fija los modelos y las opciones de la wiki | [10](10_configuracion.md) |

- **El nombre del modelo del chat**, y después los botones **Índice** y
  **Chat**, que muestran u ocultan el índice de páginas y la conversación. Solo
  la pestaña **Leer** muestra el nombre y los dos botones.
- **Ayuda**: abre, en otra pestaña del navegador, el capítulo de este manual
  sobre la pantalla actual. La lista de wikis también tiene este enlace.
- **EN | ES**: el idioma de la interfaz. El idioma de la interfaz no cambia el
  idioma de la wiki.

La línea entre dos paneles cambia su ancho: se arrastra, o se selecciona y se
mueve con las flechas del teclado. Un doble clic restaura el ancho.

## Buscar una página

El índice lista las páginas por título. Un usuario que quiere leer sobre la
absorción del hierro escribe «absorción» en el campo del índice y no encuentra
ninguna página: ningún título de la wiki `nutricion` tiene esa palabra. El
switch **Texto** hace que el mismo campo busque en el texto de las páginas.

![La pestaña Leer con el índice abierto: el campo tiene «absorción», el switch
Texto está encendido y una lista reemplaza al índice. La primera entrada es
Hierro, sección Definición, con un fragmento donde «absorción» está
resaltada.](imagenes/01_3-buscar.png)

1. Si el índice está oculto, hacer clic en **Índice** en el encabezado.
2. Escribir una palabra en el campo «Buscar títulos…». El índice deja las
   páginas cuyo título la contiene. Los tildes y las mayúsculas no cuentan.
3. Para buscar en el texto de las páginas, marcar **Texto**. El campo pasa a
   decir «Buscar en texto…», y una lista de páginas reemplaza al índice.
4. Hacer clic en una entrada de la lista para abrir su página. La página abierta
   muestra la misma búsqueda, así que las otras entradas siguen a un clic.
5. Desmarcar **Texto** para volver a ver el índice.

Cada entrada de la lista da el título de la página, su sección y un fragmento de
su texto con las palabras resaltadas. «absorción» lista 7 páginas. La primera es
Hierro: «cuya absorción depende de su origen: hemo (animal) o no hemo
(vegetal)».

- **Los tildes y las mayúsculas** no cuentan, y una palabra coincide en
  cualquiera de sus formas: «absorcion» lista las mismas 7 páginas que
  «absorción».
- **Una frase entre comillas** tiene que aparecer tal como está escrita, con sus
  tildes. `"vitamina D"` lista las 13 páginas que tienen esas dos palabras
  juntas.
- **Ninguna página con todas las palabras**: la lista muestra las páginas que
  tienen algunas, debajo del aviso «Ninguna página contiene todas las palabras.
  Estas páginas contienen algunas.» «absorción hierro zinc» lista 11 páginas con
  ese aviso.

## Ejemplo

La wiki `nutricion` tiene ocho documentos en inglés sobre nutrientes y 35
páginas en castellano. La página Calcio, en la captura de arriba, dice «Cerca
del 30 % de los hombres mayores de 19 años no consume suficiente calcio». La
oración termina con `dga-fiber-calcium-vitamin-d.md`. Ese nombre es un enlace al
documento del que salió la oración.

## Lo que este capítulo no cubre

- **Las páginas index, overview y log.** El switch **Texto** no busca en ellas.
- **Usuarios.** La aplicación no tiene cuentas ni contraseña. Escucha solo en
  `localhost`, para un usuario en una máquina. Rechaza un cambio que pide una
  página de otro sitio web.
- **El idioma de una wiki.** El idioma se elige al crear la wiki. La pestaña
  **Configuración** lo muestra y no lo cambia.
