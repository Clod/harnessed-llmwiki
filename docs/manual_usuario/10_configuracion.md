# 10. Configuración

Un usuario instala la aplicación y quiere hacer una primera pregunta. El chat
necesita un modelo, y el instalador no fija ninguno. Más adelante, el usuario
quiere un modelo más barato para el chat y uno más fuerte para escribir páginas,
o quiere que el verificador marque menos oraciones. Sin la pestaña
**Configuración**, cada cambio obliga a editar `.env` o `wiki_config.toml` a mano
y a reiniciar la aplicación. La pestaña **Configuración** edita los dos
archivos, prueba un modelo antes de guardarlo, y aplica cada cambio desde la
pregunta siguiente.

![La pestaña Configuración: el bloque «Modelos .env», guardado en
/tmp/llmwiki-manual/.env, con el modelo de lectura (URL del servicio, Clave de
la API y Modelo, y después los botones Probar, ? y Guardar) y debajo el modelo
de ingesta.](imagenes/10_1-configuracion.png)

## Los modelos

El bloque «Modelos» edita tres modelos. Los tres son los mismos para todas las
wikis, y el bloque los guarda en `.env`.

- **Modelo de lectura**: el modelo del chat.
- **Modelo de ingesta**: el modelo que escribe las páginas de la wiki. Un campo
  vacío usa el valor del modelo de lectura.
- **Modelo de visión**: el modelo que describe las imágenes de los documentos, y
  lee los PDF escaneados cuando el motor de OCR es el modelo de visión. Tiene
  que aceptar imágenes. Un campo vacío usa el valor del modelo de ingesta. El
  selector **Motor de OCR** pertenece a este grupo.

Cada modelo tiene tres campos:

- **URL del servicio**: la dirección de un servicio compatible con OpenAI.
- **Clave de la API**: la clave de ese servicio. Un modelo que corre en esta
  computadora, como los de Ollama o LM Studio, no la necesita: el campo queda
  vacío. La aplicación lo reconoce por la dirección, `localhost` o `127.0.0.1`.
  Un modelo en otra computadora de la red necesita algún texto en el campo,
  aunque su servidor ignore la clave.
- **Modelo**: el nombre del modelo en ese servicio.

## Fijar un modelo

1. Abrir la pestaña **Configuración**.
2. Completar **URL del servicio**, **Clave de la API** y **Modelo** del grupo.
3. Pulsar **Probar**. La prueba corre unas pocas tareas reales con los valores
   de los campos, y no escribe nada. **?** explica qué comprueba la prueba.
4. Pulsar **Guardar**. Si los valores no se probaron, o su última prueba falló,
   la pestaña pregunta primero. **Guardar igual** los guarda.

La página nunca muestra una clave guardada. Un campo de clave vacío conserva la
clave guardada.

La prueba del modelo de lectura hace tres preguntas sobre una wiki chica de dos
páginas. El modelo tiene que responder con una página y citarla, y negarse
cuando ninguna página tiene la respuesta. El modelo también tiene que buscar en
la wiki con las herramientas. La prueba del modelo de ingesta ingiere un
documento corto y comprueba las páginas que escribe. La prueba del modelo de
visión envía una página escaneada: el modelo tiene que leer sus datos y
describirla como imagen. Pasar una prueba es necesario, no suficiente: un modelo
da resultados distintos en dos corridas.

## La configuración de la wiki

Debajo de los modelos, la pestaña muestra la configuración de la wiki abierta,
tomada de su archivo `wiki_config.toml`. Cada ajuste muestra su valor, su valor
por defecto y una línea de ayuda.

