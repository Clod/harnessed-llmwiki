# 9. Historial

Un usuario escanea `sources/` después de copiar ahí una carpeta equivocada. El
escaneo escribe veinte páginas con documentos que no pertenecen a la wiki, y
cambia el panorama general. Borrar cada página a mano llevaría una tarde, y el
panorama general anterior quedaría perdido. La wiki guarda un historial git:
cada ingesta, edición, borrado y reparación es un punto. La pestaña
**Historial** vuelve al punto anterior al escaneo en una sola operación.

![La pestaña Historial de la wiki nutricion: tres puntos, «edit:
concepts/hierro», marcado «actual», «edit: concepts/calcio» y «start of history:
the wiki before its first change», los dos últimos con el botón «Volver a este
punto». Cada punto muestra su fecha, su identificador corto, su cantidad de
páginas y «copia del índice».](imagenes/09_1-historial.png)

La primera vez que se abre una wiki sin historial, la aplicación registra su
estado como el punto «start of history: the wiki before its first change»
(principio del historial: la wiki antes de su primer cambio). Así también se
puede deshacer el primer cambio de la wiki.

## Qué muestra un punto

Cada fila es un punto, el más nuevo primero:

- **La fecha y el mensaje** del commit, como `ingest: ods-iron.md` o
  `edit: concepts/hierro`.
- **El identificador corto** del commit.
- **Lo que cambió.** Un clic en la cantidad lista las páginas, y los archivos de
  configuración o de datos. Un punto que no cambió ninguna página muestra una
  cantidad de archivos.
- **«copia del índice» o «sin copia».** Un punto con una copia del índice de
  búsqueda vuelve con esa copia. Un punto sin copia vuelve con un índice
  reconstruido a partir de los archivos. La reconstrucción necesita Java para un
  PDF o un archivo de oficina, y también LibreOffice para un archivo de oficina.
  La wiki guarda las copias de los cinco puntos más nuevos. La variable
  `WIKI_SNAPSHOT_KEEP` cambia esa cantidad, y 0 no guarda ninguna.
- **«actual»** marca el punto más nuevo.

## Volver a un punto

1. Abrir la pestaña **Historial**.
2. Buscar el punto al que se vuelve: el punto anterior al cambio que se deshace.
3. Pulsar **Volver a este punto**. Una confirmación dice qué cambia y cómo vuelve
   el índice.
4. Confirmar. La consola «Progreso» muestra cada paso.

Volver es un punto nuevo: el historial no se reescribe, y los puntos posteriores
siguen en la lista. Una vuelta también se deshace, volviendo al punto anterior a
ella.

La confirmación rechaza la vuelta cuando una página de `wiki/` o el archivo
`wiki_config.toml` tiene cambios que todavía no están en ningún punto.

## Qué cubre un punto

Un punto restaura las páginas de `wiki/`, el archivo `wiki_config.toml` (las
listas del vocabulario y la configuración), las tablas de datos de `datasets/`,
y los alias generados. Una sección de `wiki_config.toml` no vuelve atrás:
`[conversations]`, la configuración del registro de conversaciones de la API de
respuestas, queda como está. Volver nunca cambia `sources/`. La confirmación nombra
cada documento que citan las páginas del punto y que ya no está en `sources/`.
La próxima apertura de la wiki vuelve a borrar esos documentos de la wiki, con
las páginas que solo ellos respaldaban
([capítulo 3](03_agregar_documentos.md)).

## El historial de una página

**Historial**, en la barra de una página de la pestaña **Leer**, lista los
puntos que cambiaron esa página. **Ver esta versión** abre la página tal como
estaba en ese punto, solo para leer. Ahí, **Comparar con la versión actual**
muestra las líneas que cambiaron desde entonces.

## Ejemplo

La captura sale de una copia de la wiki `nutricion` en la que se editaron dos
páginas: primero Calcio, después Hierro. La copia no tenía historial, así que su
primer punto, «start of history», tiene sus 38 páginas: las 35 de la wiki más
`index`, `overview` y `log`. **Volver a este punto** en la fila «edit:
concepts/calcio» desharía la edición de la página Hierro y conservaría la
edición de la página Calcio. El mismo botón en la fila «start of history»
desharía las dos ediciones.

## Conversaciones de la API

Un empleado recibe del chatbot de su empresa una respuesta sobre su licencia, y un mes después
reclama. La sección **Conversaciones de la API**, al final de la pestaña, muestra qué respondió
el chatbot y con qué textos. Tiene solo las preguntas de la [API de
respuestas](../servidor_api.md): las conversaciones de la pestaña **Leer** no se registran.

La sección aparece cuando el registro está activo ([capítulo 10](10_configuracion.md)) o tiene
conversaciones. Con el registro apagado y sin conversaciones, la pestaña no la muestra. También
aparece cuando un valor de `[conversations]` no es válido: un aviso dice que la API de respuestas
no va a arrancar, y por qué.

- **La lista.** Una fila por conversación, la más reciente primero: la fecha del último mensaje,
  el código de usuario, la primera pregunta, y las cantidades de respuestas, de negativas y de
  cifras sin respaldo. «sin código» indica que el chatbot no envió ninguno. La lista tiene 50
  conversaciones por página: **Anterior** y **Siguiente** cambian de página.
- **Filtros.** **Código de usuario** es el código exacto. **Texto** busca en las preguntas y en
  las respuestas, sin distinguir mayúsculas. **Desde** y **Hasta** incluyen los dos días. El texto
  y las fechas se aplican a una misma pregunta con su respuesta. Pulsar **Filtrar**. **Quitar los
  filtros** vuelve a la lista completa.
- **La auditoría.** Pulsar una pregunta abre la auditoría de esa conversación, con los datos del
  registro ([capítulo 11](11_trazas.md#la-auditoría-de-una-conversación-registrada)).
- **Borrar.** **Borrar** en una fila borra una conversación. Con un código de usuario filtrado,
  **Borrar todas las conversaciones de este código** borra todas las de ese código. Las dos
  acciones piden una confirmación, y ninguna se puede deshacer.
- **Descargar.** **Descargar CSV** entrega una fila por respuesta, para una planilla. Una celda
  que la planilla ejecutaría como fórmula empieza con un apóstrofo. **Descargar JSON Lines**
  entrega el registro completo. Las dos descargas respetan los filtros.

Quien llega a la interfaz web puede leer y borrar el registro: la interfaz no tiene inicio de
sesión. Volver a un punto de la wiki no cambia las conversaciones ni la
configuración del registro.

## Lo que el historial no hace

- **Guardar un historial sin git.** Con `WIKI_AUTOCOMMIT=0`, o sin git, la wiki
  no hace commits y sus cambios no se pueden deshacer. La pestaña no tiene
  puntos, y dice cuál de las dos es la razón. Después de instalar git, reiniciar
  la aplicación.
- **Restaurar un archivo de documento.** Un documento borrado de `sources/`
  sigue borrado.
