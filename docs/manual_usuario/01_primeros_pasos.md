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

1. Pulsar **Abrir** en la fila de una wiki.
2. Para probar un ejemplo, pulsar **Abrir una copia** en la tabla «Wikis de
   ejemplo». La aplicación copia el ejemplo en la carpeta de wikis y abre la
   copia. El ejemplo original no cambia.
3. Para abrir una wiki que no está en la lista, pulsar **Abrir otra carpeta…** y
   elegir su carpeta.

Una carpeta que todavía no tiene una wiki muestra **Crear una wiki aquí…** en
ese diálogo. El diálogo pregunta el idioma de la wiki. **Crear la wiki** crea
las carpetas `wiki/`, `sources/` y `.llmwiki/` y un repositorio git.

## La pantalla de una wiki

Una wiki abre en la pestaña **Leer**, en su página `overview`.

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
  **Chat**, que muestran u ocultan el índice de páginas y la conversación.
- **EN | ES**: el idioma de la interfaz. El idioma de la interfaz no cambia el
  idioma de la wiki.

## Ejemplo

La wiki `nutricion` tiene ocho documentos en inglés sobre nutrientes y 35
páginas en castellano. La página Calcio, en la captura de arriba, dice «Cerca
del 30 % de los hombres mayores de 19 años no consume suficiente calcio». La
oración termina con `dga-fiber-calcium-vitamin-d.md`. Ese nombre es un enlace al
documento del que salió la oración.

## Lo que este capítulo no cubre

- **Usuarios.** La aplicación no tiene cuentas ni contraseña. Escucha solo en
  `localhost`, para un usuario en una máquina.
- **El idioma de una wiki.** El idioma se elige al crear la wiki. La pestaña
  **Configuración** lo muestra y no lo cambia.
