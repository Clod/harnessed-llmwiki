# Servidor MCP: consultar una wiki desde Claude

*[English version](mcp_server.md)*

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

## Uso desde otra máquina

La wiki está en tu computadora de escritorio, y trabajás en una notebook. Con `--http`, el
servidor corre donde está la wiki, y Claude Code se conecta a él. El servidor sigue activo hasta
que presionás Ctrl+C.

1. En la máquina de la wiki, elegí un token e iniciá el servidor:

   ```bash
   export LLMWIKI_MCP_TOKEN=$(openssl rand -hex 16)
   echo $LLMWIKI_MCP_TOKEN
   /ruta/a/llmwiki/.venv/bin/python /ruta/a/llmwiki/scripts/mcp_server.py --wiki /ruta/a/mi-wiki --http
   ```
2. En la notebook, abrí un túnel SSH, que cifra el tráfico:

   ```bash
   ssh -N -L 8766:127.0.0.1:8766 usuario@escritorio
   ```
3. En la notebook, en otra terminal, agregá el servidor con el token del paso 1:

   ```bash
   claude mcp add --transport http mi-wiki http://127.0.0.1:8766/mcp --header "Authorization: Bearer <token>"
   ```

| Opción | Qué hace | Valor por defecto |
| --- | --- | --- |
| `--http` | Atiende por HTTP, en la ruta `/mcp` | stdio |
| `--host` | La dirección donde el servidor recibe conexiones | `127.0.0.1`, solo esta máquina |
| `--port` | El puerto | `8766` |
| `--auth-server` | El servidor de autorización que anuncia el rechazo de un pedido | Ninguno |

- **El token es el único control de acceso.** Quien lo tiene lee toda la wiki y sus documentos
  originales. Sin `LLMWIKI_MCP_TOKEN`, el servidor recibe conexiones solo de su propia máquina.
- **HTTP no cifra.** Con `--host`, el servidor puede usar la dirección de una red privada, como
  una VPN. En otra red, el token y las páginas se pueden leer en tránsito.
- **`--auth-server` anuncia y no valida.** Existe para mostrar el paso de autorización del
  protocolo. El servidor acepta solo el token fijo, y no los que emite el servidor anunciado.

## Qué publica el servidor

| Herramienta | Qué devuelve | Cuándo aparece |
| --- | --- | --- |
| `search_wiki_fts` | Fragmentos de las páginas de la wiki que coinciden con las palabras, o los más cercanos por significado si la wiki fija `[vectors] search` | Siempre |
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
- **Sin inicio de sesión.** Por HTTP, el servidor comprueba un token fijo. No tiene usuarios ni
  permisos por página. No funciona detrás de un proxy de la misma máquina que conserva el
  encabezado `Host` original: la respuesta es `421`.

## El registro

Cuando una respuesta es incorrecta, el registro muestra qué herramientas llamó el asistente y
qué devolvió el servidor. El servidor lo escribe en su salida de error. Por HTTP aparece en la
terminal del servidor. Por stdio lo guarda el cliente:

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

`ModuleNotFoundError: No module named 'domain'`: el código se actualizó, por ejemplo con
`git pull`, y el entorno virtual `.venv` no. El cliente ejecuta directamente el Python de
`.venv`, y eso no actualiza el entorno. En la carpeta de LLM Wiki, ejecutá este comando una vez,
y después reiniciá el cliente:

```bash
uv run --group web python --version
```

Si instalaste con `quickstart.py`, volvé a ejecutar `quickstart.py` en lugar de ese comando. No
uses `uv sync` para esto: quita los paquetes opcionales, como los del verificador.

`✗ … is not a wiki: it needs the folder wiki/ and the index .llmwiki/index.db`: la ruta de
`--wiki` es incorrecta, o la wiki nunca se abrió. Abrí la wiki una vez en la interfaz web.

`✗ the address … is open to the network and needs a token: set LLMWIKI_MCP_TOKEN`: definí esa
variable en la terminal que inicia el servidor, o quitá `--host`.

`rejected a request with a wrong token`, en el registro del servidor: el token del cliente no es
el de `LLMWIKI_MCP_TOKEN`.
