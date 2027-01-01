# 7. Mantener la wiki

Un usuario borra un documento desde la pestaña **Ingestar**. Tres páginas de
concepto citaban ese documento y también citan otros, así que las tres páginas
quedan, marcadas como obsoletas. Un mes después, un enlace de otra página apunta
a una página que ya no existe. Un lector no ve ninguno de los dos problemas sin
abrir las páginas una por una. La pestaña **Mantener** encuentra esos problemas
y los repara, página por página o para la wiki entera.

![La pestaña Mantener de la wiki nutricion: la línea de configuración con el
modelo, el servidor, Java, LibreOffice, OCR, «Verificador NLI Instalado» y
«Búsqueda vectorial Instalado», los paneles «Páginas de resumen», «Verificar
páginas», «Lint y reparación», «Páginas obsoletas · 0», «Vectores de los
fragmentos · 92/92» e «Índice de la wiki», y la consola
«Progreso».](imagenes/07_1-mantener.png)

## La línea de configuración

La línea de arriba muestra lo que usa la wiki:

- **Modelo** y **Servidor**: el modelo y la dirección de su servicio.
- **Java** y **LibreOffice**: los programas que leen los PDF y los archivos de
  oficina.
- **OCR**: el motor que lee los PDF escaneados.
- **Verificador NLI**: el verificador local de oraciones.
- **Búsqueda vectorial**: la extensión de SQLite y el modelo que buscan por
  significado.

Un programa que falta explica por qué puede fallar una ingesta
([capítulo 3](03_agregar_documentos.md)).

El verificador local es un modelo que corre en la computadora y comprueba si un
pasaje respalda una oración. Cuando la línea dice «No está instalado»,
**Instalar el verificador** lo descarga después de una confirmación: sus
paquetes, entre 0,5 y 1 GB, y su modelo, unos 550 MB. Los botones que verifican
se habilitan en la próxima carga de cada pantalla, sin reiniciar.

## Los paneles

Cada panel hace una tarea. Cada botón que borra o reescribe pide primero una
confirmación, y en una wiki corre una sola operación por vez. La consola
«Progreso» muestra cada paso.

| Panel | Botón | Qué hace | Llama al modelo |
|---|---|---|---|
| Páginas de resumen | **Regenerar las páginas de resumen** | escribe de nuevo la página de resumen de cada documento, con el texto ya extraído. Los cambios hechos a mano en esas páginas se pierden. Las páginas de concepto no cambian | sí |
| Verificar páginas | **Verificar todas las páginas** | comprueba cada oración de cada página contra el texto de sus documentos. El texto de las páginas no cambia | no: solo el verificador local |
| Lint y reparación | **Revisar y reparar la wiki** | revisa todas las páginas de la wiki y repara los problemas que encuentra, como un enlace a una página que no existe. La reparación puede reescribir y borrar páginas | sí |
| Páginas obsoletas | **Conservar la página**, uno por página | quita la marca de obsoleta de esa página. Su texto no cambia | no |
| Páginas obsoletas | **Borrar N páginas obsoletas** | borra las páginas marcadas como obsoletas | no |
| Vectores de los fragmentos | **Calcular los vectores** | calcula el vector de cada fragmento que no lo tiene. El título del panel cuenta los fragmentos con vector y el total | no: solo el modelo local que calcula los vectores |
| Imágenes | **Describir las imágenes** | pide al modelo de visión una descripción de cada imagen que no la tiene, y la agrega al texto de su documento. El panel cuenta las imágenes conservadas, las descritas y las que quedaron sin describir, con el motivo | sí: una llamada al modelo de visión por imagen |
| Índice de la wiki | **Reconstruir el índice** | reconstruye el índice de búsqueda con `sources/` y `wiki/`. El índice anterior se guarda como `.llmwiki/index.db.bak` | no |

Las confirmaciones de **Regenerar las páginas de resumen** y de **Revisar y
reparar la wiki** tienen la casilla **Verificar las páginas generadas**. Con la
casilla marcada, el verificador local comprueba las páginas que escribió la
operación.

