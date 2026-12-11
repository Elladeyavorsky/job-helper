# Referencia de job-helper

Reglas detalladas de cada caso de uso y códigos de error. Los pasos para empezar y el uso del notebook están en el [README](../README.md); las capas y las rutas, en [`ARCHITECTURE.md`](ARCHITECTURE.md). Los ficheros de `data/` que se nombran aquí quedan fuera de git ([Ficheros locales](../README.md#ficheros-locales)).

## Índice

- [Perfil y criterios](#perfil-y-criterios)
  - [Formato de profile.md](#formato-de-profilemd)
  - [Formato de criteria.yaml](#formato-de-criteriayaml)
  - [Comprobar el perfil y los criterios](#comprobar-el-perfil-y-los-criterios)
- [Ofertas](#ofertas)
  - [Formato de offers.yaml](#formato-de-offersyaml)
  - [Comparaciones de texto](#comparaciones-de-texto)
  - [Ofertas iguales](#ofertas-iguales)
  - [Seleccionar las ofertas](#seleccionar-las-ofertas)
- [Puntuación](#puntuación)
  - [Puntuar las ofertas](#puntuar-las-ofertas)
  - [Seleccionar y puntuar las ofertas](#seleccionar-y-puntuar-las-ofertas)
- [Configurar Ollama](#configurar-ollama)
- [Estado guardado de las ofertas](#estado-guardado-de-las-ofertas)
  - [Huella de la nota](#huella-de-la-nota)
  - [Marcas](#marcas)
- [Memoria de ofertas marcadas](#memoria-de-ofertas-marcadas)
- [Lectura de LinkedIn](#lectura-de-linkedin)
  - [Topes de la lectura](#topes-de-la-lectura)
  - [Paradas y fallos de la lectura](#paradas-y-fallos-de-la-lectura)
  - [Registro de la actividad](#registro-de-la-actividad)
- [Errores](#errores)
  - [Errores del perfil y los criterios](#errores-del-perfil-y-los-criterios)
  - [Errores de las ofertas](#errores-de-las-ofertas)
  - [Errores de la puntuación y de Ollama](#errores-de-la-puntuación-y-de-ollama)
  - [Errores de la base de datos y de las marcas](#errores-de-la-base-de-datos-y-de-las-marcas)
  - [Errores de la memoria](#errores-de-la-memoria)
  - [Errores de LinkedIn y del registro](#errores-de-linkedin-y-del-registro)

## Perfil y criterios

job-helper puntúa las ofertas frente a dos ficheros de la persona, en la raíz del repositorio:

- `profile.md`: el perfil en Markdown (resumen, experiencia, formación, stack, idiomas, qué busca, qué no quiere y ejemplos de ofertas).
- `criteria.yaml`: las búsquedas, los límites, las preferencias, las exclusiones, los idiomas aceptados, las indicaciones para el modelo, la rúbrica de puntuación y sus reglas.

Cada fichero se crea copiando su plantilla ([Empezar](../README.md#empezar)). La carga exige lo que traen las plantillas.

### Formato de profile.md

`profile.md` tiene las nueve secciones de nivel 2 de `profile.example.md`, con el mismo título, y dentro de Stack las subsecciones Dominado y En aprendizaje. Ninguna está vacía, repetida o de más, y Stack no tiene texto propio fuera de esas dos subsecciones.

### Formato de criteria.yaml

`criteria.yaml` tiene las claves y la anidación de `criteria.example.yaml`, con el tipo de cada valor. Los comentarios de la plantilla explican cada campo.

- Sin claves de más ni repetidas en un mismo mapa. La repetición cuenta también dentro de un mapa fusionado con `<<`. La propia clave `<<` puede aparecer más de una vez en un mapa, y redefinir una clave que aporta la fusión sí vale.
- Los textos no están vacíos.
- `posted_within` es `r` seguida de los segundos, un entero de 1 o más, como `r86400`.
- Listas de búsquedas, roles, lugares e idiomas no vacías.
- Límites de 1 o más. `limits.max_offers_opened_per_day`, el tope de ofertas abiertas en un mismo día ([Topes de la lectura](#topes-de-la-lectura)), es obligatoria; la plantilla trae 60. Sin la clave, la carga falla con `criteria.missing`, y con otro valor, con `criteria.invalid`.
- `fit_threshold` de 0 a 100.
- Salarios no negativos, con el rango deseado en orden.
- Pesos de la rúbrica no negativos que suman 100.
- Búsquedas planificadas (roles × lugares de cada búsqueda) que no superan `limits.max_searches`.

### Comprobar el perfil y los criterios

`build_check_profile_and_criteria` crea el caso de uso que carga el perfil y después los criterios. Sin argumentos usa `profile.md` y `criteria.yaml` de la raíz del repositorio; `profile_path` y `criteria_path` aceptan otras rutas. Si los dos ficheros son válidos, devuelve las búsquedas planificadas y `max_searches`, sin ningún texto de los ficheros:

```sh
uv run python -c "from job_helper.composition import build_check_profile_and_criteria; print(build_check_profile_and_criteria().execute())"
```

La carga para en el primer error y lanza `DomainError` con los códigos de [Errores del perfil y los criterios](#errores-del-perfil-y-los-criterios).

## Ofertas

### Formato de offers.yaml

Las ofertas de los ficheros locales están en `offers.yaml`, en la raíz del repositorio. La plantilla `offers.example.yaml` trae ofertas inventadas, una con todas las claves y otra solo con las obligatorias, que pasan las exclusiones de `criteria.example.yaml`. Sus comentarios explican cada clave.

El fichero es un YAML cuya raíz es una lista, que puede estar vacía. Cada elemento es una oferta, un mapa con estas claves:

- Obligatorias: `offer_id`, `url`, `title` y `company`, textos no vacíos, y `description`, un texto que puede estar vacío.
- Opcionales: `location`, `modality` (`remote`, `hybrid` u `onsite`), `seniority`, `salary_min` y `salary_max`, `contract_type`, `sector` y `required_languages` (lista de textos). Una clave opcional puede faltar o valer `null`.
- `salary_min` y `salary_max` son números no negativos sin separador de millares, como `32000` y no `32.000`, que YAML lee como 32.0. `salary_min` no es mayor que `salary_max`.

La carga para en el primer error y lanza `DomainError` con los códigos de [Errores de las ofertas](#errores-de-las-ofertas).

### Comparaciones de texto

Las comparaciones de texto ignoran mayúsculas, acentos y espacios de más. Un texto contiene un término si el término aparece como palabra o frase completa, sin una letra, un dígito o un guion bajo pegados a ninguno de sus lados: vetar «Java» no descarta «JavaScript», vetar «director» descarta «Senior Director», y «C++» o «24/7» coinciden con la misma regla.

### Ofertas iguales

Dos ofertas son la misma si coinciden, con las [comparaciones de texto](#comparaciones-de-texto), en una de estas reglas:

- El mismo `offer_id`.
- La misma `url`.
- A la vez el mismo `title`, `company` y `location`. Si a alguna de las dos le falta `location`, esta regla no se aplica.

La regla sirve para las duplicadas de la selección y para emparejar una oferta del fichero con una [guardada](#estado-guardado-de-las-ofertas).

### Seleccionar las ofertas

`build_select_offers` crea el caso de uso que carga los criterios y después las ofertas, y las separa en aceptadas y descartadas. Sin argumentos usa `offers.yaml` y `criteria.yaml` de la raíz del repositorio; `offers_path` y `criteria_path` aceptan otras rutas:

```sh
uv run python -c "from job_helper.composition import build_select_offers; print(build_select_offers().execute())"
```

Devuelve las ofertas aceptadas y, aparte, las descartadas, las dos en el orden del fichero. Cada oferta se identifica por `offer_id`, `url`, `title` y `company`. Cada descartada lleva todos los motivos que le aplican, cada uno con su código y su detalle: primero `duplicate` y después las exclusiones en el orden de la tabla. Hay un motivo por cada término o idioma que coincide, en el orden de los criterios o de la oferta.

De las [ofertas iguales](#ofertas-iguales) se conserva la primera; cada repetición se descarta con `duplicate`, además de los motivos de exclusión que le apliquen.

| Motivo | Descarta la oferta si | Detalle |
| --- | --- | --- |
| `duplicate` | Repite una oferta que aparece antes en el fichero. | El `offer_id` de la primera oferta del fichero con la que coincide, aunque esa también esté descartada. |
| `seniority` | `seniority` contiene un término de `exclusions.seniority`. | El término, tal como está en los criterios. |
| `modality` | Su modalidad está en `exclusions.modalities`. | La modalidad. |
| `hybrid_location` | `exclusions.hybrid_outside_preferred_locations` es `true`, la oferta es híbrida y su `location` no contiene ninguna ciudad de `preferences.hybrid_locations`. | Ninguno. |
| `salary` | `exclusions.salary_below_minimum` es `true` y `salary_max` es menor que `preferences.salary.minimum`. | Ninguno. |
| `title_word` | `title` contiene un término de `exclusions.title_words`. | El término, tal como está en los criterios. |
| `description_word` | `description` contiene un término de `exclusions.description_words`. | El término, tal como está en los criterios. |
| `sector` | `sector` contiene un término de `exclusions.sectors`. | El término, tal como está en los criterios. |
| `contract_type` | `contract_type` contiene un término de `exclusions.contract_types`. | El término, tal como está en los criterios. |
| `language` | Un idioma de `required_languages` no es igual a ninguno de `accepted_languages`. | El idioma, tal como está en la oferta. |

Si falta el dato que una exclusión necesita, esa exclusión no descarta la oferta:

- `seniority`, `modality`, `sector` o `contract_type` sin valor.
- Oferta híbrida sin `location`.
- `salary_max` sin valor, aunque haya `salary_min`.
- `required_languages` vacía.

Una lista de exclusión vacía no descarta nada. Con la exclusión de híbridas activa y `preferences.hybrid_locations` vacía, se descarta toda oferta híbrida con `location`. Los datos que traen las ofertas leídas de LinkedIn están en [Lectura de LinkedIn](#lectura-de-linkedin).

## Puntuación

### Puntuar las ofertas

`build_score_offers` crea el caso de uso que carga el perfil, los criterios y las ofertas, en ese orden, y pide a un modelo local de Ollama una nota para cada oferta. Sin argumentos usa `profile.md`, `criteria.yaml` y `offers.yaml` de la raíz del repositorio; `profile_path`, `criteria_path` y `offers_path` aceptan otras rutas:

```sh
uv run python -c "from job_helper.composition import build_score_offers; print(build_score_offers().execute())"
```

La entrada son ofertas ya seleccionadas: la puntuación no aplica las exclusiones ni quita duplicadas, y puntúa cada oferta del fichero en su orden, también las repetidas. Para descartar antes de puntuar está [Seleccionar y puntuar las ofertas](#seleccionar-y-puntuar-las-ofertas). `limits.max_offers_opened` no la limita. Sin ofertas, devuelve los dos grupos vacíos sin llamar al modelo. Ni `build_score_offers` ni `build_select_offers` leen ni escriben la base de datos.

**La petición al modelo.** Para cada oferta, el modelo da una nota entera de 0 a 100 y un motivo breve a cada aspecto de la rúbrica: `role_fit`, `stack_fit`, `seniority`, `modality_and_location`, `salary` y `company_and_sector`.

- La petición lleva el perfil, la oferta, los roles de `searches`, `preferences`, `model_guidance.penalize`, `rules.missing_data_does_not_penalize` y qué mide cada aspecto. No lleva los pesos ni `fit_threshold`.
- De las búsquedas solo van los roles, cada uno una vez y en el orden en que aparece por primera vez. `role_fit` mide el parecido del puesto con esos roles y con lo que busca la persona en su perfil.
- Las modalidades de `preferences` llegan numeradas de más a menos preferida, en el orden de `criteria.yaml`.
- El modelo trabaja con temperatura 0, con un contexto de 8192 tokens y con la forma de la respuesta fijada por un esquema JSON.

**El total.** El total de una oferta es la suma de peso × nota de cada aspecto, dividida entre 100: queda entre 0 y 100 y no se redondea. Un aspecto con peso 0 se puntúa y no suma. Las mejores son las ofertas con total mayor o igual que `limits.fit_threshold`, de mayor a menor total y, a igual total, en el orden del fichero. Son como mucho 5, un límite fijo que no se configura, y pueden ser menos o ninguna.

**El resultado.** `execute()` devuelve `ScoredOffers`, con dos grupos y sin copiar el perfil ni los criterios:

- `best`: las mejores. Cada una lleva `offer_id`, `url`, `title`, `company`, `total` y `aspects`, con `aspect` (la clave), `score` y `reason` por aspecto, en el orden de la rúbrica.
- `unscored`: las ofertas no puntuadas, en el orden del fichero. Cada una lleva `offer_id`, `url`, `title`, `company` y `code`, el código `score.*` del último fallo.

**Reintento y fallos.**

- Si la respuesta del modelo para una oferta no es válida, se pide otra vez, una sola vez. Si la segunda también falla, la oferta pasa a `unscored` y se sigue con la siguiente; los errores `score.*` no salen como excepción.
- Los errores `model.*` detienen la ejecución sin reintento ni resultado parcial, también si aparecen en la segunda petición.
- Un error de carga de `profile.md`, `criteria.yaml` u `offers.yaml` sube antes de llamar al modelo.
- Cualquier otro fallo sube sin traducir.

Los códigos están en [Errores de la puntuación y de Ollama](#errores-de-la-puntuación-y-de-ollama).

### Seleccionar y puntuar las ofertas

`build_select_and_score_offers` crea el caso de uso que selecciona y puntúa en una sola ejecución; es el que usa el notebook. Acepta las mismas rutas que `build_score_offers` (`profile_path`, `criteria_path` y `offers_path`, con los mismos valores por defecto) y lee la [configuración de Ollama](#configurar-ollama). Además guarda el estado de las ofertas en `data/offers.sqlite3`; `database_path` acepta otra ruta ([Estado guardado de las ofertas](#estado-guardado-de-las-ofertas)):

```sh
uv run --env-file .env python -c "from job_helper.composition import build_select_and_score_offers; print(build_select_and_score_offers().execute())"
```

Pasos de la ejecución:

1. Carga el perfil, los criterios y las ofertas, en ese orden, y después las ofertas guardadas.
2. Separa las ofertas como [Seleccionar las ofertas](#seleccionar-las-ofertas) y descarta también las que la persona ha marcado.
3. Solo pide nota al modelo para las aceptadas que no tienen una nota guardada que valga: una descartada no se puntúa. Sin ofertas que puntuar, no llama al modelo. La petición, el total, el reintento y los errores son los de [Puntuar las ofertas](#puntuar-las-ofertas); con la memoria arrancada, la petición lleva además las ofertas marcadas parecidas ([Memoria de ofertas marcadas](#memoria-de-ofertas-marcadas)).
4. Reparte las puntuadas: las mejores siguen la misma regla de `limits.fit_threshold` y del máximo de 5, y el resto queda fuera con su motivo.

`execute()` devuelve `SelectedAndScoredOffers`, con `memory_available` y cuatro grupos. `memory_available` es `False` si la memoria no respondió en esa ejecución. Cada oferta del fichero está en exactamente uno de los grupos, también las duplicadas:

- `best`: las mejores, con los campos de `best` de `ScoredOffers`.
- `left_out`: las puntuadas que quedan fuera, de mayor a menor total y, a igual total, en el orden del fichero. Llevan los mismos campos que `best` y `reason`: `below_threshold` si su total no llega a `limits.fit_threshold`, o `best_limit` si llega pero ya hay 5 mejores.
- `rejected`: las descartadas, en el orden del fichero, con `offer_id`, `url`, `title`, `company` y todos sus motivos, cada uno con su código y su detalle, como en `SelectOffers`. Una oferta marcada lleva primero el motivo de su marca, `applied` o `not_interested`, sin detalle, y después los de exclusión.
- `unscored`: las aceptadas que no se pudieron puntuar, en el orden del fichero, con los campos de `unscored` de `ScoredOffers`.

## Configurar Ollama

| Variable | Qué fija | Valor por defecto |
| --- | --- | --- |
| `OLLAMA_MODEL` | El modelo de Ollama que puntúa. | `llama3.2` |
| `OLLAMA_BASE_URL` | La dirección del servidor de Ollama, local o remoto. Un servidor remoto recibe el perfil y las ofertas ([Privacidad](../README.md#privacidad)). | `http://localhost:11434` |

`build_score_offers`, `build_select_and_score_offers`, `build_mark_offer`, `build_unmark_offer` y `build_read_and_select_linkedin_offers` leen las dos variables del entorno del proceso al crear el caso de uso; el argumento `environ` acepta otro mapa. Si una falta, está vacía o solo tiene espacios, vale su valor por defecto; los espacios alrededor de un valor se quitan.

El notebook carga `.env` por su cuenta. Fuera de él, `uv run` carga los valores de `.env` con `--env-file`; también se pueden dar delante del comando:

```sh
uv run --env-file .env python -c "from job_helper.composition import build_score_offers; print(build_score_offers().execute())"
OLLAMA_MODEL=llama3.2 uv run python -c "from job_helper.composition import build_score_offers; print(build_score_offers().execute())"
```

**Forma de `OLLAMA_BASE_URL`.**

- Una dirección `http` o `https` con host y, si lleva puerto, un entero de 1 a 65535. No lleva ruta, aunque admite una `/` final.
- Sin puerto, el cliente de Ollama usa el 80 con `http` y el 443 con `https`. Ollama escucha por defecto en el 11434, así que una dirección local lleva `:11434`, como `http://localhost:11434`.
- Puede llevar usuario y contraseña. Si contienen `/`, `?` o `#`, van codificados como `%2F`, `%3F` y `%23`, porque sin codificar dejan su `@` fuera del host.
- Una consulta o un fragmento sin `@`, como `?x=1`, se acepta, pero el cliente de Ollama lo descarta al leer la dirección: las peticiones salen sin consulta ni fragmento.
- La dirección no se completa ni se cambia por otra, tampoco por la de `OLLAMA_HOST`.

`build_score_offers` y `build_select_and_score_offers` fallan con `model.invalid` al crear el caso de uso, antes de llamar al modelo, en los casos de abajo. `build_mark_offer` y `build_unmark_offer` no comprueban la dirección y no lanzan `model.invalid`. `build_read_and_select_linkedin_offers` la comprueba después de abrir Chrome y leer LinkedIn, al pasar lo leído a la selección. La dirección no es válida en estos casos:

- La dirección no tiene esquema, como `localhost:11434`, o tiene otro.
- No tiene host.
- El puerto no es válido.
- Lleva una ruta, como `/api`.
- Tiene un `@` en la consulta o en el fragmento.

**Límites de espera.** Cada petición espera como mucho 10 segundos para conectar con Ollama y 300 segundos seguidos sin recibir datos; una respuesta que sigue llegando no se corta. Los dos límites son fijos y no se configuran. Si el modelo no está cargado en Ollama, la espera de la carga cuenta dentro de los 300 segundos: un modelo que tarda más en cargar y empezar a responder detiene la ejecución con `model.unreachable`.

## Estado guardado de las ofertas

`build_select_and_score_offers` y la celda de LinkedIn guardan el estado de las ofertas en la base de datos SQLite `data/offers.sqlite3`, la ruta de `DATABASE_PATH` en `job_helper.composition`.

- La carpeta y el fichero se crean en la primera ejecución con ofertas. Con el fichero de ofertas vacío, la ejecución no crea ni cambia la base de datos.
- Crear el caso de uso no toca el disco. Una base de datos que no existe, o una base de datos SQLite vacía, cuenta como una sin ofertas guardadas.
- La base de datos lleva la versión 2 del esquema. Una de la versión 1, sin la columna `description`, se migra al abrirla: se añade la columna y la versión nueva en una sola transacción, y las ofertas que ya tenía quedan sin descripción hasta que vuelven a verse en el fichero. Otra versión es `store.malformed`.

**Qué se guarda.** De cada oferta se guardan `offer_id`, `url`, `title`, `company`, `location` y `description`, su estado, su marca, la fecha en que se vio por primera vez y la de la última, y, si se puntuó, su nota: el total, la nota y el motivo de cada aspecto y la [huella](#huella-de-la-nota) de lo que se usó para puntuarla. No se guarda el texto del perfil ni de los criterios. Los motivos de cada aspecto los escribe el modelo y pueden citar datos del perfil o de la oferta.

**Estados.** Al terminar cada ejecución, cada oferta del fichero que no es una duplicada tiene uno de estos estados. Una oferta guardada que no está en el fichero conserva lo que tenía.

| Estado | La oferta |
| --- | --- |
| `rejected` | Se descarta, por una exclusión o por su marca. |
| `scored` | Tiene nota en esa ejecución, pedida al modelo o reutilizada. |
| `seen` | Se acepta pero no se pudo puntuar: la respuesta del modelo falló dos veces con `score.*`. |

La ejecución guarda todo al final, en una sola transacción. Si para con un error de carga, de la base de datos o `model.*`, la base de datos queda como estaba.

**Emparejar con las guardadas.** Una oferta del fichero es una oferta guardada si las dos son [ofertas iguales](#ofertas-iguales).

- La oferta guardada conserva su primera fecha y su marca; su última fecha pasa a ser la del día de la ejecución y sus datos básicos, los del fichero.
- Una oferta sin coincidencia se guarda como nueva, con las dos fechas iguales a la del día de la ejecución y sin marca.
- Si la oferta del fichero coincide con varias guardadas, cuenta la primera que se guardó.
- Cada oferta guardada corresponde como mucho a una del fichero, la primera en el orden del fichero: una oferta posterior que solo coincide con guardadas ya asignadas se guarda como nueva.
- Una oferta descartada como `duplicate` no se busca entre las guardadas ni se guarda: la representa la primera del fichero con la que coincide. Si su `offer_id` es distinto del de esa primera, no queda en la base de datos.

**Orden de los fallos.** `build_select_and_score_offers` lee la base de datos después de cargar `profile.md`, `criteria.yaml` y `offers.yaml`, así que un error de carga de esos ficheros sube antes, y `store.malformed` sube antes de llamar al modelo. Los códigos están en [Errores de la base de datos y de las marcas](#errores-de-la-base-de-datos-y-de-las-marcas).

**Empezar de cero.** Se borra la base de datos; con ella se pierden las marcas y las notas guardadas, y la ejecución siguiente la crea de nuevo:

```sh
rm data/offers.sqlite3
```

### Huella de la nota

Si la nota guardada de una oferta aceptada tiene la misma huella que la de la ejecución, la oferta usa esa nota sin pedirla al modelo.

- La huella cambia si cambia cualquier dato de la oferta, del perfil o de los criterios, o el modelo (`OLLAMA_MODEL`).
- También cambia si cambian las ofertas parecidas que llegan al modelo: su `offer_id` y su marca ([Memoria de ofertas marcadas](#memoria-de-ofertas-marcadas)). Sin parecidas, la huella no lleva ese dato y coincide con la de una nota pedida sin memoria.
- La dirección de Ollama no forma parte de ella.

Con otra huella, la oferta se puntúa de nuevo y la nota nueva sustituye a la guardada. Si no se puede puntuar de nuevo, su estado pasa a `seen` y la nota guardada se conserva, sin reutilizarse mientras su huella no coincida. Una oferta descartada o marcada también conserva su nota guardada: si vuelve a competir y la huella coincide, se reutiliza.

### Marcas

Qué significa cada marca y cómo se marca desde el notebook está en [Marcar ofertas](../README.md#marcar-ofertas).

`build_mark_offer` crea el caso de uso que pone la marca, o la cambia por la nueva, y `build_unmark_offer` el que la quita; los dos aceptan `database_path`:

```sh
uv run python -c "from job_helper.composition import build_mark_offer; print(build_mark_offer().execute(offer_id='<offer_id>', mark='not_interested'))"
uv run python -c "from job_helper.composition import build_unmark_offer; print(build_unmark_offer().execute(offer_id='<offer_id>'))"
```

- La oferta se identifica por su `offer_id`, el que muestran las listas del notebook. El `offer_id` se compara con las [comparaciones de texto](#comparaciones-de-texto); si coincide con varias guardadas, se marca la primera que se guardó.
- Una descartada como `duplicate` se marca con el `offer_id` de la primera con la que coincide, el que aparece como detalle de `duplicate`. Con su propio `offer_id`, si es distinto, marcarla da `mark.unknown`.
- Los dos devuelven `OfferMarkSummary`, con `offer_id`, `url`, `title`, `company`, `mark` (la marca resultante o `None`) y `memory_updated`, `False` si la marca se guardó pero la memoria no respondió.
- Quitar la marca a una oferta sin marca no cambia nada.
- Marcar o desmarcar cambia solo la marca: el estado, las fechas, los datos y la nota guardados quedan como estaban.
- `build_mark_offer` comprueba la marca antes de leer la base de datos.

Una marca puesta, cambiada o quitada mientras corre una ejecución de `build_select_and_score_offers`:

- Se conserva: al terminar, esa ejecución guarda todo salvo la marca de las ofertas que ya estaban guardadas.
- Cuenta desde la ejecución siguiente, porque la ejecución en curso decide con la marca que leyó al empezar.
- Hasta esa ejecución siguiente, el estado guardado de la oferta puede no corresponder a su marca.

## Memoria de ofertas marcadas

La memoria guarda las ofertas marcadas como `applied` o `not_interested` y, al seleccionar y puntuar, da al modelo las marcadas que más se parecen a cada oferta. Es opcional: sin ella, la petición al modelo no lleva parecidas. Se arranca con los comandos de [Empezar](../README.md#empezar).

**Servicios.**

- `docker-compose.yml` solo levanta Qdrant, en el proyecto `job-helper` y el contenedor `job-helper-qdrant`, con la versión fijada y la telemetría desactivada. Lo publica en `127.0.0.1:6334`; el 6334 no choca con otro Qdrant que ya use el 6333.
- La dirección de Qdrant (`QDRANT_URL` en `job_helper.composition`) y el modelo de embeddings, `nomic-embed-text`, son fijos.
- Ollama sigue nativo y calcula los embeddings en la dirección de `OLLAMA_BASE_URL`.
- `docker compose down` para Qdrant y conserva los datos.

**Qué guarda.** De cada oferta marcada, la memoria guarda el título, la empresa, la ubicación, la descripción, la marca y el `offer_id`; nada del perfil ni de los criterios. Qdrant guarda sus datos en `data/qdrant/` y Mem0 sus ficheros en `data/mem0/` (`MEMORY_DATA_PATH`). Mem0 lleva el historial de cambios en memoria, no en disco: quitar la marca saca la oferta de Qdrant y su texto no queda en `data/mem0/`. Qué sale del ordenador está en [Privacidad](../README.md#privacidad).

**Cuándo cambia.** Marcar una oferta la guarda en la memoria o le cambia la marca; quitar la marca la saca. Al empezar cada ejecución, `build_select_and_score_offers` y la celda de LinkedIn ponen la memoria al día con la base de datos: entran las ofertas marcadas que faltan o tienen otra marca y salen las guardadas en la memoria que no tienen marca en la base de datos.

**Ofertas parecidas.** Para cada aceptada, la ejecución busca en la memoria las marcadas más parecidas:

- Por encima de un umbral de similitud fijo, 0,7 (`SIMILARITY_THRESHOLD` del adaptador).
- Sin la propia oferta.
- Como mucho 3, de más a menos parecida.

La petición al modelo añade la marca, el título y la empresa de cada una; la descripción no llega al modelo. Sin parecidas, la petición no cambia. Las parecidas entran en la [huella de la nota](#huella-de-la-nota): si una marca nueva cambia las parecidas de una oferta, se puntúa de nuevo.

**Sin memoria.** Si no hay conexión con Qdrant, o si Ollama no calcula un embedding porque no responde o no tiene `nomic-embed-text`, la memoria falla con `memory.unreachable` y los casos de uso siguen sin ella:

- `build_select_and_score_offers` puntúa sin parecidas, no vuelve a llamar a la memoria en esa ejecución y devuelve `memory_available` en `False`.
- `build_mark_offer` y `build_unmark_offer` guardan la marca en la base de datos y devuelven `memory_updated` en `False`; la ejecución siguiente con Qdrant arrancado pone la memoria al día.
- Quitar la marca a una oferta sin marca no llama a la memoria.
- Otro fallo de Mem0 o de Qdrant sube sin traducir.

**Borrar la memoria.** Se para Qdrant y se borran sus dos carpetas:

```sh
docker compose down
rm -rf data/qdrant data/mem0
```

Las marcas siguen en `data/offers.sqlite3`: con Qdrant arrancado, la ejecución siguiente vuelve a guardar en la memoria las ofertas marcadas. Para que no vuelvan, se quitan antes sus marcas o se borra también la base de datos.

## Lectura de LinkedIn

El caso de uso `ReadLinkedInOffers` lee las ofertas a través del puerto `OfferBoard`, que busca y abre ofertas, y anota cada paso en el [registro de actividad](#registro-de-la-actividad). `ChromeOfferBoard` implementa el puerto con Google Chrome y el perfil de Chrome del proyecto. Los límites que sigue la lectura están en [Límites del uso de LinkedIn](../README.md#límites-del-uso-de-linkedin).

| Operación | Qué hace |
| --- | --- |
| `search` | Busca con los filtros de la búsqueda planificada, con una sola navegación, comprueba la sesión, la verificación y el captcha, espera a que la página pinte los resultados y devuelve las tarjetas completas de la primera página, una sola por `offer_id`: la primera en el orden de la página. |
| `open_offer` | Abre la oferta con una sola navegación y las mismas comprobaciones, espera a que la página pinte la descripción y lee su detalle. |

Qué lee `search` de la página:

- LinkedIn redirige la dirección de búsqueda a su buscador `/jobs/search-results`, y `search` lee esa página. Sus clases son códigos generados que cambian, así que la tarjeta y la cabecera se reconocen por su rol, sus atributos y la posición de sus párrafos.
- La espera acaba cuando aparece una tarjeta o la cabecera de resultados, con un tiempo máximo fijo (`SEARCH_WAIT_MS`). Si no aparecen, la espera no falla y `search` decide con lo que haya en la página.
- Cada tarjeta es un `div` con rol de botón cuyo `componentkey` empieza por `job-card-component-ref-`. El identificador de la oferta sale del `componentkey` solo si el valor entero es `job-card-component-ref-` seguido de dígitos, y es esos dígitos; con cualquier otro valor la tarjeta no tiene identificador. La URL de la oferta se forma con él.
- Los párrafos de la tarjeta dan, en este orden, el título, la empresa y el lugar. El título sale del texto visible de su párrafo, sin la marca de oferta verificada. El lugar es `None` si la tarjeta no lo trae.
- Una tarjeta sin identificador, título o empresa no está completa y no se devuelve. Solo se reconoce este formato de tarjeta: una página con el formato anterior no da tarjetas completas.

Si no hay ninguna tarjeta completa, `search` mira la cabecera de resultados (`componentkey` `searchResultsHeaderComponent`). Si su primer número es 0, la búsqueda no tiene resultados y devuelve una tupla vacía. Esta regla es defensiva: no se ha visto en una página real, donde una palabra clave inventada sigue mostrando «99+ results» y tarjetas. Cualquier otra página sin tarjetas completas (cabecera con un número mayor, cabecera sin número o página sin cabecera) falla con `linkedin.malformed`.

**Nota.** LinkedIn puede reescribir la búsqueda, por ejemplo con otro lugar o con un filtro de salario (`f_SAL`) que no sale de `criteria.yaml`, y puede rellenar los resultados con ofertas que no casan con la palabra clave. `search` no compara la dirección final ni los filtros de la página con la búsqueda planificada: lee los resultados tal como los sirve LinkedIn, y son la selección y la puntuación las que filtran.

Qué lee `open_offer` de la página:

- El título, del `<title>` de la página, porque la página no publica un `h1` ni clases estables.
- La empresa y la descripción.
- El lugar, la modalidad y el tipo de contrato, o `None` si la página no los muestra.
- La modalidad sale de una etiqueta de la página cuyo texto entero es una de las palabras de `MODALITY_WORDS` (`remoto`, `remote`, `híbrido`, `hibrido`, `hybrid`, `presencial`, `on-site` u `onsite`), sin distinguir mayúsculas. Si ninguna etiqueta es solo una de esas palabras, la modalidad es `None`, como con «Semipresencial» o «Híbrido (2 días remoto)».
- Seniority y sector no se leen, porque la página no los publica, y quedan en `None`. Por eso `exclusions.seniority` y `exclusions.sectors` no descartan las ofertas de LinkedIn.
- El sueldo y los idiomas no se leen.

Si falta el identificador en la URL o un dato obligatorio (título, empresa o descripción), `open_offer` falla con `offer.invalid` y la lectura salta esa oferta ([Paradas y fallos de la lectura](#paradas-y-fallos-de-la-lectura)). Los tests prueban el caso de uso con un portal simulado.

**Orden de la lectura.**

1. Carga `criteria.yaml`.
2. Hace las búsquedas planificadas en el orden de los criterios: por cada búsqueda de `searches`, cada rol en su orden y, por cada rol, cada lugar en su orden. Una búsqueda sin resultados cuenta, y la lectura sigue con la siguiente.
3. Antes de abrir una tarjeta, la descarta sin anotarla ni gastar topes si el título lleva una palabra de `exclusions.title_words` (`title_word`) o si la oferta ya está guardada (`already_saved`). Solo esos dos motivos descartan antes de abrir, porque la tarjeta no trae modalidad, seniority ni tipo de contrato: una oferta abierta, que ya gastó su intento, puede quedar descartada después en la selección, por ejemplo por su modalidad.
4. Abre en orden la URL de cada tarjeta que queda. Una URL que ya abrió en la ejecución no la abre otra vez ni la cuenta; la comparación es exacta.

`execute` devuelve `LinkedInReading`, con `offers` (las ofertas leídas, en orden), `searches` y `offers_opened` (los intentos de la ejecución) y `stop` (el motivo de la parada, o `None` si no la hubo). Los motivos son `max_searches`, `max_offers_opened`, `max_offers_opened_per_day`, `captcha`, `verification`, `interrupted` y `error`; los dos últimos solo quedan en el registro, porque la lectura sube sin devolver resultado.

### Topes de la lectura

Tres claves de `limits` en `criteria.yaml` fijan los topes:

| Tope | Qué limita |
| --- | --- |
| `max_searches` | Los intentos de búsqueda de una ejecución. |
| `max_offers_opened` | Los intentos de abrir una oferta en una ejecución. |
| `max_offers_opened_per_day` | Las ofertas abiertas en el día: las que el registro anota con la fecha del día más las de la ejecución. |

Qué cuenta como intento:

- Cada búsqueda y cada apertura de una oferta es un intento y cuenta, también si falla.
- El puerto no reintenta por su cuenta, así que cada reintento es una llamada más y cuenta como otro intento.
- La lectura anota el intento en el registro antes de hacerlo.

Cuándo para un tope:

- Un tope detiene la lectura cuando impide el siguiente intento. La lectura termina entonces con normalidad: devuelve lo leído y el motivo de la parada, que es el nombre del tope.
- El diario se mira antes que los de la ejecución: si los dos impiden el mismo intento, el motivo es `max_offers_opened_per_day`.
- Con el tope diario agotado al empezar, la ejecución no busca ni abre ninguna oferta. Si se agota durante la lectura, también la corta, con el motivo `max_offers_opened_per_day`.
- Si la ejecución acaba justo en un tope sin más intentos pendientes, no hay parada.
- El tope diario y los de la ejecución son independientes y la carga de los criterios no los compara; sí impide planificar más búsquedas que `limits.max_searches` (`criteria.budget`).

### Paradas y fallos de la lectura

- **Captcha o verificación.** El puerto lanza `DomainError` con `linkedin.captcha` o `linkedin.verification`. La lectura se detiene al instante, sin ningún intento más, y devuelve lo leído con el motivo `captcha` o `verification`; el error no sale del caso de uso. Si el aviso llega al abrir una oferta, esa oferta no está en lo leído, pero su intento cuenta.
- **Oferta inválida.** Si `open_offer` falla con `offer.invalid`, la lectura salta esa oferta: anota `offer_skipped` con su URL, sigue con la tarjeta siguiente y conserva lo ya leído. La oferta saltada no entra en `offers`, no cambia `stop` y su intento cuenta en `offers_opened` y en los topes. Solo se salta el `offer.invalid` de `open_offer`.
- **Página de resultados no reconocida.** Si `search` falla con `linkedin.malformed`, la lectura anota la parada con el motivo `error` y el error sube sin cambios, como en «Otro error».
- **Interrupción.** Una interrupción manual (`KeyboardInterrupt`) anota la parada con el motivo `interrupted` y sigue subiendo.
- **Otro error.** El `offer.invalid` de una búsqueda y cualquier otro error, también un `DomainError` del puerto con otro código, anota la parada con el motivo `error` y sube sin cambios.

### Registro de la actividad

La lectura anota sus eventos en el fichero de texto UTF-8 `data/linkedin_activity.log`, la ruta de `ACTIVITY_LOG_PATH` en `job_helper.composition`. Crear el adaptador `TextActivityLog` no toca el disco; la primera escritura crea la carpeta y el fichero, y un registro que no existe cuenta como uno sin eventos.

Cada evento ocupa una línea, en el orden en que ocurren, y se escribe cuando ocurre, no al final:

| Evento | Cuándo |
| --- | --- |
| `start` | Al empezar, después de cargar los criterios, leer el registro y cargar las ofertas guardadas. |
| `search` | Antes de cada búsqueda. |
| `offer_opened` | Antes de abrir cada oferta. |
| `offer_skipped` | Después de `offer_opened`, si la oferta falla con `offer.invalid` y se salta. |
| `stop` | Si la lectura para, con su motivo. |
| `end` | Al terminar, también después de una parada, una interrupción o un error. |

Cada línea tiene la forma `AAAA-MM-DD HH:MM:SS evento`, con la fecha y la hora del reloj que recibe el caso de uso, al segundo. Ese reloj da la hora local del ordenador, porque con ella se decide qué líneas son del día en el recuento diario. La línea de `offer_opened` y la de `offer_skipped` añaden la URL de la oferta, y la de `stop`, su motivo, separados por un espacio:

```text
2026-12-08 10:15:02 start
2026-12-08 10:15:02 search
2026-12-08 10:15:05 offer_opened https://www.linkedin.com/jobs/view/1001/
2026-12-08 10:15:09 offer_opened https://www.linkedin.com/jobs/view/1002/
2026-12-08 10:15:10 offer_skipped https://www.linkedin.com/jobs/view/1002/
2026-12-08 10:15:12 offer_opened https://www.linkedin.com/jobs/view/1003/
2026-12-08 10:15:15 stop max_offers_opened
2026-12-08 10:15:15 end
```

- El registro no copia el perfil, los criterios, los datos de las ofertas salvo su URL, ni las respuestas del modelo.
- Una URL vacía o con espacios o saltos de línea no cabe en una línea: el evento falla con `activity.invalid`, y la lectura anota la parada con el motivo `error` y sube.
- Una última línea sin salto de línea final se lee igual, y la escritura siguiente añade antes el salto que falta.

**Recuento diario.** Sale del registro: al empezar, la lectura cuenta las líneas `offer_opened` con la fecha del día (`offer_skipped` no suma); las de otros días no cuentan. Borrar el registro, o sus líneas del día, reinicia ese recuento.

**Orden de los fallos.** Un error de carga de `criteria.yaml` sube antes de leer el registro, y `activity.malformed` y `store.malformed` suben antes de anotar `start`: en los tres casos el registro no cambia. Otro fallo del sistema de ficheros al leer o escribir el registro, como la falta de permiso o una carpeta en su ruta, sube sin traducir. Los códigos están en [Errores de LinkedIn y del registro](#errores-de-linkedin-y-del-registro).

## Errores

Los fallos esperados son `DomainError`, que se importa de `job_helper.application`. Cada error lleva:

- `code`: el código de las tablas siguientes.
- `kind`: la categoría, `VALIDATION`, `NOT_FOUND`, `CONFLICT` o `UNAVAILABLE`. `UNAVAILABLE` es la de un servicio que no responde y la de los avisos de LinkedIn (sesión sin iniciar, captcha o verificación).
- `source`: en los errores de carga, la ruta del fichero tal como se pasó. Cada tabla dice cuándo es otra cosa; en `model.invalid`, `score.*`, `mark.*` y `activity.invalid` va vacío.
- `field`: el campo, como `limits.max_searches` o `searches[0].modality`, el título de la sección del perfil, el aspecto, la columna de la base de datos o la variable de entorno.

Reglas comunes:

- El texto del error nombra el fichero, el campo si lo hay y el código.
- Los mensajes no copian los valores de los ficheros, el texto de las secciones del perfil, los datos de las ofertas, ningún valor de la base de datos, ninguna línea del registro ni la respuesta del modelo.
- El error que traduce un fallo conserva su causa, salvo `model.invalid`: esa causa podría copiar la dirección, con su usuario y su contraseña.
- Un fallo que no tiene código, como la falta de permiso en el sistema de ficheros, no es un `DomainError`: sube como el error técnico de Python.

### Errores del perfil y los criterios

La carga para en el primer error. En `not_found` y `malformed`, `field` está vacío. El título de una sección y la clave que sobra o se repite sí aparecen, en `profile.unexpected` y `criteria.unexpected`.

| Código | Cuándo |
| --- | --- |
| `profile.not_found`, `criteria.not_found` | El fichero no existe o es una carpeta. |
| `profile.malformed`, `criteria.malformed` | El fichero no se puede leer como UTF-8, o los criterios no son un YAML con un mapa en la raíz. |
| `profile.missing`, `criteria.missing` | Falta una sección o una clave. |
| `profile.empty` | Una sección está vacía. |
| `profile.unexpected`, `criteria.unexpected` | Sobra o se repite una sección, Stack tiene texto propio, o sobra o se repite una clave. |
| `criteria.invalid` | Un valor no tiene el tipo esperado, está vacío o fuera de rango. |
| `criteria.order` | El rango de salario deseado empieza por el valor mayor. |
| `criteria.total` | Los pesos de la rúbrica no suman 100. |
| `criteria.budget` | Las búsquedas planificadas superan `limits.max_searches`. |

### Errores de las ofertas

La carga de `offers.yaml` para en el primer error. `field` es la posición en la lista seguida de la clave, como `[2].salary_min`, o solo la posición, como `[2]`, si el elemento no es un mapa; en `offer.not_found` y `offer.malformed` está vacío. La clave que sobra o se repite sí aparece en `field`. Los errores de `criteria.yaml` son los de [Errores del perfil y los criterios](#errores-del-perfil-y-los-criterios).

| Código | Cuándo |
| --- | --- |
| `offer.not_found` | El fichero no existe o es una carpeta. |
| `offer.malformed` | El fichero no se puede leer como UTF-8, no es YAML, está vacío o su raíz no es una lista. |
| `offer.missing` | Falta una clave obligatoria. |
| `offer.unexpected` | Sobra o se repite una clave. |
| `offer.invalid` | Un valor no tiene el tipo esperado, un texto distinto de `description` está vacío, un salario es negativo o un elemento no es un mapa. `ChromeOfferBoard.open_offer` también la lanza si falta el identificador de la oferta en la URL (`field` `offer_id`) o el título, la empresa o la descripción (`field` `title`, `company` o `description`), con `source` vacío; `ReadLinkedInOffers` salta esa oferta y anota `offer_skipped`. |
| `offer.order` | `salary_min` es mayor que `salary_max`. |

### Errores de la puntuación y de Ollama

| Código | `kind` | Cuándo | `source` y `field` |
| --- | --- | --- | --- |
| `score.malformed` | `VALIDATION` | La respuesta no es texto o no es JSON, también si trae texto alrededor del JSON. | Vacíos. |
| `score.missing` | `VALIDATION` | Falta un aspecto, o su nota o su motivo. | `field`: el aspecto, o el aspecto y la clave, como `salary.score`. |
| `score.unexpected` | `VALIDATION` | Sobra una clave. | `field`: el aspecto que la contiene, o vacío si sobra en la raíz. El nombre de la clave no aparece. |
| `score.invalid` | `VALIDATION` | La respuesta es JSON pero no es un objeto, como `[]`; un aspecto no es un objeto; una nota no es un entero de 0 a 100 (también un decimal o un número entre comillas), o un motivo no es texto o está vacío. | `field`: vacío si la respuesta no es un objeto, el aspecto si el aspecto no es un objeto, o el aspecto y la clave, como `salary.reason`. |
| `model.unreachable` | `UNAVAILABLE` | Ollama no responde en la dirección configurada, no contesta dentro del límite de espera de [Configurar Ollama](#configurar-ollama) o corta la respuesta antes de terminarla. | `source`: la dirección, sin usuario ni contraseña. |
| `model.not_installed` | `NOT_FOUND` | El modelo no está instalado en Ollama. | `source`: el modelo. |
| `model.invalid` | `VALIDATION` | `OLLAMA_BASE_URL` no tiene una forma válida. | `field`: `OLLAMA_BASE_URL`. La dirección no aparece. |

### Errores de la base de datos y de las marcas

Los mensajes no copian el `offer_id`, la marca ni ningún valor de la base de datos. Otro fallo de SQLite o del sistema de ficheros, como una base de datos bloqueada por otro proceso o la falta de permiso, sube sin traducir.

| Código | `kind` | Cuándo | `source` y `field` |
| --- | --- | --- | --- |
| `store.malformed` | `VALIDATION` | El fichero no es una base de datos SQLite o está dañado, su versión de esquema no es la esperada, la tabla no tiene las columnas esperadas o un valor guardado no tiene la forma esperada: `offer_id`, `url`, `title`, `company`, `location` o `description` que no son texto, un estado, una marca, una fecha, el total, los aspectos o la huella de la nota. | `source`: la ruta de la base de datos, tal como se pasó. `field`: la columna del valor que falla, o vacío. |
| `mark.unknown` | `NOT_FOUND` | Ninguna oferta guardada tiene ese `offer_id`, también si está vacío o si la base de datos no existe. | `field`: `offer_id`. |
| `mark.invalid` | `VALIDATION` | La marca no es `applied` ni `not_interested`. | `field`: `mark`. |

### Errores de la memoria

El mensaje no copia datos de las ofertas.

| Código | `kind` | Cuándo | `source` y `field` |
| --- | --- | --- | --- |
| `memory.unreachable` | `UNAVAILABLE` | Qdrant no responde en `127.0.0.1:6334`, u Ollama no responde o no tiene `nomic-embed-text` al calcular un embedding. Los casos de uso lo capturan: no sale como excepción. | `source`: la dirección de Qdrant o el modelo de embeddings. `field`: vacío. |

### Errores de LinkedIn y del registro

Los mensajes de los errores `activity.*` y `linkedin.*` no copian ninguna línea del registro, URL ni motivo.

| Código | `kind` | Cuándo | `source` y `field` |
| --- | --- | --- | --- |
| `activity.malformed` | `VALIDATION` | El registro no se puede leer como UTF-8, o una línea no tiene la forma esperada: fecha y hora, un evento conocido y, solo en `offer_opened` y `offer_skipped`, la URL y, solo en `stop`, un motivo conocido. | `source`: la ruta del registro, tal como se pasó. `field`: el número de la línea que falla, contado desde 1, o `None` si el fichero no es UTF-8. |
| `activity.invalid` | `VALIDATION` | Un evento que se va a anotar no tiene la forma esperada: una URL en un evento que no es `offer_opened` ni `offer_skipped`, o que falta, está vacía o tiene espacios o saltos de línea, o un motivo que falta en `stop` o sobra en otro evento. | `source`: `None`. `field`: `url` o `reason`. |
| `linkedin.captcha` | `UNAVAILABLE` | El puerto encuentra un captcha. La lectura lo convierte en la parada `captcha` y no lo deja salir. | `ChromeOfferBoard` lo lanza con `source` `linkedin.com` y `field` vacío (`None`). |
| `linkedin.verification` | `UNAVAILABLE` | El puerto encuentra una verificación. La lectura lo convierte en la parada `verification` y no lo deja salir. | `ChromeOfferBoard` lo lanza con `source` `linkedin.com` y `field` vacío (`None`). |
| `linkedin.session` | `UNAVAILABLE` | `LinkedInSession.check` o `ChromeOfferBoard.search` encuentran que LinkedIn no tiene la sesión iniciada. La lectura lo anota como `error` y lo deja subir. La celda de LinkedIn carga `profile.md` y después comprueba la sesión, antes de leer: un error `profile.*` sube antes de esa comprobación, y si falta la sesión, el error sube sin buscar y el registro no cambia. | `source`: `linkedin.com`. `field`: `None`. |
| `linkedin.malformed` | `VALIDATION` | `ChromeOfferBoard.search` no obtiene ninguna tarjeta completa y la cabecera de resultados no dice que la búsqueda tenga 0 resultados: la página no tiene el formato que el lector reconoce. La lectura lo anota como `error` y lo deja subir. | `source`: `linkedin.com`. `field`: `None`. |
| `browser.in_use` | `CONFLICT` | Chrome no arranca y el perfil de Chrome tiene el fichero de bloqueo de otra instancia: otra ventana usa el perfil. Lo lanza `open_chrome_context`, desde el login, la comprobación de la sesión y la lectura. Sin ese bloqueo, el fallo de Playwright sube sin traducir. | `source`: la ruta del perfil de Chrome. `field`: `None`. |