| Sección | Ajuste | Qué cambia | Valor por defecto |
|---|---|---|---|
| `[wiki]` | Idioma del contenido | el idioma de las páginas. Solo lectura: el índice de búsqueda guarda las palabras reducidas a sus raíces en ese idioma | el idioma elegido al crear la wiki |
| `[assistant]` | Prompt del sistema | las instrucciones que recibe el modelo del chat. **Restaurar el valor por defecto** llena el campo con el texto por defecto | un prompt general |
| `[assistant]` | Preguntas sugeridas | las preguntas de ejemplo de una conversación vacía, una por línea. El chat muestra las cuatro primeras | cuatro preguntas generales |
| `[pre_retrieval]` | Cobertura mínima | de 0 a 1: la fracción de las palabras de una respuesta que tiene que aparecer en el pasaje del que salió | 0,2 |
| `[pre_retrieval]` | Condensar la pregunta | una pregunta de seguimiento que no nombra ningún tema, como «¿y para las mujeres?», la reescribe el modelo como una pregunta completa | sí |
| `[pre_retrieval]` | Fragmentos de las páginas, Fragmentos de los documentos | cuántos fragmentos recibe el modelo, como máximo, en el modo Recuperación previa: de 1 a 20. Más fragmentos gastan más tokens. En el modo agente, el modelo elige la cantidad | 6 y 4 |
| `[vectors]` | Calcular los vectores | si cada operación que escribe páginas o documentos termina calculando los vectores de los fragmentos nuevos ([capítulo 7](07_mantener.md#la-búsqueda-vectorial)) | no |
| `[vectors]` | Búsqueda inicial | la búsqueda con la que empieza el chat, y la que usa el servidor MCP | Por palabras |
| `[verify]` | Umbral | de 0 a 1: cuán seguro tiene que estar el verificador de que un pasaje respalda una oración. Un umbral más alto marca más oraciones. El valor por defecto es un valor de partida, no uno medido. Nadie comparó las marcas del verificador con las marcas de una persona sobre las mismas oraciones | 0,5 |
| `[verify]` | Candidatos | cuántos pasajes compara el verificador con cada oración de una página | 5 |
| `[verify]` | Tolerancia de las cifras | de 0 a 1: cuánto puede alejarse una cifra redondeada de una respuesta de la cifra de los datos antes de recibir la marca | 0,05 |
| `[images]` | Ignorar las imágenes | si la ingesta deja afuera las imágenes de los documentos | sí |
| `[images]` | Describir las imágenes | si el modelo de visión describe las imágenes conservadas | no |
| `[images]` | Lado mínimo | una imagen con un lado de menos píxeles no se describe | 64 |
| `[images]` | Tamaño mínimo | una imagen de menos bytes no se describe | 5.000 |
| `[images]` | Máximo por fuente | cuántas imágenes de un documento describe el modelo, como máximo | 40 |
| `[conversations]` | Registrar las conversaciones de la API de respuestas | si la API de respuestas guarda en la carpeta de la wiki cada pregunta y su respuesta, que pueden tener datos personales ([capítulo 9](09_historial.md#conversaciones-de-la-api)). La API de respuestas lo lee al arrancar: hay que reiniciarla después de un cambio | no |
| `[conversations]` | Días que se conserva una conversación | de 1 a 36.500: los días después de su último mensaje que se conserva una conversación registrada. La API de respuestas borra las vencidas al arrancar y una vez por día. Con el registro apagado no borra ninguna. También se lee al arrancar la API de respuestas | 90 |

Un ajuste que se enciende o se apaga muestra la casilla **Activada**. Los ajustes
Lado mínimo y Tamaño mínimo no se aplican a un archivo de imagen que es en sí
mismo un documento de `sources/`.

Un ajuste no está en la pantalla: los números de cita de las respuestas
([capítulo 2](02_hacer_preguntas.md#leer-la-respuesta)). Están encendidos por
defecto. Para apagarlos, agregar al archivo `wiki_config.toml` de la wiki:

```toml
[pre_retrieval]
citation_marks = false
```

## Cambiar un ajuste de la wiki

1. Cambiar el campo.
2. Pulsar **Guardar** al final del formulario. Un valor inválido no escribe
   nada, y el formulario muestra el error al lado del campo.

Guardar escribe solo los ajustes que cambiaron, conserva los comentarios del
archivo, y hace un commit de la wiki. Las respuestas anteriores no cambian.

## Ejemplo

La wiki `nutricion` fija su propio prompt del sistema en `wiki_config.toml`. Ese
prompt le dice al modelo cómo citar una página, una tabla de datos y un
documento. También pide una oración final en una respuesta sobre la cantidad de
un nutriente: «Esta información no reemplaza el consejo de un profesional de la
salud.» La respuesta del [capítulo 2](02_hacer_preguntas.md) incluye esa
oración.

## Lo que la configuración no hace

- **Cambiar el idioma de una wiki.** El idioma es de solo lectura. Cambiarlo en
  `wiki_config.toml` también necesita reconstruir el índice.
- **Elegir el modelo que calcula los vectores.** Es `multilingual-e5-small` en
  todas las wikis.
- **Tener un modelo por wiki.** Los modelos de `.env` son los mismos para todas
  las wikis.
- **Habilitar un paquete de dominio.** Eso lo hace la pestaña **Herramientas**
  ([capítulo 6](06_paquetes_de_dominio.md)).
- **Guardar los modelos en el historial.** Guardar la configuración de la wiki
  crea un punto de la pestaña **Historial**. Guardar los modelos escribe `.env`,
  que está fuera de la wiki, y no crea ningún punto ([capítulo
  9](09_historial.md)).
