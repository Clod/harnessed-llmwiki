# 11. Trazas

Un usuario pregunta «¿Qué es el hierro hemo?» y recibe una respuesta que cita
`wiki/concepts/hierro.md`. El usuario quiere saber por qué la wiki eligió esa
página, qué otras páginas recibió el modelo, y si el código cambió el texto del
modelo. La respuesta sola no lo dice. La aplicación registra el recorrido de
cada pregunta por el sistema. Cada paso es un nodo con un nombre, como
`Q_SEARCH_WIKI` para la búsqueda de las páginas, y cada nodo registra lo que
decidió. Dos lugares muestran ese recorrido: la página de auditoría de una
conversación, en el navegador, y la traza, un archivo para una mirada más de
cerca.

## La página de auditoría de una conversación

Tres botones están debajo de la última respuesta, encima del campo de la
pregunta. Cada botón abre la página de auditoría de la conversación en una
pestaña nueva, en su propia sección:

- **Criterio**: el recorrido de la pregunta, nodo por nodo, con lo que decidió
  cada nodo, y los tokens del turno.
- **Fuentes (N)**: los pasajes que la wiki le pasó al modelo, N pasajes.
- **Respuesta**: el texto del modelo, cuando el código lo reemplazó. Cuando la
  respuesta mostrada tiene ese texto, la sección dice «El código no modificó la
  respuesta del modelo».

![La página de auditoría de una conversación de la wiki nutricion: el resumen de
la conversación con la pregunta «¿Qué es el hierro hemo?» y la respuesta
mostrada, la sección Criterio del turno 1 con su recorrido de nodos, y a la
derecha el diagrama del workflow de entrada con cada nodo del
recorrido.](imagenes/11_1-auditoria.png)

1. Hacer una pregunta en la pestaña **Leer**.
2. Pulsar **Criterio**, **Fuentes (N)** o **Respuesta**.
3. En la pestaña nueva, leer el resumen de la conversación, y después la sección
   de cada respuesta. **Mostrar en el diagrama** marca el recorrido de la
   respuesta en el diagrama de la derecha.

La página de auditoría no necesita ningún ajuste: la aplicación registra el
recorrido de cada respuesta. La aplicación guarda en memoria las conversaciones
de la pestaña **Leer**. La página de auditoría de una de ellas dura hasta que la
aplicación se detiene.

## La auditoría de una conversación registrada

Un empleado reclama por una respuesta que el chatbot de su empresa le dio hace un
mes. Esa conversación no pasó por la pestaña **Leer**: la guardó el registro de
la [API de respuestas](../servidor_api.md). Su página de auditoría se abre desde
la pestaña **Historial**:

1. Abrir la pestaña **Historial**.
2. En la sección **Conversaciones de la API**, pulsar la primera pregunta de la
   conversación ([capítulo 9](09_historial.md#conversaciones-de-la-api)).
3. Leer el resumen, y después la sección de cada respuesta.

La página tiene las mismas secciones que la de una conversación del chat, y
agrega estos datos:

- **El código de usuario y la fecha de inicio**, al principio de la página. «sin
  código» indica que el chatbot no envió ninguno.
- **Registro**, en cada respuesta: la fecha, el modelo, la versión de llmwiki y el
  punto de la wiki de ese momento. Muestra también la causa de la negativa, las
  fuentes enviadas y las cifras sin respaldo, cuando la respuesta las tiene.
- **Respuesta que recibió el chatbot.** Es el texto que envió la API.
- **Respuesta del chat, antes de adaptarla para el chatbot.** Aparece cuando los
  dos textos difieren. La API quita del suyo los nombres de los archivos de la
  wiki, por ejemplo.

Parte de la página es del día de la respuesta, y parte es actual:

- La lista de temas y los textos que recibió el modelo son los de ese día.
- Una página que ya no existe en la wiki aparece sin enlace.
- Los diagramas son los de la versión instalada de llmwiki.

Un aviso reemplaza las secciones de una respuesta cuyos datos no se pueden leer, o
que tiene un formato que esta versión no conoce. La respuesta no se borra.

Abrir esta página no cambia la conversación de la pestaña **Leer**. **Volver a
Historial** regresa a la lista. La página dura mientras el registro conserve la
conversación ([capítulo 10](10_configuracion.md)).

## La traza

La traza registra más que la página de auditoría. Agrega la duración de cada
paso, el prompt entero que recibió el modelo, las herramientas que se le
ofrecieron y los tokens de cada llamada. La traza está apagada por defecto.

1. Detener la aplicación.
2. Iniciarla de nuevo con la variable `WIKI_TRACE=1`. Por ejemplo, en macOS y
   Linux: `WIKI_TRACE=1 bash open_web.sh`.
3. Hacer la pregunta.
4. Mostrar la traza en una terminal, en la carpeta de la aplicación:
   `uv run python scripts/render_trace.py <carpeta de la wiki>`.

La traza de cada wiki se escribe en `.llmwiki/traces/spans.jsonl`, dentro de la
carpeta de la wiki, una línea por paso. Cada pregunta agrega sus líneas al mismo
archivo. Los prompts y las respuestas del modelo van a archivos aparte en
`.llmwiki/traces/payloads/`.

`render_trace.py` imprime un bloque por pregunta y una línea por nodo, con
sangría debajo de su nodo padre. `--conversation <id>` deja una sola
conversación, y `--show prompts,responses` imprime los prompts y las respuestas
dentro del bloque.

## Ejemplo

La pregunta «¿Qué es el hierro hemo?», en el modo de recuperación previa sobre
una copia de la wiki `nutricion`, escribió 45 líneas en `spans.jsonl`. Una
parte de la salida de `render_trace.py`:

```text
  Q_IN_BLACKLIST (0.0ms) llmwiki.answer=False
  Q_IN_ROSTER (0.0ms) llmwiki.answer=True llmwiki.roster_size=215 llmwiki.aliases=174 llmwiki.matched=['Hierro']
  Q_SEARCH_WIKI (20.4ms) llmwiki.fts_query="hierro" OR "hemo" llmwiki.pages=['/wiki/concepts/hierro.md', '/wiki/concepts/hemocromatosis.md', '/wiki/summaries/ods-iron.md', '/wiki/concepts/suplementos-de-hierro.md', '/wiki/concepts/calcio.md', '/wiki/concepts/anemia-ferropenica.md'] llmwiki.summaries=[] llmwiki.named=['/wiki/concepts/hierro.md'] llmwiki.topical=[]
  Q_PAGE_FOUND (0.0ms) llmwiki.answer=True llmwiki.wiki_fragments=6
  Q_AGENT_PAGES (3297.0ms) llmwiki.tier=curado llmwiki.context_chars=7565 llmwiki.prompt.bytes=8111 …
  C_FIGURES (0.0ms) llmwiki.figures_checked=0 llmwiki.figures_unsupported=0 llmwiki.figures_rounded=0 llmwiki.note_added=False
```

Leídas de arriba abajo, las líneas responden las preguntas del usuario:

- **Por qué esa página.** `Q_IN_ROSTER` encontró el nombre «Hierro» en la
  pregunta. `Q_SEARCH_WIKI` buscó en las páginas «hierro» o «hemo», y encontró
  seis páginas. La wiki no tiene una página del hierro hemo: la única página
  nombrada en la pregunta es Hierro (`llmwiki.named`).
- **Qué recibió el modelo.** `Q_AGENT_PAGES` le pasó las seis páginas al modelo,
  7.565 caracteres, y la llamada tardó unos tres segundos.
- **Qué comprobó el código.** `C_FIGURES` no encontró ninguna cifra para
  comprobar en la respuesta.

En el modo de recuperación previa, el recorrido tiene además dos nodos, de los
números de cita ([capítulo 2](02_hacer_preguntas.md#leer-la-respuesta)):

- **`Q_READ_MARKS`** quita de la respuesta los números de fragmento que escribió
  el modelo, y asigna cada número a su oración.
- **`Q_CHECK_MARKS`** registra cuántas oraciones tienen cita válida, cita dudosa
  o ninguna cita. Una negativa no llega a este nodo.

La salida del ejemplo es anterior a estos dos nodos, y no los muestra.

## El nodo de traza de una herramienta

En la pestaña **Herramientas**, cada herramienta muestra un nombre de nodo al
lado de su propio nombre, como `K_MEAL_TOTALS` al lado de `meal_totals`
([capítulo 6](06_paquetes_de_dominio.md)). Una llamada a esa herramienta aparece
en el recorrido y en la traza con ese nombre de nodo. Los nombres de los nodos
del chat están en [`docs/query_nodes.md`](../query_nodes.md), en inglés.

## Lo que la traza no hace

- **Repetir una pregunta.** La traza es un registro para leer. No puede correr
  una pregunta otra vez con las mismas respuestas del modelo.
- **Conservar la página de auditoría.** Una conversación que ni la aplicación ni
  el registro tienen ya no tiene página de auditoría. La traza queda en su archivo.
- **Trazar cada operación.** La traza cubre las preguntas y las ingestas. Lint y
  reparación no se trazan.
- **Quedar chica.** La traza guarda los prompts y las respuestas enteros, y
  crece con cada pregunta hasta que se borra el archivo.
- **Entrar en el historial.** El git de la wiki ignora la carpeta `.llmwiki/`,
  así que volver a un punto no cambia la traza.
