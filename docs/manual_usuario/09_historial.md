# 9. Historial

Un usuario escanea `sources/` después de copiar ahí una carpeta equivocada. El
escaneo escribe veinte páginas con documentos que no pertenecen a la wiki, y
cambia el panorama general. Borrar cada página a mano llevaría una tarde, y el
panorama general anterior quedaría perdido. La wiki guarda un historial git:
cada ingesta, edición, borrado y reparación es un punto. La pestaña
**Historial** vuelve al punto anterior al escaneo en una sola operación.

![La pestaña Historial de la wiki nutricion: dos puntos, «edit:
concepts/hierro», marcado «actual», y «edit: concepts/calcio», con el botón
«Volver a este punto»; cada punto muestra su fecha, su identificador corto, su
cantidad de páginas y «copia del índice».](imagenes/09_1-historial.png)

## Qué muestra un punto

Cada fila es un punto, el más nuevo primero:

- **La fecha y el mensaje** del commit, como `ingest: ods-iron.md` o
  `edit: concepts/hierro`.
- **El identificador corto** del commit.
- **Las páginas que cambió.** Un clic en la cantidad las lista.
- **«copia del índice» o «sin copia».** Un punto con una copia del índice de
  búsqueda vuelve con esa copia. Un punto sin copia vuelve con un índice
  reconstruido a partir de los archivos.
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
y los alias generados. Volver nunca cambia `sources/`. La confirmación nombra
cada documento que citan las páginas del punto y que ya no está en `sources/`.
La próxima apertura de la wiki vuelve a borrar esos documentos de la wiki, con
las páginas que solo ellos respaldaban
([capítulo 3](03_agregar_documentos.md)).

## El historial de una página

**Historial**, en la barra de una página de la pestaña **Leer**, lista los
puntos que cambiaron esa página. Cada punto muestra la página tal como estaba en
ese punto, y la compara con el texto actual.

## Ejemplo

La captura sale de una copia de la wiki `nutricion` en la que se editaron dos
páginas: primero Calcio, después Hierro. La copia empezó sin historial, así que
el primer punto, «edit: concepts/calcio», tiene sus 38 páginas: las 35 de la
wiki más `index`, `overview` y `log`. **Volver a este punto** en esa fila
desharía la edición de la página Hierro y conservaría la edición de la página
Calcio.

## Lo que el historial no hace

- **Listar cada cambio de configuración.** La pestaña lista solo los puntos que
  cambian una página de `wiki/`. Un cambio hecho en la pestaña
  **Configuración**, **Vocabulario** o **Herramientas** es un commit propio, y
  una vuelta lo restaura. Ese commit no aparece como punto.
- **Guardar un historial sin git.** Con `WIKI_AUTOCOMMIT=0`, o sin git, la wiki
  no hace commits y la pestaña no tiene puntos.
- **Restaurar un archivo de documento.** Un documento borrado de `sources/`
  sigue borrado.
