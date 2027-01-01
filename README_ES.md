# Harnessed LLM Wiki

**La LLM Wiki de Karpathy como aplicación local, y un banco de pruebas para sistemas RAG con salvaguardas y verificación.**

[![CI](https://github.com/Clod/harnessed-llmwiki/actions/workflows/test.yml/badge.svg)](https://github.com/Clod/harnessed-llmwiki/actions/workflows/test.yml)
![License](https://img.shields.io/badge/license-Apache%202.0-blue.svg)
![Python](https://img.shields.io/badge/python-3.12%2B-blue.svg)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![Version](https://img.shields.io/github/v/tag/Clod/harnessed-llmwiki?label=version&sort=semver&color=blue)](https://github.com/Clod/harnessed-llmwiki/releases)
[![Changelog](https://img.shields.io/badge/changelog-md-orange)](CHANGELOG.md)

[English](README.md) · **Español**

> Traducción de [`README.md`](README.md), que es la versión canónica. Ante cualquier discrepancia, prevalece el inglés.

🌐 **[Presentación visual](https://clod.github.io/harnessed-llmwiki/es/)**: qué hace el proyecto y cómo comprueba cada respuesta. También [en inglés](https://clod.github.io/harnessed-llmwiki/).

📖 **[Manual del usuario](docs/manual_usuario/README.md)**: qué hacer en cada pestaña de la interfaz, paso a paso, con capturas. También [en inglés](docs/user_manual/README.md).

▶ **[Demo de 1 minuto](https://youtu.be/le-x7HH6g2U)** (0:56) · ▶ **[Recorrido completo](https://youtu.be/GYhXunPcuuY)** (3:36)

🧩 **[Agregá tu propia salvaguarda con un pedido](skills/README.md)** (en inglés): describís la regla en lenguaje natural, y un agente la agrega al flujo de trabajo siguiendo una skill, hasta que pasan los tests. Ejemplo: rechazar toda pregunta que lleve un número de tarjeta de crédito.

![La pantalla de lectura de la interfaz web sobre la wiki de ejemplo de nutrición: el índice de páginas a la izquierda, la página "Calcio" en el centro con las citas de sus documentos de origen y, a la derecha, una conversación que pregunta para qué sirve el calcio y qué alimentos lo aportan, respondida con números de cita que enlazan a las páginas de la wiki y con una lista de lácteos](docs/assets/web_read_chat_es.png)

[Qué es](#qué-es) · [Dos maneras de usarla](#dos-maneras-de-usarla) · [Inicio rápido](#inicio-rápido) · [Uso](#uso-básico) · [Cómo funciona](#cómo-funciona) · [Limitaciones](#limitaciones-y-objetivos-excluidos) · [Documentación](#documentación) · [Contribuir](#contribuir) · [Autor](#autor)

---

## Qué es

En la generación aumentada por recuperación (RAG), un modelo de lenguaje grande (LLM) responde a partir de pasajes recuperados de una base de conocimiento. Una salvaguarda (*guardrail*) es una comprobación, escrita en código, que corre antes o después del LLM.

Harnessed LLM Wiki, que en el resto de esta página se llama LLM Wiki, es una wiki escrita por un LLM que funciona dentro de un *harness*. El harness es código que filtra los textos que recibe el LLM y comprueba cada respuesta antes de que la leas. Las salvaguardas son las comprobaciones del harness.

El sistema trabaja en dos fases separadas:

- **La ingesta** escribe páginas wiki enlazadas para que las lea una persona, y llena una base de datos con fragmentos de texto de las páginas y de los documentos fuente.
- **La consulta** busca en esa base de datos por palabras, por vectores o con las dos búsquedas (híbrida), y el LLM responde a partir de los fragmentos encontrados.

LLM Wiki tiene dos propósitos, y cada propósito tiene su propio lector:

- **Una implementación de la LLM Wiki de Karpathy.** Un LLM convierte tus documentos en una wiki de páginas Markdown enlazadas entre sí. Leés la wiki y le hacés preguntas, en tu propia máquina. La aplicación tiene su propio agente y no necesita uno externo. MCP (Model Context Protocol) es el protocolo con el que un asistente como Claude Desktop llama a las herramientas de otra aplicación. Si ya usás Claude Desktop, Claude Code u otro cliente MCP, un [servidor MCP](docs/servidor_mcp.md) opcional le permite a ese cliente consultar la wiki.
- **Un banco de pruebas para sistemas RAG.** Antes de construir uno, probá modelos, salvaguardas, verificación y costos en tokens. Usá una muestra de tus propios documentos.

El proyecto implementa [la idea de la LLM Wiki de Karpathy](https://x.com/karpathy/status/2039805659525644595). La extracción de PDF y algunas piezas de bajo nivel de la ingesta están adaptadas de [la LLM Wiki de Lucas Astorian](https://github.com/lucasastorian/llmwiki) (Apache-2.0). Ver [`NOTICE`](NOTICE).

---

## Dos maneras de usarla

### 1. Una implementación de la LLM Wiki de Karpathy

Le das tus documentos a la aplicación. El LLM lee cada documento y escribe una wiki. La wiki es un conjunto de páginas Markdown enlazadas entre sí, que resumen los documentos y registran sus conceptos, referencias cruzadas y contradicciones. El LLM mantiene la wiki al día a medida que agregás documentos. Vos leés la wiki y le hacés preguntas en un chat. Frente a la idea original de Karpathy, esta implementación agrega:

| Agregado | Qué te da |
| --- | --- |
| **Una opción completamente local** | La aplicación, los documentos y la wiki quedan en tu máquina. Con un servidor de modelos local (Ollama o LM Studio), las llamadas al modelo también quedan ahí. |
| **Un agente integrado** | La ingesta, la recuperación, el mantenimiento y la interfaz web son una sola aplicación. No necesita un agente externo. |
| **Páginas web como fuente** | Das la dirección de una página web pública en la pestaña Ingestar. La aplicación extrae el texto, vos lo revisás y lo editás, y recién entonces se ingiere como cualquier otro documento. |
| **Cifras además de prosa** | Una wiki puede tener conjuntos de datos fechados (tasas, precios, estadísticas). El agente del chat los consulta con herramientas, y el que calcula sobre las cifras es código Python, no el LLM. |
| **Un historial automático, con el índice** | La idea de Karpathy ya guarda la wiki en git. Acá cada operación que cambia la wiki es un commit. La pestaña Historial devuelve las páginas y el índice de búsqueda juntos a un punto anterior, sin llamar al LLM. |
| **Un grafo de la wiki** | La pestaña Ver relaciones dibuja las páginas y las fuentes con los enlaces y las citas entre ellas. Un campo de búsqueda encuentra una página, y el grafo local de una página muestra sus vecinas. |
| **Automantenimiento** | Dieciséis comprobaciones de lint (comprobaciones automáticas de las páginas) encuentran contradicciones, páginas desactualizadas, páginas huérfanas y oraciones que ninguna fuente respalda. El paso de reparación arregla automáticamente las seguras. |

Las limitaciones de esta implementación están en [Limitaciones y objetivos excluidos](#limitaciones-y-objetivos-excluidos), más abajo.

**La wiki escribe en su propio idioma.** Una wiki en castellano que ingiere un PDF en inglés escribe páginas en castellano. Elegís el idioma al crear la wiki, en el explorador de carpetas de la página de inicio. La wiki guarda el idioma como `language` en la sección `[wiki]` de `wiki_config.toml`. Más en [Idioma de contenido de la wiki](docs/referencia.md#idioma-de-contenido-de-la-wiki).

### 2. Un banco de pruebas para sistemas RAG

**Prototipá un sistema RAG antes de construirlo.** Ingerí una muestra de tus documentos, elegí un modelo y hacé las preguntas que harían tus usuarios. En horas, no en semanas, ves qué modelo alcanza y qué preguntas rechazan las salvaguardas. También ves dónde las respuestas pierden sus citas y cuánto cuesta una conversación en tokens. Las salvaguardas están declaradas como flujos de trabajo: cada comprobación del prototipo es una función con nombre que podés llevar al producto final. Los diagramas generados documentan el flujo que estás portando. Más sobre los flujos en [Cómo funciona](#cómo-funciona), más abajo.

**Podés reemplazar la ingesta y conservar la consulta.** La consulta no depende del proceso que llenó la base de datos. Ese proceso puede ser la ingesta de este proyecto u otro, con un LLM o sin él: la exportación de una base de datos, un sistema de gestión documental o una selección manual. Las salvaguardas y las mediciones no cambian. La base de datos debe incluir páginas con título (ver [Limitaciones](#limitaciones-y-objetivos-excluidos)). Los pasos están en el [capítulo 7](docs/manual_usuario/07_mantener.md#cargar-contenido-de-otro-proceso) del manual. Para usar la búsqueda vectorial o la híbrida, primero calculá los vectores con **Calcular los vectores** en la pestaña Mantener: la aplicación no detecta los fragmentos que escribió otro proceso.

También comparás tres búsquedas sobre tus propios documentos: por palabras, vectorial e híbrida. Un vector es una lista de números que un modelo calcula a partir de un texto. Los textos de significado parecido tienen vectores parecidos. Cada respuesta muestra los fragmentos que recibió el modelo y la búsqueda que encontró cada uno. La búsqueda vectorial es opcional y viene apagada. Está hecha para una wiki en una computadora, no para la escala de producción: ver el [capítulo 7](docs/manual_usuario/07_mantener.md#la-búsqueda-vectorial) del manual.

El lado de recuperación y respuesta de este proyecto sigue el patrón RAG (ver [Cómo funciona](#cómo-funciona), más abajo). El proyecto permite, por lo tanto, probar y observar las partes que rodean a un sistema RAG:

| Parte | Qué podés probar u observar |
| --- | --- |
| **Salvaguarda de entrada** | Una salvaguarda de entrada corre antes del LLM: decide si la pregunta llega al LLM. En este proyecto, en el modo Recuperación previa (el código busca en la wiki antes de llamar al modelo; [términos](docs/referencia.md#términos-de-este-proyecto-y-de-la-literatura)), el código rechaza una pregunta antes de que el LLM escriba una respuesta en tres casos. La pregunta nombra un término de la lista negra, no nombra nada que la wiki cubra, o nombra un tema que la búsqueda no encuentra. Lo que la wiki cubre es la lista de nombres de la pestaña Vocabulario, con sus alias. |
| **Salvaguardas de salida** | Una salvaguarda de salida corre después del LLM: compara la respuesta con los textos que deberían respaldar la respuesta. En este proyecto, la comprobación de cifras marca en rojo cada cifra de la respuesta que ningún pasaje, tabla o pregunta respalda. En el modo Recuperación previa, el modelo escribe el número del fragmento que usó, un trozo numerado del texto que recibió, y el código comprueba que el fragmento existe y que contiene las cifras. La casilla Verificar las oraciones marca cada oración que ningún pasaje respalda. En el modo Recuperación previa marca en amarillo, «no confirmada», la oración que tiene un origen posible, y en naranja, «sin soporte», la que además no tiene una cita válida. Un aviso del modelo que el código no puede comprobar se ve en gris. La casilla marca una oración cuando la probabilidad de respaldo es menor que 0,5, un valor de partida, no uno medido. Una cita válida no prueba que el fragmento diga lo mismo, y «sin soporte» no prueba que la oración sea falsa. Para apagar los números de cita: `[pre_retrieval] citation_marks = false`. |
| **Herramientas de cálculo** | El LLM no hace cuentas: llama a herramientas cuyas funciones de cálculo son código Python. La pestaña Herramientas lista cada herramienta y el código fuente de sus funciones. |
| **Una auditoría de cada respuesta** | La **página de auditoría**, a un botón de cada respuesta, muestra el camino de la pregunta sobre el diagrama de flujo del sistema. También muestra los pasajes que la wiki le dio al LLM y el texto del LLM antes de que el código lo reemplazara. Para desarrolladores, `WIKI_TRACE=1` escribe un span de OpenTelemetry por cada paso en `spans.jsonl`. |
| **Cuenta de tokens** | Bajo cada respuesta, una línea da los tokens del turno y de toda la conversación. La aplicación no convierte tokens en dinero: multiplicá las cuentas por los precios de tu proveedor para estimar el costo. |
| **Evaluación de modelos** | **Cambiar de modelo es una configuración, no un cambio de código.** La pestaña Configuración fija aparte los modelos del chat, la ingesta y la visión. Cada modelo puede usar cualquier endpoint compatible con OpenAI, local o alojado, y la siguiente pregunta usa el modelo nuevo sin reiniciar. Hacé las mismas preguntas con dos modelos y compará las respuestas, su auditoría y sus tokens. Los botones Probar de la pestaña Configuración, o un comando, comprueban si un modelo puede responder a partir de una página y citarla. Ambos comprueban también si el modelo puede declinar una pregunta que la página no responde, buscar con las herramientas e ingerir un texto. |
| **Evaluación con un LLM como juez** | Un comando genera un paquete de evaluación: las preguntas, las respuestas, las páginas citadas y una rúbrica fija de 1 a 5. Lo pegás en los modelos jueces que elijas, y ellos puntúan las respuestas. Un segundo comando, `scripts/verify_battery.py`, evalúa sin un modelo juez. Hace una lista de preguntas varias veces (tres por omisión) y comprueba cada respuesta con la misma verificación que la casilla Verificar las oraciones. Por pregunta, lista las oraciones que ningún pasaje entregado al LLM respalda. También informa los tokens de entrada y de salida, por pregunta y en total. |
| **Una base de conocimiento de prueba en un paso** | La ingesta convierte una carpeta de documentos en una base de conocimiento, sin trocear ni etiquetar a mano. La carpeta `examples/` trae wikis listas. |

**Un punto de partida, adaptable a tu caso.** Las salvaguardas corren sobre un motor de flujos de trabajo, [pydantic-graph](https://ai.pydantic.dev/graph/). Cada comprobación es un paso con nombre de un grafo, escrito como una función de Python. Las comprobaciones incluidas sirven para las wikis de ejemplo, y tienen limitaciones. Cuando tus requisitos son más estrictos, reescribís un paso, sacás uno o agregás los tuyos. Un filtro, una comprobación que rechaza una pregunta, se puede pedir en lenguaje natural: la [skill `add-preretrieval-filter`](skills/README.md) (en inglés) guía a un agente de programación en el cambio. Los pasos a mano están en [Agregar una comprobación a un flujo](docs/adding_a_check.md) (en inglés).


---

## Inicio rápido

El instalador solo necesita conexión a internet. Trae `uv` y Python 3.12, sin permisos de administrador.

| Paso | Windows | macOS y Linux |
| --- | --- | --- |
| 1. Descargar | En GitHub, **Code → Download ZIP**, y descomprimilo | Lo mismo, o `git clone` |
| 2. Instalar | Doble clic en `install.cmd` | `bash install.sh` en esa carpeta |
| 3. Elegir la carpeta de las wikis | Enter acepta `Documents\LLM Wiki` | Enter acepta `~/Documents/LLM Wiki` |
| 4. Iniciar | Doble clic en `open_web.cmd` | `bash open_web.sh` |
| 5. Configurar el modelo | Abrí una wiki y después la pestaña **Configuración**: fijá el modelo del chat y apretá **Probar** | Lo mismo |

El navegador abre <http://localhost:8765>. El instalador copia cinco wikis de ejemplo, ya ingeridas: se pueden leer antes de configurar un modelo. [`INSTALLER.md`](INSTALLER.md) explica cada paso, el aviso SmartScreen de Windows y la desinstalación.

### Requisitos previos

| Requisito | Para qué | Cómo instalarlo |
| --- | --- | --- |
| **Python 3.12+** y **[uv](https://docs.astral.sh/uv/)** | Todo | El instalador instala los dos |
| Una **API de LLM compatible con OpenAI** | Chat e ingesta | OpenRouter, Ollama, LM Studio, etc. |
| **Un entorno de ejecución de Java** | Ingerir PDF y archivos de oficina. No hace falta para leer una wiki ya construida | macOS: `brew install --cask temurin` · Debian/Ubuntu: `sudo apt install default-jre` (Fedora: `sudo dnf install java-21-openjdk`) · Windows: `winget install EclipseAdoptium.Temurin.21.JRE` |
| **LibreOffice** | Solo archivos de oficina (`.docx`, `.doc`, `.odt`, `.rtf`) | macOS: `brew install --cask libreoffice` · Debian/Ubuntu: `sudo apt install libreoffice` (Fedora: `sudo dnf install libreoffice`) · Windows: `winget install TheDocumentFoundation.LibreOffice` |
| **git** | Clonar el repositorio, y el historial de versiones de cada wiki (opcional: `WIKI_AUTOCOMMIT=0` lo apaga) | La mayoría de los sistemas ya lo tienen |

### Instalación manual

```bash
git clone https://github.com/Clod/harnessed-llmwiki.git
cd harnessed-llmwiki
uv sync --group web
cp .env.example .env        # después completá WIKI_PATH y los valores LLM_*
uv run --group web uvicorn web.app:app --port 8765
```

Un `.env` mínimo para un modelo local de Ollama:

```env
WIKI_PATH=/ruta/a/tu/wiki
LLM_BASE_URL=http://localhost:11434/v1
LLM_API_KEY=ollama
LLM_MODEL=llama3.2
```

El servidor escucha en `localhost` y no tiene autenticación: es para un usuario en una máquina. Los otros proveedores, y un modelo más fuerte para la ingesta que para el chat, están en [Proveedores de LLM](docs/referencia.md#proveedores-de-llm). `quickstart.py` instala desde la consola, para instalaciones automatizadas (`python3 quickstart.py --help`).

---

## Uso básico

1. **Abrir una wiki.** La primera página lista tus wikis y los ejemplos. El botón **Abrir una copia** pone una copia nueva de un ejemplo junto a tus wikis.
2. **Leer.** La pestaña **Leer** muestra el índice de páginas a la izquierda y la página abierta en el centro. Cada oración de una página cita el documento del que salió.
3. **Preguntar.** Escribí una pregunta en el chat de la derecha. La respuesta termina con una línea de referencia que nombra las páginas que cita.
4. **Auditar.** Bajo la respuesta, **Criterio**, **Fuentes** y **Respuesta** abren la página de auditoría de esa respuesta.
5. **Agregar documentos.** En la pestaña **Ingestar**, subí un archivo. También podés copiar el archivo a la carpeta `sources/` de la wiki y hacer clic en **Escanear sources/**.
6. **Guardar.** **Guardar** convierte la conversación en una página de la wiki, después de que revisás el borrador.
7. **Mantener.** La pestaña **Mantener** ejecuta el lint y la reparación. La pestaña **Historial** devuelve la wiki a un punto anterior.

El selector **Modo**, bajo el campo de la pregunta, elige quién busca en la wiki:

| Modo | Quién busca | Qué pasa con una pregunta fuera de tema |
| --- | --- | --- |
| **Recuperación previa** (predeterminado) | El código, antes de llamar al modelo | Se rechaza sin llamar al modelo |
| **Agente con comprobación de evidencia** | El modelo, con herramientas de búsqueda | La respuesta lleva un aviso cuando ninguna herramienta devolvió evidencia |
| **Sin verificación** | El modelo, con herramientas de búsqueda | El código no comprueba la respuesta |

![La pestaña Historial de la interfaz web: una lista de cinco puntos de la wiki, cada uno con su fecha, su mensaje, su identificador corto de git, el número de páginas que cambió y un botón para volver a ese punto; el punto más nuevo está marcado como actual](docs/assets/web_history_es.png)

La pestaña **Historial** después de editar cuatro páginas del ejemplo de nutrición. Cada punto es una operación que cambió la wiki, y **Volver a este punto** devuelve la wiki a ese punto.

---

## Cómo funciona

![Diagrama en tres columnas. A la izquierda, la ingesta: el LLM escribe páginas a partir de los documentos, las tablas de datos entran sin cambios, y 16 comprobaciones mantienen la wiki. En el centro, la consulta: el código comprueba la pregunta antes del LLM, el LLM llama a herramientas de cálculo escritas en Python, y el código comprueba las citas, las cifras y las oraciones de la respuesta. A la derecha, el uso: la respuesta con sus marcas y su auditoría, la aplicación web, el servidor MCP y el banco de pruebas](docs/assets/overview_es.svg)

Cada turno del chat corre como tres flujos de trabajo declarados. El modelo corre entre las comprobaciones de la pregunta y las comprobaciones de la respuesta, así que el modelo no puede saltear una comprobación.

```mermaid
flowchart LR
    Q[Pregunta] --> IN["Flujo de entrada<br/>historial, lista negra,<br/>cobertura, recuperación"]
    IN -->|rechazada| R1["Negativa<br/>sin llamar al modelo"]
    IN --> M["Modelo<br/>recuperación previa: flujo del modelo<br/>modo agente: el agente y sus herramientas"]
    M --> OUT["Flujo de salida<br/>evidencia, comprobación de cifras,<br/>tabla, citas"]
    OUT --> A[Respuesta]
    OUT -->|rechazada| R2[Negativa]
```

- **Cada salvaguarda es un nodo con nombre** de un grafo ([pydantic-graph](https://ai.pydantic.dev/graph/)). Agregar o mover una comprobación cambia un nodo y una arista.
- **El diagrama es el código.** La página de auditoría dibuja cada turno sobre el diagrama generado a partir de los mismos grafos.
- **Cada nodo es un span de OpenTelemetry.** Se arranca el servidor con la variable de entorno `WIKI_TRACE=1`: `WIKI_TRACE=1 uv run --group web uvicorn web.app:app --port 8765`. Cada turno del chat y cada ingesta agregan entonces un span por nodo a `.llmwiki/traces/spans.jsonl`, dentro de la carpeta de la wiki. Una traza registra así el camino del turno, nodo por nodo, y `scripts/render_trace.py` la muestra.

**Diferencia con el RAG clásico.** Un sistema RAG clásico indexa los fragmentos crudos de cada documento. Los dos sistemas se diferencian en tres puntos:

- **Qué prepara la ingesta.** El LLM de LLM Wiki escribe primero páginas a partir de los documentos. La base de datos (`.llmwiki/index.db`) guarda los fragmentos de esas páginas y los fragmentos crudos de los documentos. La búsqueda toma primero los fragmentos de las páginas.
- **Cuándo se reúne la información de varios documentos.** Un sistema RAG clásico la reúne en cada pregunta. LLM Wiki la reúne durante la ingesta, en una página por concepto, y las preguntas posteriores aprovechan ese trabajo.
- **Qué comprueba el código.** Un sistema RAG clásico no comprueba nada, salvo que agregues las comprobaciones. En LLM Wiki el código comprueba la pregunta, los fragmentos que recibe el LLM y la respuesta que el LLM escribe.

La búsqueda es de texto completo (SQLite FTS5) por defecto. Una búsqueda vectorial opcional (la extensión de SQLite `sqlite-vec` y un modelo de embeddings local) la reemplaza o se alterna con ella, en cada pregunta.

**Tecnologías.** Python 3.12, FastAPI, Jinja2 y HTMX para una interfaz generada en el servidor sin paso de compilación de JavaScript, Server-Sent Events para el streaming, Pydantic AI y pydantic-graph para el agente y los flujos de trabajo, SQLite FTS5 para la búsqueda, con `sqlite-vec` para la búsqueda vectorial opcional, opendataloader-pdf y LibreOffice para la extracción, `uv` para las dependencias, y Playwright para los tests de la interfaz.

La [referencia](docs/referencia.md) cubre la arquitectura y las prácticas de ingeniería en detalle.

---

## Limitaciones y objetivos excluidos

- **Sin búsqueda web.** El chat responde solo a partir de los documentos que ingerís. Podés ingerir una página web por su dirección, después de revisar su texto: una página web es texto no confiable.
- **La ingesta se hace en una pasada.** El LLM no discute una fuente con vos antes de escribir las páginas. La wiki se orienta después, con el chat, las ediciones y las conversaciones guardadas.
- **Tu propia ingesta necesita títulos.** En el modo Recuperación previa con la búsqueda por palabras, una base de datos que llenó otro proceso debe incluir páginas con título. El código usa los títulos para decidir qué preguntas cubre la base de datos.
- **La búsqueda vectorial es de bolsillo.** El modelo que calcula los vectores es fijo, y cada pregunta se compara con todos los vectores. Ningún modelo reordena los resultados. El código de este proyecto, y no la base de datos, une las dos listas de la búsqueda híbrida. Sus resultados sobre la calidad de la búsqueda orientan una decisión. No reemplazan una medición sobre la arquitectura del sistema final.
- **Borrar una fuente puede dejar su texto** en las páginas que también citan otras fuentes.
- **Las imágenes y el OCR están apagados por defecto.** Un PDF escaneado necesita un motor de OCR fijado en **Configuración**.

La lista completa, con la razón de cada recorte, está en la [referencia](docs/referencia.md#limitaciones-y-objetivos-excluidos) y en [`ROADMAP.md`](ROADMAP.md).

---

## Documentación

| Documento | Para quién |
| --- | --- |
| [Manual del usuario](docs/manual_usuario/README.md) ([inglés](docs/user_manual/README.md)) | La persona que lee una wiki, hace preguntas y agrega documentos |
| [Servidor MCP](docs/servidor_mcp.md) ([inglés](docs/mcp_server.md)) | La persona que consulta una wiki desde Claude Desktop, Claude Code u otro cliente MCP |
| [API de respuestas](docs/servidor_api.md) ([inglés](docs/api_server.md)) | El programador que conecta un chatbot u otro programa a una wiki por HTTP |
| [Referencia](docs/referencia.md) ([inglés](docs/reference.md)) | Modelos, configuración, formatos de documento, archivos en disco, tests |
| [Evaluación de la búsqueda](docs/evaluacion_busqueda.md) ([inglés](docs/search_evaluation.md)) | El lector que busca la medición de las búsquedas por palabras, vectorial e híbrida |
| [Manual del programador](docs/manual/programmer_manual.md) (en inglés) | La persona que cambia el código |
| [Agregar una comprobación a un flujo](docs/adding_a_check.md) (en inglés) | El programador que adapta las salvaguardas a un caso: una comprobación agregada, paso a paso |
| [Skills](skills/README.md) (en inglés) | El programador que agrega un filtro con un pedido en lenguaje natural, por medio de un agente de programación |
| [Informe técnico](docs/technical_report.md) (en inglés) | El lector académico: el problema, los trabajos previos, el sistema, la medición de la búsqueda y los límites |
| [From Idea to Product](docs/from_idea_to_product.md) (en inglés) | Por qué un agente genérico apuntado a una carpeta de notas no alcanza: diecisiete casos |
| [Ingestion walkthrough](docs/ingestion_walkthrough.md) (en inglés) | Un corpus seguido a lo largo de todo su ciclo de vida, a partir de una ejecución real |

---

## Contribuir

Ejecutá las dos suites de tests que corre la integración continua (CI). Ninguna de las dos llama a un modelo.

```bash
uv run pytest tests/unit tests/regression -q     # motor: tests unitarios y regresión sobre el corpus de referencia
uv run --group web pytest -q tests/web           # interfaz web, con flujos de Playwright
```

- **Instalación, flujo de tests y convenciones:** [`CONTRIBUTING.md`](CONTRIBUTING.md)
- **Modelo de seguridad y cómo reportar un problema:** [`SECURITY.md`](SECURITY.md)
- **Cambios por versión:** [`CHANGELOG.md`](CHANGELOG.md)

---

## Autor

**Claudio Grasso** diseña, construye y evalúa sistemas RAG como consultor, para organizaciones que necesitan respuestas a partir de sus propios documentos.

[LinkedIn](https://www.linkedin.com/in/claudio-grasso-a211116/) · [grasso.net.ar](https://grasso.net.ar)

---

## Licencia

Apache 2.0. Ver [`NOTICE`](NOTICE) para la atribución.
