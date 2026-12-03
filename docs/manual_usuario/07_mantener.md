# 7. Mantener la wiki

Un usuario borra un documento desde la pestaña **Ingestar**. Tres páginas de
concepto citaban ese documento y también citan otros, así que las tres páginas
quedan, marcadas como obsoletas. Un mes después, un enlace de otra página apunta
a una página que ya no existe. Nada en la pestaña **Leer** muestra ninguno de
los dos problemas. La pestaña **Mantener** encuentra esos problemas y los
repara, página por página o para la wiki entera.

![La pestaña Mantener de la wiki nutricion: la línea de configuración con el
modelo, el servidor, Java, LibreOffice, OCR y «Verificador NLI Instalado», los
paneles «Páginas de resumen», «Verificar páginas», «Lint y reparación»,
«Páginas obsoletas · 0» e «Índice de la wiki», y la consola
«Progreso».](imagenes/07_1-mantener.png)

## La línea de configuración

La línea de arriba muestra lo que usa la wiki:

- **Modelo** y **Servidor**: el modelo y la dirección de su servicio.
- **Java** y **LibreOffice**: los programas que leen los PDF y los archivos de
  oficina.
- **OCR**: el motor que lee los PDF escaneados.
- **Verificador NLI**: el verificador local de oraciones.

Un programa que falta explica por qué puede fallar una ingesta
([capítulo 3](03_agregar_documentos.md)).

El verificador local es un modelo que corre en la computadora y comprueba si un
pasaje respalda una oración. Cuando la línea dice «No está instalado», **Instalar
el verificador** lo descarga, unos 550 MB, después de una confirmación. Los
botones que verifican se habilitan en la próxima carga de cada pantalla, sin
reiniciar.

## Los paneles

Cada panel hace una tarea. Cada botón que borra o reescribe pide primero una
confirmación, y en una wiki corre una sola operación por vez. La consola
«Progreso» muestra cada paso.

| Panel | Botón | Qué hace | Llama al modelo |
|---|---|---|---|
| Páginas de resumen | **Regenerar las páginas de resumen** | escribe de nuevo la página de resumen de cada documento, con el texto ya extraído. Las páginas de concepto no cambian | sí |
| Verificar páginas | **Verificar todas las páginas** | comprueba cada oración de cada página contra el texto de sus documentos. El texto de las páginas no cambia | no: solo el verificador local |
| Lint y reparación | **Revisar y reparar la wiki** | revisa todas las páginas de la wiki y repara los problemas que encuentra, como un enlace a una página que no existe | sí |
| Páginas obsoletas | **Borrar N páginas obsoletas** | borra las páginas marcadas como obsoletas | no |
| Índice de la wiki | **Reconstruir el índice** | reconstruye el índice de búsqueda con `sources/` y `wiki/`. El índice anterior se guarda como copia | no |

Una página obsoleta es una página que cita un documento borrado y que no se
volvió a escribir después. La página todavía puede apoyarse en sus otros
documentos. Su texto también puede tener todavía oraciones del documento
borrado.

## Revisar y reparar la wiki entera

1. Abrir la pestaña **Mantener**.
2. Pulsar **Revisar y reparar la wiki**, y seguir la consola.
3. Cuando el panel muestra páginas obsoletas, leerlas en la pestaña **Leer**.
   Después pulsar **Borrar N páginas obsoletas**, o editar cada página para
   conservarla.
4. Para marcar las oraciones que ningún documento respalda, pulsar **Verificar
   todas las páginas**. Una página verificada muestra sus marcas en la pestaña
   **Leer**.

Cada operación que cambia páginas hace un commit, que es un punto de la pestaña
**Historial** ([capítulo 9](09_historial.md)).

## Trabajar sobre una página

La barra de una página en la pestaña **Leer** actúa solo sobre esa página:

- **Editar** abre el editor: el Markdown a la izquierda, una vista previa a la
  derecha, y los temas de la página. **Guardar** escribe la página como un
  commit.
- **Verificar** comprueba cada oración de la página contra sus documentos.
- **Borrar** borra la página después de una confirmación. Los enlaces a la
  página se quitan, y la página queda en el historial. Las páginas `index`,
  `overview` y `log` no se pueden borrar.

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
  qué oración salió de qué documento. El usuario edita la página, o la borra.
- **Cambiar `sources/`.** Ningún botón de esta pestaña edita ni borra un archivo
  de documento.