El panel «Imágenes» aparece solo cuando la wiki conserva las imágenes de sus
documentos ([capítulo 10](10_configuracion.md)).

**La reconstrucción del índice pierde tres datos.** Las páginas obsoletas dejan
de estar marcadas, y los contadores y las fechas de creación de las páginas
empiezan de nuevo. La reconstrucción extrae otra vez el texto de cada documento.
Necesita Java para un PDF o un archivo de oficina, y también LibreOffice para un
archivo de oficina.

Una página obsoleta es una página que cita un documento borrado y que no se
volvió a escribir después. La página todavía puede apoyarse en sus otros
documentos. Su texto también puede tener todavía oraciones del documento
borrado. En la pestaña **Leer**, un aviso encima de la página dice desde cuándo
está obsoleta.

## Revisar y reparar la wiki entera

1. Abrir la pestaña **Mantener**.
2. Pulsar **Revisar y reparar la wiki**, después **Revisar y reparar**, y seguir
   la consola.
3. Cuando el panel muestra páginas obsoletas, pulsar cada título para leer la
   página. Editar la página si tiene texto del documento borrado, y pulsar
   **Conservar la página**. Editarla no quita la marca.
4. Pulsar **Borrar N páginas obsoletas** para borrar las páginas que todavía
   tienen la marca.
5. Para marcar las oraciones que ningún documento respalda, pulsar **Verificar
   todas las páginas**. Una página verificada muestra sus marcas en la pestaña
   **Leer**.

Cada operación que cambia páginas hace un commit, que es un punto de la pestaña
**Historial** ([capítulo 9](09_historial.md)).

## La búsqueda vectorial

