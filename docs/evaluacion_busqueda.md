# Evaluación de la búsqueda: por palabras, vectorial y dos maneras de unirlas

*[English version](search_evaluation.md)*

Un usuario pregunta «¿Cómo castigaron a la reina al final de Blancanieves?». La búsqueda por
palabras pone el primer fragmento que responde en la posición 9. El chat le manda al modelo 4
fragmentos de los documentos fuente, así que el modelo no recibe la respuesta. La búsqueda
vectorial pone primero un fragmento que responde.

Este documento mide cuántas veces un fragmento que responde llega al modelo, con cada búsqueda
del chat. También compara la búsqueda híbrida del chat con la *reciprocal rank fusion*, la
manera usual de unir dos listas de resultados.

## Qué mide

Un fragmento es una parte de un documento fuente o de una página de la wiki, tal como la guarda
el índice. Para cada pregunta, un archivo marca qué fragmentos tienen la respuesta: los
fragmentos que responden.

El chat tiene tres búsquedas (`base/domain/tools/retrieval.py`):

- **Por palabras.** La búsqueda de texto completo de SQLite (FTS5), ordenada por BM25.
- **Vectorial.** Los fragmentos cuyos vectores están más cerca del vector de la pregunta.
- **Híbrida.** Un fragmento de la lista vectorial, uno de la lista por palabras, y así sigue,
  sin repetir. Este documento llama alternancia a ese método.

La medición agrega una cuarta lista: la *reciprocal rank fusion* (RRF) de la lista por palabras
y la lista vectorial. La RRF suma 1 / (k + posición) en las listas donde aparece cada fragmento,
y ordena los fragmentos por esa suma. El método y el valor k = 60 son de Cormack, Clarke y
Büttcher (SIGIR 2009).

Para cada lista, y para n = 2, 4, 6, 8, 10 y 15, la medición cuenta las preguntas cuyos primeros
n fragmentos incluyen uno que responde. Por defecto, el modo Recuperación previa manda 4
fragmentos de los documentos fuente y 6 de las páginas de la wiki (`[pre_retrieval]
source_fragments` y `wiki_fragments`).

## Los datos

La medición corre sobre tres wikis de ejemplo de `examples/`:

| Wiki | Fragmentos | Preguntas sobre documentos fuente | Preguntas sobre páginas de la wiki |
| --- | ---: | ---: | ---: |
| `cuentos-de-hadas` | 44 | 9 | 10 |
| `nutricion` | 92 | 8 | 0 |
| `finanzas-argentinas` | 53 | 5 | 12 |

Las preguntas y sus fragmentos que responden están en
[`scripts/evaluate_search_questions.toml`](../scripts/evaluate_search_questions.toml).

- **Preguntas sobre documentos fuente (22).** Las escribió Claude, el modelo que asiste al
  autor, para esta medición. Cada una usa palabras que el documento no usa. Las preguntas de
  `nutricion` están en castellano, y sus documentos, en inglés. Un fragmento responde cuando el
  nombre del archivo de su documento y su texto cumplen dos expresiones regulares.
- **Preguntas sobre páginas de la wiki (22).** Son las primeras preguntas de las conversaciones
  con las que el autor prueba el chat. Un fragmento responde cuando pertenece a una de las
  páginas que espera la conversación. Quedan afuera cuatro conversaciones. Dos se refieren a la
  página abierta en la pantalla («¿Esto le gana a la inflación?»). El chat le da esa página al
  modelo sin buscarla. Las otras dos esperan una tabla de datos, que no tiene fragmentos.

## El método

`scripts/evaluate_search.py` ejecuta el código de la aplicación:

1. Copia las tres wikis a una carpeta temporal (`services.wiki.copy_example`). Nunca escribe en
   `examples/`.
2. Calcula el vector de cada fragmento con el modelo de embeddings de la aplicación,
   `intfloat/multilingual-e5-small` (`services.vectors.compute`).
3. Hace la búsqueda por palabras como el modo Recuperación previa: `search_chunks`, con las
   palabras de la pregunta unidas por OR, sin palabras vacías (`any_word_query`).
4. Ejecuta `retrieval.combine` en el modo vectorial y en el modo híbrido. Cada búsqueda devuelve
   20 fragmentos.
5. Une la lista por palabras y la lista vectorial por RRF. Dos fragmentos con la misma suma
   conservan el orden en que aparecen por primera vez: la lista por palabras se lee primero.
6. Para cada lista, registra la posición del primer fragmento que responde.

Los primeros n fragmentos de la alternancia no dependen de la cantidad de fragmentos que
devuelve cada búsqueda, desde n en adelante. Por eso la columna híbrida es lo que manda el chat.
La RRF sí depende de esa cantidad. Con 20 fragmentos por lista, un fragmento en la posición 15
de las dos listas suma 2/75 = 0,027. Un fragmento en la posición 1 de una sola lista suma 1/61 =
0,016.

Para correrlo, con la búsqueda vectorial instalada:

```bash
uv run --group vector python scripts/evaluate_search.py              # las dos tablas
uv run --group vector python scripts/evaluate_search.py --positions  # y la posición por pregunta
```

