# Manual del usuario

Este manual dice qué hace un usuario en cada pestaña de la interfaz web, paso a
paso. Está escrito para la persona que lee una wiki, le hace preguntas y le
agrega documentos. No nombra ninguna ruta, plantilla ni función del código. El
[manual del programador](../manual/programmer_manual.md), en inglés, describe
las mismas pantallas para la persona que cambia el código. El manual del
usuario también está [en inglés](../user_manual/README.md).

La aplicación también muestra estos capítulos. **Ayuda**, en el encabezado, abre
en otra pestaña del navegador el capítulo sobre la pantalla actual.

Las capturas muestran la interfaz en castellano y la wiki de ejemplo
`nutricion`, que viene con la aplicación, ya ingerida.

| Capítulo | Qué hace el usuario |
|---|---|
| [1. Primeros pasos](01_primeros_pasos.md) | Instala la aplicación, elige una wiki, encuentra las pestañas, busca en las páginas |
| [2. Hacer preguntas](02_hacer_preguntas.md) | Hace una pregunta a la wiki, lee las citas y las marcas, guarda una respuesta como página |
| [3. Agregar documentos](03_agregar_documentos.md) | Sube un documento, o escanea la carpeta `sources/` |
| [4. Tablas de datos](04_tablas_de_datos.md) | Guarda cifras en tablas y pide una |
| [5. Vocabulario y alias](05_vocabulario.md) | Enseña a la wiki otros nombres de una misma cosa |
| [6. Paquetes de dominio](06_paquetes_de_dominio.md) | Habilita las herramientas de cálculo de un dominio |
| [7. Mantener la wiki](07_mantener.md) | Revisa, repara y reconstruye la wiki |
| [8. Relaciones](08_relaciones.md) | Ve qué páginas citan qué documentos |
| [9. Historial](09_historial.md) | Vuelve a un punto anterior de la wiki |
| [10. Configuración](10_configuracion.md) | Elige los modelos y ajusta la wiki |
| [11. Trazas](11_trazas.md) | Sigue el recorrido de una pregunta por el sistema |

Cada capítulo tiene las mismas cuatro partes: el problema que resuelve la
funcionalidad, los pasos, un ejemplo de la wiki `nutricion`, y lo que la
funcionalidad no hace.

Las capturas salen de `scripts/capture_user_manual.py --lang es`. El script
corre la aplicación sobre copias de las wikis de ejemplo y reemplaza cada
imagen. Un cambio de la interfaz necesita una sola corrida del script.
