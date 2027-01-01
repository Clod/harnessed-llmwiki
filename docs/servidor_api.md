# API de respuestas: conectar un chatbot a una wiki

*[English version](api_server.md)*

Una empresa tiene un chatbot y quiere que responda con el contenido de una wiki. La interfaz
web entrega la respuesta comprobada como HTML para su propia pantalla, así que el chatbot no
puede pedirla. Con este servidor, el chatbot envía una pregunta por HTTP y recibe la respuesta
como JSON, con sus fuentes.

La respuesta es la del modo de chat **Recuperación previa**: el código busca en la wiki antes
de que el modelo responda, y puede rechazar la pregunta.

- **Un proceso aparte.** El servidor tiene dos rutas y ninguna de la interfaz web. La interfaz
  web no tiene inicio de sesión, y publicar su puerto expondría la edición de la wiki.
- **La clave es obligatoria**, también en la propia máquina.
- **Una wiki por servidor.** Una segunda wiki necesita un segundo servidor en otro puerto.
- **Ninguna ruta escribe páginas, fuentes ni datasets.**

> **La conexión no está cifrada.** El servidor habla HTTP. Para llegar a él desde otra
> máquina, poné delante un proxy con HTTPS, o usá una red privada, como una VPN.

## Configuración

Necesitás LLM Wiki instalada, una wiki con al menos un documento ingerido, y el modelo del
chat (`LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`, en `.env` o en el entorno).

```bash
export LLMWIKI_API_KEY=$(openssl rand -hex 32)
echo $LLMWIKI_API_KEY
uv run --group web python scripts/api_server.py --wiki /ruta/a/mi-wiki
```

El servidor sigue activo hasta que presionás Ctrl+C.

| Ajuste | Qué hace | Valor por defecto |
| --- | --- | --- |
| `--wiki` | La carpeta de la wiki | Obligatorio |
| `--host` | La dirección donde el servidor recibe conexiones | `127.0.0.1`, solo esta máquina |
| `--port` | El puerto | `8767` |
| `--log-level` | `DEBUG`, `INFO`, `WARNING` o `ERROR` | `INFO` |
| `LLMWIKI_API_KEY` | La clave que lleva cada pedido | Obligatoria: sin ella el servidor no arranca |
| `LLMWIKI_API_RATE` | Preguntas aceptadas por minuto, un entero mayor que 0 | `60` |

`LLMWIKI_API_KEY` y `LLMWIKI_API_RATE` se leen del entorno del proceso, y no de `.env`.

## Hacer una pregunta

```bash
curl http://127.0.0.1:8767/v1/answers \
  -H "Authorization: Bearer $LLMWIKI_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"question": "¿Qué es un plazo fijo?"}'
```

Un ejemplo de la respuesta:

```json
{
  "conversation_id": "3f1c9a0e5b7d4c2a9e8f6d5c4b3a2910",
  "answer": "Un plazo fijo es …",
  "refusal": null,
  "sources": {"determined": true, "pages": [{"id": "concepts/plazo-fijo", "title": "Plazo fijo"}]},
  "unsupported_figures": [],
  "tokens": {"input": 2140, "output": 96}
}
```

Para una repregunta, enviá el `conversation_id` de la respuesta:

```bash
-d '{"question": "¿Y su riesgo?", "conversation_id": "3f1c9a0e5b7d4c2a9e8f6d5c4b3a2910"}'
```

`GET /v1/health` no pide clave, y responde `{"status": "ok"}` cuando el servidor está activo.
No llama al modelo.

## Qué hace el chatbot con la respuesta

1. Envía a la API la pregunta del usuario, sin cambios.
2. Si `refusal` es `null`, muestra `answer`. No debe reescribir ese texto con otro modelo:
   las comprobaciones no cubren el texto nuevo.
3. Si `refusal` trae una causa, muestra un mensaje propio o `answer`, y puede derivar la consulta
   a una persona.
4. Si `unsupported_figures` trae una cifra, agrega una advertencia o deriva la consulta.
5. Guarda `conversation_id` para la pregunta siguiente del mismo usuario.

## Campos del pedido

| Campo | Tipo | Significado |
| --- | --- | --- |
| `question` | texto | Obligatorio. No puede estar en blanco, y admite hasta 4.000 caracteres |
| `conversation_id` | texto o null | La conversación que continúa. Sin él, el servidor crea una |

Cualquier otro campo se rechaza.

## Campos de la respuesta

| Campo | Significado |
| --- | --- |
| `conversation_id` | La conversación de la respuesta |
| `answer` | El texto para mostrar al usuario, en Markdown, en el idioma de la wiki. No tiene los nombres de los archivos ni los enlaces de la wiki, que sí muestra la interfaz web: las páginas están en `sources`. Conserva las fuentes externas, como `Fuente: bcra.gob.ar`, y las advertencias. El texto de una negativa y el de una advertencia no nombran la wiki, y difieren de los que muestra la interfaz web |
| `refusal` | `null` si es una respuesta. Si es una negativa, `{"cause": …, "suggestions": […]}`: una de las causas de abajo, y los títulos de las páginas que la wiki sugiere, que pueden ser ninguno |
| `sources.determined` | `true`: las páginas son las que nombran las marcas de cita del modelo. `false`: son las páginas que recibió el modelo, y no se sabe cuáles usó la respuesta. En los dos casos, la lista incluye también los archivos de datos de las herramientas que llamó el modelo |
| `sources.pages` | `id` y `title` de cada página. Una página de la wiki tiene su id de página, como `concepts/ejemplo`. Un documento original tiene su nombre de archivo, y un dataset tiene `datasets/<nombre>.md`. Una negativa no tiene páginas |
| `unsupported_figures` | Las cifras del texto del modelo que el código no encontró en ningún pasaje que el modelo leyó en la conversación ni en ninguna pregunta de ella. La respuesta se marca y no se bloquea |
| `tokens` | `input` y `output`, sumados sobre las llamadas al modelo de la pregunta |