No llama a ningún modelo de chat. Tardó 31 segundos en la Mac del autor.

## Resultados

La salida del script, el 2026-12-18 (los encabezados están en inglés):

```
Source documents: 22 questions.

| Fragments | Keywords | Vector | Hybrid: alternation | Hybrid: RRF, k = 60 |
| ---: | ---: | ---: | ---: | ---: |
| 2 | 9 | 18 | 18 | 15 |
| 4 | 9 | 22 | 19 | 17 |
| 6 | 14 | 22 | 20 | 18 |
| 8 | 14 | 22 | 22 | 21 |
| 10 | 15 | 22 | 22 | 21 |
| 15 | 17 | 22 | 22 | 22 |

Wiki pages: 22 questions.

| Fragments | Keywords | Vector | Hybrid: alternation | Hybrid: RRF, k = 60 |
| ---: | ---: | ---: | ---: | ---: |
| 2 | 10 | 19 | 19 | 16 |
| 4 | 16 | 22 | 21 | 21 |
| 6 | 19 | 22 | 22 | 22 |
| 8 | 22 | 22 | 22 | 22 |
| 10 | 22 | 22 | 22 | 22 |
| 15 | 22 | 22 | 22 | 22 |
```

- **Por palabras contra vectorial.** Con los 4 fragmentos de los documentos fuente que manda el
  chat, la búsqueda por palabras trae un fragmento que responde en 9 de 22 preguntas. La
  búsqueda vectorial trae uno en 22 de 22. Las preguntas favorecen a la búsqueda vectorial (ver
  «Límites»).
- **Alternancia contra RRF.** Con los 4 fragmentos de los documentos fuente, la alternancia trae
  un fragmento que responde en 19 de 22 preguntas, y la RRF en 17. Con los 6 fragmentos de las
  páginas de la wiki, las dos traen uno en 22 de 22. Con 2 fragmentos, la alternancia trae uno
  en 18 y 19 preguntas, y la RRF en 15 y 16.
- **Dónde pierde la RRF.** En «¿Qué pasa si no consumo suficiente magnesio?», el fragmento que
  responde es el primero de la lista vectorial. La lista por palabras no lo tiene entre sus 20.
  La RRF lo pone en la posición 7. Cinco fragmentos que aparecen en las dos listas, algunos en
  las posiciones 11 a 16, suman más. El primer fragmento de la lista por palabras suma lo mismo,
  1/61, y va antes. La alternancia mantiene el primer fragmento de cada lista entre las dos
  primeras posiciones.

## La versión anterior de esta medición

La elección de la alternancia, en diciembre de 2026, usó una versión anterior de esta medición.
Tenía 24 preguntas sobre páginas de la wiki: las 22 de este archivo y las dos de la página
abierta. Con esas 24 preguntas, el script da los números de esa versión. Con 6 fragmentos de las
páginas de la wiki: por palabras 20, vectorial 22, alternancia 23 y RRF 22. Las preguntas sobre
documentos fuente dan los mismos números en las dos versiones.

## Límites

- **Las preguntas sobre documentos fuente favorecen a la búsqueda vectorial.** Usan palabras que
  el documento no usa, u otro idioma. La columna por palabras es baja por esa elección.
- **Las wikis son chicas.** Tienen entre 44 y 92 fragmentos. La medición no dice nada sobre una
  wiki de miles de fragmentos.
- **Un solo conjunto de preguntas.** El script da los mismos números en cada corrida. La
  variación que daría otro conjunto de preguntas no está estimada. 44 preguntas no muestran que
  un método sea mejor en general.
- **La RRF depende de dos ajustes.** Son la cantidad de fragmentos de cada lista, 20 acá, y el
  orden de dos fragmentos con la misma suma. Con la lista vectorial leída primero, la RRF trae
  un fragmento que responde en 19 preguntas sobre documentos fuente con 6 fragmentos, no en 18.
  Ningún otro número de las dos tablas cambia.
- **Mide los fragmentos, no la respuesta.** Un fragmento que responde puede llegar al modelo, y
  la respuesta puede igual estar mal.
- **Solo ejecuta la búsqueda.** El modo Recuperación previa primero comprueba el vocabulario de
  la wiki. También manda las páginas que nombra la pregunta antes de los resultados de la
  búsqueda (`retrieve_wiki`). En los dos modos en que el modelo busca con herramientas, el
  modelo escribe el texto de cada búsqueda. También elige la cantidad de fragmentos, 10 cuando
  no la indica.
- **Las páginas salen de un solo modelo.** Haiku 5.5 escribió las páginas de `cuentos-de-hadas`
  y `finanzas-argentinas` cuando se regeneraron las wikis de ejemplo, el 2026-11-17. La medición
  no cubre páginas escritas por otro modelo.

## Referencia

Cormack, G. V., Clarke, C. L. A., y Büttcher, S. (2009). Reciprocal rank fusion outperforms
Condorcet and individual rank learning methods. *Proceedings of the 32nd International ACM SIGIR
Conference on Research and Development in Information Retrieval*, 758–759.
https://doi.org/10.1145/1571941.1572114
