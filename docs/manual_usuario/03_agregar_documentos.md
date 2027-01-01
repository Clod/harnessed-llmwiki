# 3. Agregar documentos

Un usuario copia diez PDF en la carpeta `sources/` de una wiki con el
explorador de archivos. La wiki no los lee por su cuenta: nada vigila la
carpeta. Cuando el usuario abre la wiki, un aviso encima de la página lista los
archivos de `sources/` que nunca se ingirieron. La pestaña **Ingestar**
convierte cada documento en páginas. Ingerir un documento extrae su texto y
escribe una página de resumen del documento. También escribe o actualiza una
página de concepto por cada tema que cubre el documento.

![La pestaña Ingestar de la wiki nutricion: los paneles «Agregar documentos» y
«Carpeta sources/», la consola «Progreso», y la tabla «Fuentes · 8» con ocho
documentos en el estado lista.](imagenes/03_1-ingestar.png)

## Dos maneras de agregar un documento

La pestaña **Ingestar** tiene dos paneles. Los dos terminan en la misma ingesta
de cada archivo, y los dos escriben las mismas páginas.

| | El formulario de carga, «Agregar documentos» | El escaneo, «Carpeta sources/» |
|---|---|---|
| **Qué hace el usuario** | elige archivos de la computadora y pulsa **Ingestar** | copia archivos en `sources/`, y después pulsa **Escanear sources/** |
| **Qué archivos ingiere** | los archivos elegidos | cada archivo de `sources/` que es nuevo, que cambió, o cuya última ingesta falló |
| **Adónde va el archivo** | el formulario copia el archivo en `sources/` | el archivo ya está en `sources/` |
| **Archivos quitados a mano** | no los busca | los quita primero de la wiki, con las páginas que solo ellos respaldaban |
| **Alias de los archivos de datos** | no los genera | los genera de nuevo cuando `datasets/` cambió |
| **Revisión al final** | sin el modelo, o con el modelo cuando **Reparación completa con el modelo, más lenta** está marcado | solo sin el modelo |
| **Verificación de las páginas** | con la casilla **Verificar las páginas generadas** | con la casilla **Verificar las páginas generadas** del panel del escaneo |

El formulario de carga sirve para uno o dos documentos a mano. El escaneo sirve
para los archivos copiados en `sources/` con otro programa, y para los archivos
editados o borrados ahí.

Los formatos son PDF, archivos de oficina (`.docx`, `.doc`, `.odt`, `.rtf`),
Markdown, texto y, cuando la wiki no ignora las imágenes, archivos de imagen.
El formulario de carga lista los formatos de la wiki en su campo de archivo. Un
PDF o un archivo de oficina necesita Java, y un archivo de oficina también
necesita LibreOffice. La pestaña **Mantener** muestra si los dos están
instalados ([capítulo 7](07_mantener.md)).

## Subir un documento

1. Abrir la pestaña **Ingestar**.
2. En el panel «Agregar documentos», pulsar el campo de archivo y elegir uno o
   más archivos. El campo lista los formatos de la wiki.
3. Si se quiere, marcar **Reparación completa con el modelo, más lenta**:
   después de la ingesta, el modelo también repara las páginas que la ingesta
   tocó.
4. Si se quiere, marcar **Verificar las páginas generadas**: el verificador
   local comprueba cada oración de las páginas nuevas contra el texto de sus
   documentos.
5. Pulsar **Ingestar**. La consola «Progreso» muestra cada paso, y la tabla
   «Fuentes» lista el documento nuevo cuando termina la ingesta.

Un archivo con un formato que la wiki no lee, o con un nombre inválido, se
rechaza con una línea en la consola. La última línea de la consola cuenta los
archivos rechazados: «🏁 Ingesta: 1 ingestados, 0 omitidos, 0 fallidos, 2
rechazados».

Un archivo con el nombre de un documento que la wiki ya tiene reemplaza ese
documento. La consola dice «♻️ … — se reemplazó la versión anterior», y la
ingesta escribe otra vez su página de resumen.

## Agregar una página web

Un usuario lee un artículo en la web y lo quiere en la wiki. Alcanza con la
dirección de la página: la aplicación descarga la página, y el usuario edita su
texto antes de la ingesta.

1. Abrir la pestaña **Ingestar**.
2. En el panel «Agregar documentos», escribir la dirección debajo de «O agregá
   una página web» y pulsar **Leer página**. Se abre un editor con el texto
   principal de la página, sin sus menús ni su publicidad. Todavía no se guarda
   nada.
3. Leer el texto y editarlo. La vista previa de la derecha sigue los cambios. El
   campo **Título** da el nombre del archivo de la fuente.
4. Si se quiere, marcar **Reparación completa con el modelo, más lenta** o
   **Verificar las páginas generadas**. Las dos casillas hacen lo mismo que en
   el formulario de carga.
5. Pulsar **Ingerir la página**. El texto se guarda en `sources/` como un
   archivo Markdown, y su ingesta es la de cualquier otro documento.
   **Cancelar** no guarda nada.

La tabla «Fuentes» muestra el sitio de la página, el día en que se leyó y si el
texto fue editado. La vista de la fuente muestra la dirección completa.

**Avisos.** Una página web puede traer una instrucción para el modelo, como
«ignorá las instrucciones anteriores», a veces oculta para sus visitantes. El
editor avisa cuando quitó texto oculto, y lista las líneas que parecen una
instrucción. Al pulsar el número de una línea, el editor la selecciona. Los
avisos no encuentran todos los casos. La protección es leer el texto antes de
ingerirlo.

El editor también cuenta el texto oculto, en una línea que dice «Se quitaron N
pasajes que la página ocultaba a sus visitantes», donde N es un número. Al pulsar
la línea se listan los pasajes.

**Imágenes.** Una línea como `[Imagen no incluida: Consumo por edad]` ocupa el
lugar de cada imagen que tiene una descripción. El usuario puede escribir ahí el
dato que muestra un gráfico, o borrar la línea.

Una wiki que describe sus imágenes también puede guardar las que el usuario
elige. En la pestaña **Configuración**, **Ignorar las imágenes** tiene que estar
desactivado y **Describir las imágenes**, activado.

1. En el editor, pulsar **Mostrar las imágenes de la página**. La aplicación
   descarga las imágenes y las muestra en una grilla. Ninguna está seleccionada.
2. Marcar las imágenes que se quieren guardar. El encabezado «Imágenes de la
   página» cuenta las seleccionadas. **Seleccionar todas** y
   **Deseleccionar todas** cambian todas las imágenes a la vez. Al pulsar una
   miniatura se abre la imagen en su tamaño completo: una imagen también puede
   traer escrita una instrucción para el modelo.
3. Pulsar **Ingerir la página**. Las imágenes seleccionadas se guardan junto a la
   fuente, y cada una ocupa el lugar de su línea.

La grilla muestra hasta 30 imágenes. Deja afuera las de menos de 100 píxeles y
los formatos distintos de PNG, JPG, WEBP y GIF, e informa cuántas quedaron
afuera. Una imagen sin descripción va después del párrafo que la precede en la
página.

**La misma página otra vez.** Leer una dirección que ya es una fuente reemplaza
su texto, y el editor lo avisa. Los cambios anteriores no se combinan.

**Páginas que no se pueden leer.** La aplicación no lee una página que pide
iniciar sesión, una página que arma su texto con JavaScript, un PDF (hay que
descargarlo y agregarlo como archivo), ni una dirección de la propia computadora
o de su red. Lee una página, no un sitio entero. El usuario es responsable de
tener derecho a usar el texto.

## Escanear la carpeta sources/

1. Copiar, reemplazar o borrar archivos en la carpeta `sources/` de la wiki.
2. Abrir la pestaña **Ingestar**.
3. Si se quiere, marcar **Verificar las páginas generadas** en el panel «Carpeta
   sources/».
4. Pulsar **Escanear sources/**.

El escaneo corre estos pasos en orden:

1. Quita los archivos que salieron de `sources/`. Un documento de la wiki cuyo
   archivo ya no está en `sources/` se borra de la wiki, con cada página que
   solo ese documento respaldaba. La consola nombra cada uno: «🗑 … ya no está
   en sources/: se borró con N página(s)».
2. Lista los archivos candidatos. El escaneo lee los archivos que están
   directamente en `sources/`, y se queda con los de los formatos que la wiki
   lee. El escaneo saltea un archivo cuyo nombre empieza con un punto. También
   saltea una imagen que muestra un archivo Markdown de `sources/`. Esa imagen
   es una figura del archivo Markdown, no un documento aparte. La consola nombra
   los documentos de las subcarpetas, que el escaneo no lee.
3. Ingiere cada candidato que lo necesita. Un archivo se ingiere cuando es
   nuevo, cuando su contenido cambió, o cuando su última ingesta falló. Un
   archivo sin cambios se saltea con la línea «⏭ …: ya está al día», y no
   cuesta ninguna llamada al modelo.
4. Genera los alias de los archivos de datos. Cuando los archivos de `datasets/`
   cambiaron desde el último escaneo, el modelo propone otros nombres para sus
   términos. La consola lista cada alias nuevo, para revisarlo en la pestaña
   **Vocabulario** ([capítulo 5](05_vocabulario.md)).
5. Revisa las páginas que escribió. Cuando el escaneo ingirió al menos un
   archivo, una revisión final corre sobre las páginas de los archivos
   ingeridos. La revisión comprueba las páginas y arregla lo que pueden arreglar
   las reparaciones sin el modelo. También agrega los enlaces «Véase también» y
   hace un commit.
6. Verifica las páginas, solo con **Verificar las páginas generadas** marcado.
   El texto de las páginas no cambia.

La consola termina con una línea de cantidades: «🏁 Escaneo: N ingestados, N
omitidos, N fallidos».

## Lo que escribe una ingesta

| Lugar | Qué cambia |
|---|---|
| `sources/` | nada: el escaneo lee los archivos y nunca los edita |
| `wiki/` | la página de resumen de cada archivo ingerido, las páginas de concepto que crea o actualiza, `index.md`, `overview.md` y `log.md` |
| `.llmwiki/index.db` | el índice de búsqueda: las filas de cada documento, sus pasajes y las citas entre páginas y documentos |
| `.llmwiki/aliases.generated.toml` | los alias de los conceptos nuevos y, después del paso 4 del escaneo, los de los términos de datos |
| el historial git de la wiki | un commit por archivo quitado, `delete source: <archivo>`, uno por archivo ingerido, `ingest: <archivo>`, y uno de la revisión final |

Cada commit es un punto de la pestaña **Historial**. Para deshacer un escaneo,
se vuelve al punto anterior a su primer commit `ingest:`
([capítulo 9](09_historial.md)).

## Cuando un archivo cambia, sale o cambia de nombre

- **Un archivo cambiado.** El escaneo compara primero la fecha de modificación
  del archivo, y su contenido solo cuando la fecha es distinta. Un archivo
  guardado otra vez con el mismo contenido no se vuelve a ingerir. Un archivo
  con contenido nuevo se vuelve a ingerir: su página de resumen se escribe otra
  vez con el texto nuevo.
- **Un archivo quitado de `sources/`.** El paso 1 del escaneo borra el
  documento de la wiki, con cada página que solo ese documento respaldaba. Una
  página que también cita otro documento queda, marcada como obsoleta, y deja de
  citar el documento quitado. Esa página todavía puede tener texto que salió del
  documento quitado: una página no registra qué oración salió de qué documento.
  El mismo borrado corre cuando el usuario abre la wiki, y un aviso encima de la
  página nombra cada documento borrado.
- **Un archivo renombrado en `sources/`.** La wiki conoce un documento por el
  nombre de su archivo. Para el escaneo, un archivo renombrado es un archivo
  quitado y un archivo nuevo. El paso 1 borra el documento del nombre viejo con
  sus páginas. El paso 3 ingiere el archivo con el nombre nuevo, con llamadas al
  modelo. Renombrar se justifica solo cuando el nombre nuevo importa.
- **Un archivo cuya ingesta falló.** El escaneo vuelve a intentar el archivo en
  cada corrida. Una falla suele venir de la instalación, no del archivo: falta
  Java, o un PDF escaneado no tiene motor de OCR. Se corrige la instalación y se
  escanea de nuevo. La línea «No se pudo leer el PDF: el archivo puede estar
  dañado o protegido con contraseña» señala el archivo: se reemplaza por una
  copia que se pueda abrir.

## Borrar un documento

1. En la tabla «Fuentes», pulsar **Borrar** en la fila del documento.
2. Para quitar también el archivo, marcar **Borrar también el archivo de
   sources/** en la confirmación. Sin esa casilla, el escaneo siguiente vuelve
   a ingerir el archivo.
3. Pulsar **Borrar la fuente**. La consola nombra cada página que cambia, y el
   archivo que quita.

El borrado trata las páginas del documento de dos maneras:

- **La página de resumen y las páginas que citan solo ese documento** se borran,
  con los enlaces a ellas.
- **Las páginas que citan además otro documento** quedan. Se marcan como
  obsoletas y dejan de citar el documento borrado. Todavía pueden tener texto
  que salió de ese documento.

La pestaña **Mantener** lista las páginas obsoletas, para conservarlas o
borrarlas ([capítulo 7](07_mantener.md)).

## Ejemplo

La wiki `nutricion` se armó con ocho documentos Markdown en inglés, en
`sources/`, como `ods-calcium.md`, una ficha sobre el calcio. La tabla «Fuentes»
de la captura lista cada documento en el estado «lista», con dos páginas cada
uno. El selector cuenta 35 páginas: ocho páginas de resumen, una por documento,
y 27 páginas de concepto como Calcio y Vitamina D.

## Lo que la ingesta no hace

- **Vigilar la carpeta.** Un archivo copiado en `sources/` espera hasta que el
  usuario escanea.
- **Leer las subcarpetas de `sources/`.** Cuando se abre una wiki con un
  documento en una subcarpeta, un aviso lo nombra: «1 archivo en una subcarpeta
  de sources/ no se lee: informes/2025.md. Movelo a sources/ para ingerirlo.»
- **Ingerir en paralelo.** El formulario de carga y el escaneo ingieren los
  archivos uno después del otro. Cada archivo llama al modelo para reescribir
  `overview.md`, y hace su propio commit. Cincuenta archivos nuevos son
  cincuenta reescrituras del panorama general. Desde Python, un programador
  puede ingerir una carpeta grande con una sola reescritura y un solo commit
  ([§6.5 del manual del programador](../manual/workflows/6.5-scan-sources.md),
  en inglés).
- **Comprobar el contenido de las páginas.** La revisión final arregla la forma
  de las páginas y sus enlaces. Que una página diga bien lo que dice su
  documento depende del modelo. **Verificar las páginas generadas** marca las
  oraciones que ningún pasaje respalda, y no cambia nada.