| Causa de una negativa | Cuándo |
| --- | --- |
| `blacklist` | La pregunta nombra un término que la wiki prohíbe. No se llama al modelo |
| `not_in_roster` | La pregunta no nombra ningún tema de la wiki |
| `nothing_found` | La pregunta nombra un tema de la wiki, y la búsqueda no encontró texto sobre él |
| `unsupported` | La respuesta hecha con un documento original no compartía suficientes palabras con él |
| `ungrounded` | Una pregunta sobre datos, y ninguna herramienta de datos devolvió un resultado |
| `model` | El modelo dijo que el texto que recibió no tiene la respuesta |

## Errores

Todo error tiene esta forma:

```json
{"error": {"code": "conversation_busy", "message": "That conversation has a question in progress."}}
```

Los mensajes están en inglés. El programa que consulta decide por `code`.

| Estado | `code` | Cuándo |
| --- | --- | --- |
| 401 | `unauthorized` | El pedido no lleva clave, o lleva otra |
| 404 | `conversation_not_found` | El servidor no tiene una conversación con ese id |
| 404 | `not_found` | El servidor no tiene esa ruta |
| 405 | `method_not_allowed` | La ruta no acepta ese método |
| 409 | `conversation_busy` | La conversación tiene una pregunta en curso |
| 422 | `invalid_request` | El cuerpo no es válido. El mensaje no repite la pregunta |
| 429 | `rate_limited` | Se superó el límite de preguntas por minuto. El encabezado `Retry-After` dice cuántos segundos esperar |
| 500 | `internal_error` | El servidor falló por una causa que no es el modelo |
| 502 | `model_error` | La llamada al modelo falló |
| 503 | `model_not_configured` | El servidor no tiene la configuración del modelo |

Un pedido cuyo cuerpo tiene una codificación inválida recibe 400 con `invalid_request`.

## Límites

- **Las conversaciones están en memoria.** Un reinicio las pierde. El servidor guarda 1.000, y
  descarta la que lleva más tiempo sin uso, nunca una con una pregunta en curso.
- **Una pregunta que falla no queda** en su conversación. Cuando el cliente se desconecta antes
  de la respuesta, el servidor cancela la pregunta y no la guarda.
- **Una clave y un límite para todos.** El servidor no tiene usuarios ni permisos por página.
  Quien tiene la clave puede preguntar sobre toda la wiki. Cada pregunta con la clave correcta
  cuenta para el límite, también la que termina en 404, 409 o 422.
- **Sin verificación de oraciones y sin streaming.** La respuesta llega completa.
- **El modelo puede nombrar la wiki o sus herramientas.** La API le pide que responda sin
  nombrarlas (`prompts/client_answer.es.md`): cuando falta un dato, el modelo escribe «No tengo
  información sobre la tasa vigente». Ninguna comprobación verifica que cumpla ese pedido.
- **Una respuesta con cálculos puede traer una tabla** en Markdown.
- **Un cambio en `wiki_config.toml` requiere reiniciar.** Un cambio en `datasets/` se ve en la
  pregunta siguiente, como en la interfaz web. El modo de búsqueda (`[vectors] search`) se lee
  en cada pregunta. Cuando los vectores no se pueden usar, el servidor busca por palabras.

## El registro

El servidor escribe el registro en su salida de error: la ruta, el estado y el tiempo de cada
pedido, y los tokens de cada respuesta. El registro en `INFO` no tiene preguntas, respuestas
ni la clave, con una excepción: cuando una búsqueda en la wiki falla, el aviso de esa búsqueda
cita la pregunta. De una pregunta que falla tiene el tipo del error, y si el error no es del
modelo, también el lugar del código.
`--log-level DEBUG` agrega la traza completa.

Las trazas son un archivo aparte, y están apagadas por defecto. Con `WIKI_TRACE=1` en el
entorno, el servidor escribe cada paso de cada pregunta en `.llmwiki/traces/spans.jsonl`,
dentro de la carpeta de la wiki. Ese archivo guarda el texto de la pregunta y de la respuesta.

> **Privacidad.** El texto de la wiki y la pregunta llegan al proveedor del modelo. Con
> `DEBUG`, el registro puede guardar texto de la wiki y de las preguntas.

## Solución de problemas

`✗ the API needs a key, also on this machine: set LLMWIKI_API_KEY`: definí esa variable en la
terminal que inicia el servidor.

`✗ … is not a wiki: it needs the folder wiki/ and the index .llmwiki/index.db`: la ruta de
`--wiki` es incorrecta, o la wiki nunca se abrió. Abrí la wiki una vez en la interfaz web.

`502 model_error`: mirá el registro del servidor. `ModelConnectionError, caused by
ConnectionRefusedError` indica que nada recibe conexiones en la dirección de `LLM_BASE_URL`.
