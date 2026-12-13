# Servidor MCP: consultar una wiki desde Claude

*[English version](mcp_server.md)* · *[Tutorial para desarrolladores](mcp_tutorial.md) (en inglés)*

Escribís un informe en Claude Desktop y necesitás un dato de tu wiki. Sin este servidor,
abrís la interfaz web, hacés la pregunta y copiás la respuesta. Con este servidor, Claude
consulta la wiki y cita la página.

MCP (Model Context Protocol) es el protocolo con el que un asistente, como Claude Desktop o
Claude Code, llama a herramientas externas. El servidor es opcional: LLM Wiki funciona
completa sin él.

- **Solo lectura.** Ninguna herramienta escribe páginas, fuentes ni datasets.
- **Sin clave de modelo.** El servidor no llama a ningún modelo y no necesita las variables
  `LLM_*`. El modelo es el de tu asistente.
- **Una wiki por servidor.** Para consultar dos wikis, agregá dos entradas a la configuración.

> **Privacidad.** El servidor corre en tu máquina, pero el texto que Claude lee de la wiki
> llega al proveedor de ese modelo. No conectes una wiki cuyo contenido no puede salir de tu
> máquina.

## Configuración

Necesitás LLM Wiki instalada y una wiki con al menos un documento ingerido. Usá rutas
absolutas. En Windows, el Python de la instalación es `.venv\Scripts\python.exe`.

### Claude Code

```bash
claude mcp add mi-wiki -- /ruta/a/llmwiki/.venv/bin/python /ruta/a/llmwiki/scripts/mcp_server.py --wiki /ruta/a/mi-wiki
```

### Claude Desktop

1. Abrí **Settings → Developer → Edit Config**. Claude Desktop abre la carpeta de
   `claude_desktop_config.json`.
2. Agregá el servidor a ese archivo:

   ```json
   {
     "mcpServers": {
       "mi-wiki": {
         "command": "/ruta/a/llmwiki/.venv/bin/python",
         "args": ["/ruta/a/llmwiki/scripts/mcp_server.py", "--wiki", "/ruta/a/mi-wiki"]
       }
     }
   }
   ```
3. Cerrá Claude Desktop por completo y volvé a abrirlo.

Después hacé una pregunta que nombre la wiki: «Según mi wiki, ¿qué es un plazo fijo?».

## Qué publica el servidor

| Herramienta | Qué devuelve | Cuándo aparece |
| --- | --- | --- |
| `search_wiki_fts` | Fragmentos de las páginas de la wiki que coinciden con las palabras | Siempre |
| `read_wiki_page` | Una página completa | Siempre |
| `search_source_chunks` | Fragmentos de los documentos originales | Siempre |
| `query_dataset` | Filas de una tabla de datos, con su fecha y su fuente | La wiki tiene [datasets](contracts/datasets-format.md), y ningún dominio reemplaza esta herramienta |
| Herramientas de dominio, como `meal_totals` o `estimar_alternativas` | Resultados que calcula código Python | `wiki_config.toml` habilita el dominio y sus datos pasan la comprobación |
| `verify_text` | Cada oración de un texto, con la página que la respalda o sin respaldo | El verificador NLI, que es opcional, está instalado |

El servidor también publica cada página como recurso (`wiki:///concepts/ejemplo`) y el prompt
`answer_from_wiki`, que responde una pregunta solo con la wiki y cita las páginas.

## Límites

- **Las instrucciones no garantizan la respuesta.** El servidor le pide al modelo que cite y
  que diga cuándo la wiki no tiene el dato. Nada comprueba que el modelo lo haga. Las
  comprobaciones del chat de LLM Wiki no se aplican a las respuestas de un asistente externo.
- **`verify_text` compara solo con las páginas de la wiki.** Una oración tomada de un documento
  original o de una tabla de datos puede aparecer sin respaldo. La primera llamada carga el
  verificador: tardó 8 segundos en una prueba con 25 páginas, y la segunda tardó 3.
- **Solo local.** El servidor se comunica con un asistente de la misma máquina. No tiene
  acceso remoto ni autenticación.

## El registro

Cuando una respuesta es incorrecta, el registro muestra qué herramientas llamó el asistente y
qué devolvió el servidor. El servidor lo escribe en su salida de error, y el cliente lo guarda:

| Cliente | Registro en macOS |
| --- | --- |
| Claude Code | `~/Library/Caches/claude-cli-nodejs/<carpeta del proyecto>/mcp-logs-mi-wiki/` |
| Claude Desktop | `~/Library/Logs/Claude/mcp-server-mi-wiki.log` |

```
INFO services.mcp_server: request 3: tools/call "cotizacion_dolar"
INFO services.mcp_server: request 3: ok in 3 ms, 271 characters
INFO services.mcp_server: request 4: tools/call "cotizacion_dolar"
WARNING services.mcp_server: request 4: tool error in 2 ms: "tipo must be one of Oficial, Blue, MEP, CCL, Tarjeta"
```

Para ver también los argumentos y los primeros 300 caracteres de cada resultado, agregá
`--log-level DEBUG` después de la ruta de la wiki. `--log-level WARNING` deja solo los errores.

> **Privacidad.** Con `DEBUG`, el registro guarda texto de tu wiki y de tus preguntas. En
> cualquier nivel, el mensaje de un error puede citar el argumento rechazado.

## Solución de problemas

`✗ … is not a wiki: it needs the folder wiki/ and the index .llmwiki/index.db`: la ruta de
`--wiki` es incorrecta, o la wiki nunca se abrió. Abrí la wiki una vez en la interfaz web.