La búsqueda vectorial encuentra un fragmento que no comparte ninguna palabra con
la pregunta ([capítulo 2](02_hacer_preguntas.md#las-tres-búsquedas)). Es opcional
y viene apagada.

Para usarla en una wiki que ya tiene documentos:

1. Pulsar **Instalar la búsqueda vectorial** en la línea de configuración, y
   confirmar. La instalación baja el modelo que calcula los vectores, unos 470
   MB, y los mismos paquetes que usa el verificador, si no están instalados.
2. Recargar la pestaña y pulsar **Calcular los vectores**. La operación corre en
   la computadora y no llama al modelo de lenguaje.
3. Marcar **Calcular los vectores** en la pestaña **Configuración**. Desde ese
   momento, cada operación que escribe páginas o documentos termina calculando
   los vectores nuevos.
4. Elegir la búsqueda en el chat.

### Cuando dice «Este Python no la puede usar»

La búsqueda vectorial es una extensión de SQLite. El Python de algunos
instaladores no carga extensiones: ocurre con el de python.org en macOS. La wiki
funciona igual, y busca por palabras. El remedio es crear otra vez el entorno con
otro Python:

1. Instalar Python con Homebrew (`brew install python@3.12`) o con `uv` (`uv
   python install 3.12`).
2. Borrar la carpeta `.venv` de la aplicación. Las wikis no están en esa carpeta.
3. Correr `quickstart.py` con el Python nuevo.

### Un RAG de bolsillo

Esta búsqueda vectorial está hecha para una wiki en una computadora. Sirve para
comparar las búsquedas con documentos propios antes de diseñar un sistema. **En un
sistema productivo de escala conviene otra arquitectura.**

| | En esta wiki | En un sistema de escala |
|---|---|---|
| El modelo que calcula los vectores | fijo, `multilingual-e5-small`: corre en la computadora, en varios idiomas | elegido midiendo varios modelos con preguntas propias |
| La comparación | con todos los vectores, en cada pregunta | con un índice que compara solo una parte |
| La unión de las dos listas, en la búsqueda híbrida | la hace el código de la aplicación: un fragmento de cada lista por vez | la hace la base de datos, en la misma consulta |
| El orden de los resultados | el de cada búsqueda | el de un segundo modelo, que relee los primeros resultados |

**La base de datos no hace la búsqueda híbrida.** SQLite hace la búsqueda por
palabras y compara los vectores. La aplicación une las dos listas. Algunas bases
de datos, como Weaviate, Qdrant o Elasticsearch, reciben una sola consulta y
devuelven una sola lista. En general suman las posiciones de cada fragmento en
ambas listas. Los resultados de la búsqueda híbrida de esta wiki no predicen los
de esas bases de datos.

El modelo lee 512 tokens de cada fragmento. El final de un fragmento más largo no
cuenta en su vector.

## Cargar contenido de otro proceso

El chat busca en la base de datos de la wiki, `.llmwiki/index.db`. No depende del
proceso que escribió las páginas. Las puede escribir un programa propio, con un
modelo de lenguaje o sin él: por ejemplo, a partir de la exportación de un
sistema de gestión documental.

1. Escribir un archivo Markdown por tema en la carpeta `wiki/concepts/` de la
   wiki. Cada archivo necesita un título: el campo `title` de su encabezado YAML,
   o su primer título.
2. Abrir la pestaña **Mantener** y pulsar **Reconstruir el índice**. No llama a
   ningún modelo.
3. Para buscar por vectores, pulsar **Calcular los vectores** cuando termina la
   reconstrucción.
4. Hacer una pregunta en la pestaña **Leer**, y abrir **Fuentes** para ver los
   textos que recibió el modelo.

**Los títulos deciden qué preguntas acepta el chat.** En el modo de recuperación
previa con la búsqueda por palabras, el código rechaza una pregunta que no nombra
ningún tema de la wiki. Una wiki con documentos en `sources/` y sin páginas
rechaza preguntas que los documentos responden.

**Un programa que escribe directamente en `index.db`** también necesita el paso
de los vectores: la aplicación no detecta los fragmentos que escribió otro
programa. **Reconstruir el índice** descarta esos fragmentos, porque vuelve a
empezar desde los archivos de `sources/` y `wiki/`.

## Trabajar sobre una página

La barra de una página en la pestaña **Leer** actúa solo sobre esa página:

- **Editar** abre el editor: el Markdown a la izquierda, una vista previa a la
  derecha, y los temas de la página. **Guardar** escribe la página como un
  commit.
- **Verificar** comprueba cada oración de la página contra sus documentos. Una
  oración que ningún documento respalda recibe un fondo de color, y el texto
  emergente de una oración respaldada nombra su documento.
- **Borrar** pide una confirmación, y **Borrar la página** borra la página. Los
  enlaces a la página se quitan, y la página queda en el historial. Las páginas
  `index`, `overview` y `log` no se pueden borrar.

Una página obsoleta tiene un botón más, **Conservar la página**, en el aviso
encima de su texto. Hace lo mismo que el botón de la pestaña **Mantener**.

Debajo de la barra, una línea da el estado de la verificación:

| Línea | Qué significa |
|---|---|
| «Sin verificar» | nadie verificó la página |
| «1 de 9 oraciones sin respaldo» | el resultado de la última verificación |
| «Verificación desactualizada…» | la página o uno de sus documentos cambió después de la verificación: hay que verificar la página otra vez |
| «Sin fuentes para verificar» | la página no cita ningún documento |

## Ejemplo

El panel «Páginas obsoletas · 0» de la captura dice que ninguna página de la
wiki `nutricion` cita un documento borrado. La línea de configuración muestra
«Verificador NLI Instalado», así que **Verificar todas las páginas** está
habilitado.

## Lo que el mantenimiento no hace

- **Comprobar lo que afirma una página.** Lint y reparación arreglan la forma de
  las páginas y sus enlaces. Que una oración diga bien lo que dice su documento
  depende del modelo que escribió la página. **Verificar todas las páginas**
  marca las oraciones que ningún pasaje respalda, y el verificador puede
  equivocarse.
- **Quitar el texto de un documento borrado.** Una página obsoleta no registra
  qué oración salió de qué documento. El usuario edita la página y la conserva,
  o la borra.
- **Cambiar `sources/`.** Ningún botón de esta pestaña edita ni borra un archivo
  de documento.
