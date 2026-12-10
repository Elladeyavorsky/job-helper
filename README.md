# job-helper

job-helper es una ayuda personal para la búsqueda de empleo. Hoy carga y valida el perfil y los criterios de la persona, separa las ofertas de un fichero local en aceptadas y descartadas (descarta las que no cumplen los criterios y las duplicadas) y puntúa ofertas con un modelo local de Ollama para quedarse con las que mejor encajan. Un notebook de Jupyter hace las dos cosas en una sola ejecución: puntúa solo las aceptadas y muestra las mejores, las puntuadas que quedan fuera, las descartadas y las no puntuadas. Esa ejecución guarda el estado de cada oferta en una base de datos SQLite local, reutiliza las notas que no han cambiado y descarta las ofertas que la persona marca como aplicadas o sin interés. Una memoria local de las ofertas marcadas, opcional, da al modelo las marcadas que más se parecen a la oferta que puntúa.

Una lectura de LinkedIn con topes diarios y por ejecución y un registro de actividad en un fichero de texto completan el paquete; de LinkedIn, el adaptador del navegador abre la sesión y, con `ChromeOfferBoard`, busca con los filtros de la búsqueda, lee las tarjetas de la primera página y abre cada oferta para leer su detalle.

El paquete Python `job_helper` tiene tres capas: dominio, aplicación e infraestructura. La presentación es el notebook de `notebooks/`, fuera del paquete, que selecciona y puntúa las ofertas de `offers.yaml` o las que lee de LinkedIn, y el comando `src/job_helper/login.py` (`python -m job_helper.login`), dentro del paquete. Completan la base las plantillas del perfil, de los criterios y de las ofertas, los tests, el linter y la verificación de fronteras entre capas.

## Estado

Existe:

- El proyecto uv con Python 3.13 y `uv.lock` versionado.
- El dominio, con los modelos del perfil (`Profile`), los criterios (`Criteria`) y la oferta (`Offer`), la modalidad (`remote`, `hybrid` u `onsite`), la selección de ofertas (`select_offers`) con sus motivos de descarte, la puntuación de ofertas (`score_offer` y `best_offers`, con los aspectos de la rúbrica en `RubricAspect`), el reparto de las puntuadas entre las mejores y las que quedan fuera, con su motivo (`rank_offers`), el seguimiento de las ofertas guardadas (`TrackedOffer`, con su estado `OfferStatus` y su marca `OfferMark`; el emparejamiento con las ofertas del fichero, `review_offers`, y la huella de la nota, `scoring_fingerprint`), las búsquedas planificadas como parejas de rol y lugar (`SearchQuery`), la actividad en LinkedIn (los eventos del registro, `ActivityEntry` y `ActivityEvent`; los motivos de parada, `StopReason`; el recuento diario, `opened_offers_on`, y los topes de la lectura, `ReadingBudget`), la tarjeta de resultados de una búsqueda (`OfferCard`, con `discard_reason` y su motivo `DiscardReason`), la memoria de ofertas marcadas (`MarkedOffer`, `memory_changes`, que dice qué entra y qué sale de la memoria, y `similar_offers`, con las parecidas `SimilarOffer` y su máximo `SIMILAR_OFFERS_LIMIT`) y el catálogo de errores. Los criterios, la oferta y la nota de cada aspecto comprueban sus reglas al crearse.
- La aplicación, con sus casos de uso y sus nueve puertos, listados en la API pública de `job_helper.application` de [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md#módulos). `OfferBoard`, el puerto que busca y abre ofertas, tiene el adaptador `ChromeOfferBoard`, que busca, lee las tarjetas y abre cada oferta para leer su detalle.
- El adaptador `storage/`, que carga `profile.md`, `criteria.yaml` y `offers.yaml` y los valida, guarda el estado de las ofertas en SQLite (`SqliteOfferStore`) y anota la actividad en LinkedIn en un fichero de texto (`TextActivityLog`), y el adaptador `ai/`, que pide las notas de cada oferta a Ollama a través de LangChain, sin LangGraph (`OllamaOfferScorer`). El adaptador `browser/` tiene `ChromeLinkedInSession`, que abre Google Chrome con Playwright y un perfil persistente para el login en LinkedIn.
- La memoria de ofertas marcadas: el adaptador `memory/`, con `Mem0OfferMemory`, que guarda las ofertas marcadas con Mem0, sin inferencia, en Qdrant y busca las parecidas, y `LocalOllamaEmbedding`, que calcula los embeddings con `nomic-embed-text` en Ollama. Qdrant corre en Docker con `docker-compose.yml`. La puntuación recibe las parecidas, que entran en la huella de la nota. Ver [Memoria de ofertas marcadas](#memoria-de-ofertas-marcadas).
- La raíz de composición `composition.py`, que crea cada caso de uso con sus cargadores y, los que puntúan, con el adaptador de Ollama; el que selecciona y puntúa y los que ponen y quitan la marca, con el de SQLite y el de memoria. Fija la dirección de Qdrant (`QDRANT_URL`) y la carpeta de los ficheros de Mem0 (`MEMORY_DATA_PATH`). Fija la ruta del registro de actividad (`ACTIVITY_LOG_PATH`) y la del perfil de Chrome (`CHROME_PROFILE_PATH`); `build_log_in_to_linkedin` crea el caso de uso del login y `build_read_and_select_linkedin_offers`, el que lee LinkedIn y selecciona y puntúa lo leído, con Chrome, SQLite, el registro de actividad y Ollama. Ver [Comprobar el perfil y los criterios](#comprobar-el-perfil-y-los-criterios), [Seleccionar las ofertas](#seleccionar-las-ofertas), [Puntuar las ofertas](#puntuar-las-ofertas), [Seleccionar y puntuar las ofertas](#seleccionar-y-puntuar-las-ofertas), [Estado guardado de las ofertas](#estado-guardado-de-las-ofertas) y [Límites del uso de LinkedIn](#límites-del-uso-de-linkedin).
- El notebook `notebooks/select_and_score_offers.ipynb` de la presentación, fuera del paquete. Ver [Usar el notebook](#usar-el-notebook).
- El comando `job_helper.login`, que abre Chrome para iniciar sesión en LinkedIn. Ver [Iniciar sesión en LinkedIn](#iniciar-sesión-en-linkedin).
- Las plantillas `profile.example.md`, `criteria.example.yaml` y `offers.example.yaml`, con datos inventados. Ver [Perfil y criterios](#perfil-y-criterios) y [Ofertas](#ofertas).
- Tests del dominio y de los casos de uso, que construyen sus datos en memoria (el de lectura de LinkedIn, con una lectura simulada, sin navegador), y tests de los tres cargadores, del adaptador SQLite, del registro de actividad, del comando de login y de la raíz de composición, que usan las plantillas, copias modificadas y bases de datos y registros en un directorio temporal. Ninguno lee los ficheros reales, `data/offers.sqlite3` ni `data/linkedin_activity.log`.
- Tests del adaptador `browser/`, que sustituyen Playwright por dobles: no abren Chrome ni LinkedIn.
- Tests del adaptador `memory/`, con dobles de Mem0 y servidores de bucle local en lugar de Qdrant y Ollama: no conectan con ninguna dirección fuera de `127.0.0.1`. Un test comprueba que `docker-compose.yml` solo levanta Qdrant en `127.0.0.1` y en el puerto de `QDRANT_URL`. La suite pasa sin Qdrant arrancado.
- Tests del adaptador `ai/`, que usan un modelo de chat falso de LangChain o el cliente real de Ollama con el transporte de httpx sustituido, que responde, no conecta, agota la espera o corta la respuesta sin abrir ninguna conexión. La suite pasa sin Ollama arrancado.
- Tests que importan el paquete y sus capas, que comprueban la estructura de las plantillas y que git ignora los ficheros reales, la base de datos y el registro de actividad, y que comprueban las dependencias y los contratos de fronteras de `pyproject.toml`.
- Tests del notebook, que lo leen sin ejecutarlo: comprueban que se guarda sin salidas y con el formato que escribe Jupyter, qué importa de `job_helper`, que carga `.env` y crea el caso de uso con la raíz de composición, que la celda de LinkedIn crea su caso de uso con la raíz de composición y distingue `linkedin.session` y `browser.in_use`, que muestra el `offer_id` de cada oferta, que define `mark_offer` y `unmark_offer` y ninguna celda las llama, y que git no lo ignora.
- Los contratos de import-linter que protegen las fronteras entre capas, dejan LangChain dentro del adaptador `ai/`, el cliente de Ollama dentro de `ai/` y `memory/`, Mem0 y el cliente de Qdrant dentro de `memory/`, y PyYAML, Pydantic y `sqlite3` fuera del dominio y la aplicación.

Previsto:

- Una lista diaria con las 5 ofertas de LinkedIn que mejor encajan con el perfil de la persona.

## Requisitos

- macOS.
- [uv](https://docs.astral.sh/uv/).
- Python 3.13. Si no está instalado, `uv sync` lo descarga según `.python-version`.
- Google Chrome instalado en macOS. Lo usan el login de LinkedIn y la celda de LinkedIn del notebook; ver [Iniciar sesión en LinkedIn](#iniciar-sesión-en-linkedin) y [Celda de LinkedIn](#celda-de-linkedin).
- Ollama nativo de macOS, con el servidor arrancado y el modelo descargado (`ollama pull llama3.2`, o el modelo de `OLLAMA_MODEL`). Lo usa la puntuación de ofertas; ver [Configurar Ollama](#configurar-ollama).
- Opcional, para la memoria de ofertas marcadas: Docker con Docker Compose y el modelo de embeddings `nomic-embed-text` descargado en Ollama. Ver [Memoria de ofertas marcadas](#memoria-de-ofertas-marcadas).

## Instalación y comandos

`uv sync` crea `.venv/` con las dependencias. Playwright maneja el Google Chrome ya instalado, así que no hace falta `playwright install`. La segunda línea crea el `.env` local a partir de `.env.example` solo si no existe, así que no pisa uno ya relleno; git lo ignora.

```sh
uv sync
[ -f .env ] || cp .env.example .env
```

`.env.example` trae las claves `GITHUB_TOKEN`, `OLLAMA_BASE_URL` y `OLLAMA_MODEL`. Los valores reales van en `.env`, que no se versiona. El notebook lo carga con `python-dotenv` ([Usar el notebook](#usar-el-notebook)). El paquete `job_helper` no lee `.env`; [Configurar Ollama](#configurar-ollama) explica cómo pasar sus valores al proceso fuera del notebook.

| Comprobación | Comando |
| --- | --- |
| Tests | `uv run pytest` |
| Linter | `uv run ruff check` |
| Formato | `uv run ruff format --check` |
| Fronteras entre capas | `uv run lint-imports` |

Ruff excluye los ficheros de la instalación de APM (`.agents/`, `.claude/`, `.opencode/` y `apm_modules/`), y pytest solo recoge los tests de `tests/`.

## Perfil y criterios

job-helper puntúa las ofertas frente a dos ficheros de la persona, en la raíz del repositorio:

- `profile.md`: el perfil en Markdown (resumen, experiencia, formación, stack, idiomas, qué busca, qué no quiere y ejemplos de ofertas).
- `criteria.yaml`: las búsquedas, los límites, las preferencias, las exclusiones, los idiomas aceptados, las indicaciones para el modelo, la rúbrica de puntuación y sus reglas.

Cada fichero se crea copiando su plantilla y se rellena en local. Cada línea copia solo si el fichero real no existe, así que no pisa un perfil ni unos criterios ya rellenos:

```sh
[ -f profile.md ] || cp profile.example.md profile.md
[ -f criteria.yaml ] || cp criteria.example.yaml criteria.yaml
```

Los comentarios de `criteria.example.yaml` explican cada campo.

`.gitignore` deja fuera `profile.md` y `criteria.yaml` de la raíz, así que los ficheros reales no se suben. Las plantillas sí se versionan.

Un `criteria.yaml` copiado de una plantilla anterior necesita la clave `limits.max_offers_opened_per_day`, el tope de ofertas abiertas en un mismo día ([Límites del uso de LinkedIn](#límites-del-uso-de-linkedin)). Su valor es un entero de 1 o más; la plantilla trae 60. Sin la clave, la carga falla con `criteria.missing`, y con otro valor, con `criteria.invalid`.

### Comprobar el perfil y los criterios

`build_check_profile_and_criteria` crea el caso de uso que carga el perfil y después los criterios. Sin argumentos usa `profile.md` y `criteria.yaml` de la raíz del repositorio; `profile_path` y `criteria_path` aceptan otras rutas. Si los dos ficheros son válidos, devuelve las búsquedas planificadas (roles × lugares de cada búsqueda) y `max_searches`, sin ningún texto de los ficheros:

```sh
uv run python -c "from job_helper.composition import build_check_profile_and_criteria; print(build_check_profile_and_criteria().execute())"
```

La carga exige lo que traen las plantillas:

- `profile.md` tiene las nueve secciones de nivel 2 de `profile.example.md`, con el mismo título, y dentro de Stack las subsecciones Dominado y En aprendizaje. Ninguna está vacía, repetida o de más, y Stack no tiene texto propio fuera de esas dos subsecciones.
- `criteria.yaml` tiene las claves y la anidación de `criteria.example.yaml`, sin claves de más ni repetidas en un mismo mapa y con el tipo de cada valor. La repetición cuenta también dentro de un mapa fusionado con `<<`; la propia clave `<<` puede aparecer más de una vez en un mapa y redefinir una clave que aporta la fusión sí vale. Los textos no están vacíos y `posted_within` es `r` seguida de los segundos, un entero de 1 o más, como `r86400`. Además cumple las reglas de los criterios: listas de búsquedas, roles, lugares e idiomas no vacías, límites de 1 o más, `fit_threshold` de 0 a 100, salarios no negativos con el rango deseado en orden, pesos de la rúbrica no negativos que suman 100 y búsquedas planificadas que no superan `limits.max_searches`.

La carga para en el primer error y lanza `DomainError`, que se importa de `job_helper.application`. El error lleva `code`, `kind`, `source` (la ruta del fichero tal como se pasó) y `field` (el campo, como `limits.max_searches` o `searches[0].modality`, o el título de la sección del perfil). En `not_found` y `malformed`, `field` está vacío. Su texto nombra el fichero, el campo si lo hay y el código. No copia los valores de los criterios ni el texto de las secciones del perfil; el título de una sección y la clave que sobra o se repite sí aparecen, en `profile.unexpected` y `criteria.unexpected`. Otro fallo del sistema de ficheros, como la falta de permiso, no es un `DomainError`: sube como el error técnico de Python.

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

## Ofertas

Las ofertas que job-helper selecciona están en `offers.yaml`, en la raíz del repositorio. El fichero se crea copiando la plantilla; la línea copia solo si no existe, así que no pisa una lista ya rellena:

```sh
[ -f offers.yaml ] || cp offers.example.yaml offers.yaml
```

`.gitignore` deja fuera `offers.yaml`; `offers.example.yaml` se versiona. La plantilla trae ofertas inventadas, una con todas las claves y otra solo con las obligatorias, que pasan las exclusiones de `criteria.example.yaml`. Sus comentarios explican cada clave.

El fichero es un YAML cuya raíz es una lista, que puede estar vacía. Cada elemento es una oferta, un mapa con estas claves:

- Obligatorias: `offer_id`, `url`, `title` y `company`, textos no vacíos, y `description`, un texto que puede estar vacío.
- Opcionales: `location`, `modality` (`remote`, `hybrid` u `onsite`), `seniority`, `salary_min` y `salary_max` (números no negativos sin separador de millares, como `32000` y no `32.000`, que YAML lee como 32.0; con `salary_min` no mayor que `salary_max`), `contract_type`, `sector` y `required_languages` (lista de textos). Una clave opcional puede faltar o valer `null`.

### Seleccionar las ofertas

`build_select_offers` crea el caso de uso que carga los criterios y después las ofertas, y las separa en aceptadas y descartadas. Sin argumentos usa `offers.yaml` y `criteria.yaml` de la raíz del repositorio; `offers_path` y `criteria_path` aceptan otras rutas:

```sh
uv run python -c "from job_helper.composition import build_select_offers; print(build_select_offers().execute())"
```

Devuelve las ofertas aceptadas y, aparte, las descartadas, las dos en el orden del fichero. Cada oferta se identifica por `offer_id`, `url`, `title` y `company`. Cada descartada lleva todos los motivos que le aplican, cada uno con su código y su detalle: primero `duplicate` y después las exclusiones en el orden de la tabla. Hay un motivo por cada término o idioma que coincide, en el orden de los criterios o de la oferta.

| Motivo | Descarta la oferta si | Detalle |
| --- | --- | --- |
| `duplicate` | Repite una oferta anterior del fichero. | El `offer_id` de la primera oferta anterior con la que coincide, aunque esa también esté descartada. |
| `seniority` | `seniority` contiene un término de `exclusions.seniority`. | El término, tal como está en los criterios. |
| `modality` | Su modalidad está en `exclusions.modalities`. | La modalidad. |
| `hybrid_location` | `exclusions.hybrid_outside_preferred_locations` es `true`, la oferta es híbrida y su `location` no contiene ninguna ciudad de `preferences.hybrid_locations`. | Ninguno. |
| `salary` | `exclusions.salary_below_minimum` es `true` y `salary_max` es menor que `preferences.salary.minimum`. | Ninguno. |
| `title_word` | `title` contiene un término de `exclusions.title_words`. | El término, tal como está en los criterios. |
| `description_word` | `description` contiene un término de `exclusions.description_words`. | El término, tal como está en los criterios. |
| `sector` | `sector` contiene un término de `exclusions.sectors`. | El término, tal como está en los criterios. |
| `contract_type` | `contract_type` contiene un término de `exclusions.contract_types`. | El término, tal como está en los criterios. |
| `language` | Un idioma de `required_languages` no es igual a ninguno de `accepted_languages`. | El idioma, tal como está en la oferta. |

Si falta el dato que una exclusión necesita, esa exclusión no descarta la oferta: `seniority`, `modality`, `sector` o `contract_type` sin valor, oferta híbrida sin `location`, `salary_max` sin valor (aunque haya `salary_min`) o `required_languages` vacía. Una lista de exclusión vacía no descarta nada. Con la exclusión de híbridas activa y `preferences.hybrid_locations` vacía, se descarta toda oferta híbrida con `location`.

Las ofertas leídas de LinkedIn llegan sin seniority ni sector, así que `exclusions.seniority` y `exclusions.sectors` no las descartan.

Las comparaciones de texto ignoran mayúsculas, acentos y espacios de más. Un texto contiene un término si el término aparece como palabra o frase completa, sin una letra, un dígito o un guion bajo pegados a ninguno de sus lados: vetar «Java» no descarta «JavaScript», vetar «director» descarta «Senior Director» y «C++» o «24/7» coinciden con la misma regla.

Dos ofertas son la misma si coinciden en `offer_id`, en `url`, o a la vez en `title`, `company` y `location`; si a alguna de las dos le falta `location`, la última regla no se aplica. Se conserva la primera; cada repetición se descarta con `duplicate`, además de los motivos de exclusión que le apliquen.

La carga de `offers.yaml` falla como la del perfil y los criterios: para en el primer error y lanza `DomainError` con `source` y `field`. Aquí `field` es la posición en la lista seguida de la clave, como `[2].salary_min`, o solo la posición, como `[2]`, si el elemento no es un mapa; en `offer.not_found` y `offer.malformed` está vacío. El texto del error no copia los valores de las ofertas; la clave que sobra o se repite sí aparece en `field`. Los errores de `criteria.yaml` son los de la tabla anterior.

| Código | Cuándo |
| --- | --- |
| `offer.not_found` | El fichero no existe o es una carpeta. |
| `offer.malformed` | El fichero no se puede leer como UTF-8, no es YAML, está vacío o su raíz no es una lista. |
| `offer.missing` | Falta una clave obligatoria. |
| `offer.unexpected` | Sobra o se repite una clave. |
| `offer.invalid` | Un valor no tiene el tipo esperado, un texto distinto de `description` está vacío, un salario es negativo o un elemento no es un mapa. `ChromeOfferBoard.open_offer` también la lanza si falta el identificador de la oferta (`offer_id`), el título, la empresa o la descripción; `ReadLinkedInOffers` salta esa oferta y anota `offer_skipped`. |
| `offer.order` | `salary_min` es mayor que `salary_max`. |

### Puntuar las ofertas

`build_score_offers` crea el caso de uso que carga el perfil, los criterios y las ofertas, en ese orden, y pide a un modelo local de Ollama una nota para cada oferta. Sin argumentos usa `profile.md`, `criteria.yaml` y `offers.yaml` de la raíz del repositorio; `profile_path`, `criteria_path` y `offers_path` aceptan otras rutas:

```sh
uv run python -c "from job_helper.composition import build_score_offers; print(build_score_offers().execute())"
```

La entrada son ofertas ya seleccionadas: la puntuación no aplica las exclusiones ni quita duplicadas, y puntúa cada oferta del fichero en su orden, también las repetidas. Para descartar antes de puntuar está [Seleccionar y puntuar las ofertas](#seleccionar-y-puntuar-las-ofertas). `limits.max_offers_opened` no la limita. Sin ofertas, devuelve los dos grupos vacíos sin llamar al modelo.

Para cada oferta, el modelo da una nota entera de 0 a 100 y un motivo breve a cada aspecto de la rúbrica: `role_fit`, `stack_fit`, `seniority`, `modality_and_location`, `salary` y `company_and_sector`. La petición lleva el perfil, la oferta, los roles de `searches`, `preferences`, `model_guidance.penalize`, `rules.missing_data_does_not_penalize` y qué mide cada aspecto; no lleva los pesos ni `fit_threshold`. De las búsquedas solo van los roles, cada uno una vez y en el orden en que aparece por primera vez; `role_fit` mide el parecido del puesto con esos roles y con lo que busca la persona en su perfil. Las modalidades de `preferences` llegan numeradas de más a menos preferida, en el orden de `criteria.yaml`. El modelo trabaja con temperatura 0, con un contexto de 8192 tokens y con la forma de la respuesta fijada por un esquema JSON.

El total de una oferta es la suma de peso × nota de cada aspecto, dividida entre 100: queda entre 0 y 100 y no se redondea. Un aspecto con peso 0 se puntúa y no suma. Las mejores son las ofertas con total mayor o igual que `limits.fit_threshold`, de mayor a menor total y, a igual total, en el orden del fichero. Son como mucho 5, un límite fijo que no se configura, y pueden ser menos o ninguna.

`execute()` devuelve `ScoredOffers`, con dos grupos y sin copiar el perfil ni los criterios:

- `best`: las mejores. Cada una lleva `offer_id`, `url`, `title`, `company`, `total` y `aspects`, con `aspect` (la clave), `score` y `reason` por aspecto, en el orden de la rúbrica.
- `unscored`: las ofertas no puntuadas, en el orden del fichero. Cada una lleva `offer_id`, `url`, `title`, `company` y `code`, el código `score.*` del último fallo.

Si la respuesta del modelo para una oferta no es válida, se pide otra vez, una sola vez. Si la segunda también falla, la oferta pasa a `unscored` y se sigue con la siguiente; los errores `score.*` no salen como excepción. Los errores `model.*` detienen la ejecución sin reintento ni resultado parcial, también si aparecen en la segunda petición. Un error de carga de `profile.md`, `criteria.yaml` u `offers.yaml` sube con los códigos de las tablas anteriores antes de llamar al modelo. Cualquier otro fallo sube sin traducir.

| Código | `kind` | Cuándo | `source` y `field` |
| --- | --- | --- | --- |
| `score.malformed` | `VALIDATION` | La respuesta no es texto o no es JSON, también si trae texto alrededor del JSON. | Vacíos. |
| `score.missing` | `VALIDATION` | Falta un aspecto, o su nota o su motivo. | `field`: el aspecto, o el aspecto y la clave, como `salary.score`. |
| `score.unexpected` | `VALIDATION` | Sobra una clave. | `field`: el aspecto que la contiene, o vacío si sobra en la raíz. El nombre de la clave no aparece. |
| `score.invalid` | `VALIDATION` | La respuesta es JSON pero no es un objeto, como `[]`; un aspecto no es un objeto; una nota no es un entero de 0 a 100 (también un decimal o un número entre comillas), o un motivo no es texto o está vacío. | `field`: vacío si la respuesta no es un objeto, el aspecto si el aspecto no es un objeto, o el aspecto y la clave, como `salary.reason`. |
| `model.unreachable` | `UNAVAILABLE` | Ollama no responde en la dirección configurada, no contesta dentro del límite de espera de [Configurar Ollama](#configurar-ollama) o corta la respuesta antes de terminarla. | `source`: la dirección, sin usuario ni contraseña. |
| `model.not_installed` | `NOT_FOUND` | El modelo no está instalado en Ollama. | `source`: el modelo. |
| `model.invalid` | `VALIDATION` | `OLLAMA_BASE_URL` no tiene una forma válida. | `field`: `OLLAMA_BASE_URL`. La dirección no aparece. |

`UNAVAILABLE` es el `kind` de los fallos de un servicio que no responde y de los avisos de LinkedIn (sesión sin iniciar, captcha o verificación). Los mensajes de error no copian el texto del perfil, de las ofertas ni de la respuesta del modelo, y el error que traduce un fallo conserva su causa, salvo `model.invalid`: esa causa podría copiar la dirección, con su usuario y su contraseña.

#### Configurar Ollama

| Variable | Qué fija | Valor por defecto |
| --- | --- | --- |
| `OLLAMA_MODEL` | El modelo de Ollama que puntúa. | `llama3.2` |
| `OLLAMA_BASE_URL` | La dirección del servidor de Ollama, local o remoto. Un servidor remoto recibe el perfil y las ofertas. | `http://localhost:11434` |

`build_score_offers`, `build_select_and_score_offers`, `build_mark_offer` y `build_unmark_offer` leen las dos variables del entorno del proceso al crear el caso de uso; el argumento `environ` acepta otro mapa. Si una falta, está vacía o solo tiene espacios, vale su valor por defecto; los espacios alrededor de un valor se quitan. El notebook carga `.env` por su cuenta ([Usar el notebook](#usar-el-notebook)). Fuera de él, `uv run` carga los valores de `.env` con `--env-file`; también se pueden dar delante del comando:

```sh
uv run --env-file .env python -c "from job_helper.composition import build_score_offers; print(build_score_offers().execute())"
OLLAMA_MODEL=llama3.2 uv run python -c "from job_helper.composition import build_score_offers; print(build_score_offers().execute())"
```

`OLLAMA_BASE_URL` es una dirección `http` o `https` con host y, si lleva puerto, un entero de 1 a 65535; no lleva ruta, aunque admite una `/` final. Sin puerto, el cliente de Ollama usa el 80 con `http` y el 443 con `https`. Ollama escucha por defecto en el 11434, así que una dirección local lleva `:11434`, como `http://localhost:11434`. Puede llevar usuario y contraseña; si contienen `/`, `?` o `#`, van codificados como `%2F`, `%3F` y `%23`, porque sin codificar dejan su `@` fuera del host. `build_score_offers`, `build_select_and_score_offers`, `build_mark_offer` y `build_unmark_offer` fallan con `model.invalid` antes de enviar nada si la dirección no tiene esquema, como `localhost:11434`, o tiene otro; si no tiene host; si el puerto no es válido; si lleva una ruta como `/api`, o si tiene un `@` en la consulta o en el fragmento. Una consulta o un fragmento sin `@`, como `?x=1`, se acepta, pero el cliente de Ollama lo descarta al leer la dirección: las peticiones salen sin consulta ni fragmento. La dirección no se completa ni se cambia por otra, tampoco por la de `OLLAMA_HOST`.

Las peticiones solo van a la dirección de `OLLAMA_BASE_URL`: no usan los proxies del entorno, no siguen redirecciones y llevan desactivado el trazado de LangSmith aunque el entorno lo active. Fuera de Ollama, el código solo envía datos de ofertas a Qdrant, en `127.0.0.1:6334`: el texto de las ofertas marcadas y los vectores con los que busca las parecidas ([Memoria de ofertas marcadas](#memoria-de-ofertas-marcadas)). El perfil no va a ningún otro servicio, y la telemetría de Mem0 y de Qdrant está desactivada. Lo que Ollama haga con ellos depende del modelo: uno de la nube de Ollama, como los terminados en `-cloud`, los reenvía fuera del ordenador, y el código no lo impide.

Cada petición espera como mucho 10 segundos para conectar con Ollama y 300 segundos seguidos sin recibir datos; una respuesta que sigue llegando no se corta. Los dos límites son fijos y no se configuran. Si el modelo no está cargado en Ollama, la espera de la carga cuenta dentro de los 300 segundos: un modelo que tarda más en cargar y empezar a responder detiene la ejecución con `model.unreachable`.

### Seleccionar y puntuar las ofertas

`build_select_and_score_offers` crea el caso de uso que selecciona y puntúa en una sola ejecución. Acepta las mismas rutas (`profile_path`, `criteria_path` y `offers_path`, con los mismos valores por defecto) y el mismo `environ` que `build_score_offers`, y lee igual [la configuración de Ollama](#configurar-ollama). Además guarda el estado de las ofertas en `data/offers.sqlite3`; `database_path` acepta otra ruta ([Estado guardado de las ofertas](#estado-guardado-de-las-ofertas)):

```sh
uv run --env-file .env python -c "from job_helper.composition import build_select_and_score_offers; print(build_select_and_score_offers().execute())"
```

Carga el perfil, los criterios y las ofertas, en ese orden, y después las ofertas guardadas. Separa las ofertas como [Seleccionar las ofertas](#seleccionar-las-ofertas) y descarta también las que la persona ha marcado. Solo pide nota al modelo para las aceptadas que no tienen una nota guardada que valga: una descartada no se puntúa. Sin ofertas que puntuar, no llama al modelo. La petición, el total, el reintento y los errores son los de [Puntuar las ofertas](#puntuar-las-ofertas); con la memoria arrancada, la petición lleva además las ofertas marcadas parecidas ([Memoria de ofertas marcadas](#memoria-de-ofertas-marcadas)). Después reparte las puntuadas: las mejores siguen la misma regla de `limits.fit_threshold` y del máximo de 5, y el resto queda fuera con su motivo.

`execute()` devuelve `SelectedAndScoredOffers`, con `memory_available` y cuatro grupos. `memory_available` es `False` si la memoria no respondió en esa ejecución. Cada oferta del fichero está en exactamente uno de los grupos, también las duplicadas:

- `best`: las mejores, con los campos de `best` de `ScoredOffers`.
- `left_out`: las puntuadas que quedan fuera, de mayor a menor total y, a igual total, en el orden del fichero. Llevan los mismos campos que `best` y `reason`: `below_threshold` si su total no llega a `limits.fit_threshold`, o `best_limit` si llega pero ya hay 5 mejores.
- `rejected`: las descartadas, en el orden del fichero, con `offer_id`, `url`, `title`, `company` y todos sus motivos, cada uno con su código y su detalle, como en `SelectOffers`. Una oferta marcada lleva primero el motivo de su marca, `applied` o `not_interested`, sin detalle, y después los de exclusión.
- `unscored`: las aceptadas que no se pudieron puntuar, en el orden del fichero, con los campos de `unscored` de `ScoredOffers`.

`build_score_offers` sigue igual: puntúa todas las ofertas del fichero, sin descartar ninguna. Ni `build_score_offers` ni `build_select_offers` leen ni escriben la base de datos.

### Estado guardado de las ofertas

`build_select_and_score_offers` guarda el estado de las ofertas en la base de datos SQLite `data/offers.sqlite3`, la ruta de `DATABASE_PATH` en `job_helper.composition`. `.gitignore` deja fuera la carpeta `data/`. La carpeta y el fichero se crean en la primera ejecución con ofertas en `offers.yaml`; con el fichero de ofertas vacío, la ejecución no crea ni cambia la base de datos. Crear el caso de uso no toca el disco, y una base de datos que no existe, o una base de datos SQLite vacía, cuenta como una sin ofertas guardadas.

De cada oferta se guardan `offer_id`, `url`, `title`, `company`, `location` y `description`, su estado, su marca, la fecha en que se vio por primera vez y la de la última, y, si se puntuó, su nota: el total, la nota y el motivo de cada aspecto y la huella de lo que se usó para puntuarla. No se guarda el texto del perfil ni de los criterios. Los motivos de cada aspecto los escribe el modelo y pueden citar datos del perfil o de la oferta.

La base de datos lleva la versión 2 del esquema. Una de la versión 1, sin la columna `description`, se migra al abrirla: se añade la columna y la versión nueva en una sola transacción; las ofertas que ya tenía quedan sin descripción hasta que vuelven a verse en el fichero. Otra versión es `store.malformed`.

Al terminar cada ejecución, cada oferta del fichero que no es una duplicada tiene uno de estos estados. Una oferta guardada que no está en el fichero conserva lo que tenía.

| Estado | La oferta |
| --- | --- |
| `rejected` | Se descarta, por una exclusión o por su marca. |
| `scored` | Tiene nota en esa ejecución, pedida al modelo o reutilizada. |
| `seen` | Se acepta pero no se pudo puntuar: la respuesta del modelo falló dos veces con `score.*`. |

La ejecución guarda todo al final, en una sola transacción. Si para con un error de carga, de la base de datos o `model.*`, la base de datos queda como estaba.

Una oferta del fichero es una oferta guardada si cumple las reglas de las duplicadas de [Seleccionar las ofertas](#seleccionar-las-ofertas): el mismo `offer_id`, la misma `url`, o a la vez el mismo `title`, `company` y `location`, con las mismas comparaciones de texto; si a alguna de las dos le falta `location`, la última regla no se aplica.

La oferta guardada conserva su primera fecha y su marca; su última fecha pasa a ser la de hoy y sus datos básicos, los del fichero. Una oferta sin coincidencia se guarda como nueva, con las dos fechas de hoy y sin marca.

Si la oferta del fichero coincide con varias guardadas, cuenta la primera que se guardó. Cada oferta guardada corresponde como mucho a una del fichero, la primera en el orden del fichero: una oferta posterior que solo coincide con guardadas ya asignadas se guarda como nueva.

Una oferta descartada como `duplicate` no se busca entre las guardadas ni se guarda: la representa la primera del fichero con la que coincide. Si su `offer_id` es distinto del de esa primera, no queda en la base de datos.

Una oferta aceptada cuya nota guardada tiene la misma huella que la de la ejecución usa esa nota sin pedirla al modelo. La huella cambia si cambia cualquier dato de la oferta, del perfil o de los criterios, o el modelo (`OLLAMA_MODEL`), y también si cambian las ofertas parecidas que llegan al modelo (su `offer_id` y su marca); la dirección de Ollama no forma parte de ella. Sin parecidas, la huella es la de antes de la memoria. Con otra huella, la oferta se puntúa de nuevo y la nota nueva sustituye a la guardada. Si no se puede puntuar de nuevo, su estado pasa a `seen` y la nota guardada se conserva, sin reutilizarse mientras su huella no coincida. Una oferta descartada o marcada también conserva su nota guardada: si vuelve a competir y la huella coincide, se reutiliza.

La marca dice qué ha hecho la persona con una oferta guardada: `applied` si ya ha aplicado y `not_interested` si no le interesa. `build_mark_offer` crea el caso de uso que pone la marca, o la cambia por la nueva, y `build_unmark_offer` el que la quita; los dos aceptan `database_path`. La oferta se identifica por su `offer_id`, el que muestran las listas del notebook. Una descartada como `duplicate` se marca con el `offer_id` de la primera con la que coincide, el que aparece como detalle de `duplicate`; con su propio `offer_id`, si es distinto, marcarla da `mark.unknown`:

```sh
uv run python -c "from job_helper.composition import build_mark_offer; print(build_mark_offer().execute(offer_id='<offer_id>', mark='not_interested'))"
uv run python -c "from job_helper.composition import build_unmark_offer; print(build_unmark_offer().execute(offer_id='<offer_id>'))"
```

Los dos devuelven `OfferMarkSummary`, con `offer_id`, `url`, `title`, `company`, `mark`, la marca resultante o `None`, y `memory_updated`, `False` si la marca se guardó pero la memoria no respondió. Quitar la marca a una oferta sin marca no cambia nada. El `offer_id` se compara con las mismas comparaciones de texto que las duplicadas; si coincide con varias guardadas, se marca la primera que se guardó. Marcar o desmarcar cambia solo la marca: el estado, las fechas, los datos y la nota guardados quedan como estaban. La ejecución siguiente descarta la oferta marcada con el motivo de su marca, no la puntúa y no la cuenta entre las mejores ni entre las que quedan fuera; sin marca, la oferta vuelve a competir como las demás.

Una marca puesta, cambiada o quitada mientras corre una ejecución de `build_select_and_score_offers` se conserva: al terminar, esa ejecución guarda todo salvo la marca de las ofertas que ya estaban guardadas. La ejecución decide con la marca que leyó al empezar, así que la nueva cuenta desde la ejecución siguiente; hasta entonces, el estado guardado de la oferta puede no corresponder a su marca.

Los errores de la base de datos y de las marcas son `DomainError` y sus mensajes no copian el `offer_id`, la marca ni ningún valor de la base de datos. `build_select_and_score_offers` lee la base de datos después de cargar `profile.md`, `criteria.yaml` y `offers.yaml`, así que un error de carga de esos ficheros sube antes, y `store.malformed` sube antes de llamar al modelo. `build_mark_offer` comprueba la marca antes de leer la base de datos.

| Código | `kind` | Cuándo | `source` y `field` |
| --- | --- | --- | --- |
| `store.malformed` | `VALIDATION` | El fichero no es una base de datos SQLite o está dañado, su versión de esquema no es la esperada, la tabla no tiene las columnas esperadas o un valor guardado no tiene la forma esperada: `offer_id`, `url`, `title`, `company`, `location` o `description` que no son texto, un estado, una marca, una fecha, el total, los aspectos o la huella de la nota. | `source`: la ruta de la base de datos, tal como se pasó. `field`: la columna del valor que falla, o vacío. |
| `mark.unknown` | `NOT_FOUND` | Ninguna oferta guardada tiene ese `offer_id`, también si está vacío o si la base de datos no existe. | `field`: `offer_id`. |
| `mark.invalid` | `VALIDATION` | La marca no es `applied` ni `not_interested`. | `field`: `mark`. |

El error que traduce un fallo de SQLite o de un valor guardado conserva su causa. Otro fallo de SQLite o del sistema de ficheros, como una base de datos bloqueada por otro proceso o la falta de permiso, sube sin traducir.

Para empezar de cero se borra la base de datos; con ella se pierden las marcas y las notas guardadas, y la ejecución siguiente la crea de nuevo:

```sh
rm data/offers.sqlite3
```

### Memoria de ofertas marcadas

La memoria guarda las ofertas marcadas como `applied` o `not_interested` y, al seleccionar y puntuar, da al modelo las marcadas que más se parecen a cada oferta. Es opcional: sin ella, la puntuación es la de siempre.

Para usarla, se descarga el modelo de embeddings en Ollama y se levanta Qdrant desde la raíz del repositorio:

```sh
ollama pull nomic-embed-text
docker compose up -d
```

`docker-compose.yml` solo levanta Qdrant, en el proyecto `job-helper` y el contenedor `job-helper-qdrant`, con la versión fijada y la telemetría desactivada. Lo publica en `127.0.0.1:6334`: solo se llega desde este ordenador, y el 6334 no choca con otro Qdrant que ya use el 6333. La dirección (`QDRANT_URL` en `job_helper.composition`) y el modelo de embeddings son fijos. Ollama sigue nativo y calcula los embeddings en la dirección de `OLLAMA_BASE_URL`. `docker compose down` para Qdrant y conserva los datos.

De cada oferta marcada, la memoria guarda el título, la empresa, la ubicación, la descripción, la marca y el `offer_id`; nada del perfil ni de los criterios. Mem0 guarda el texto tal cual, sin inferencia: no llama a ningún LLM ni pide claves. Los embeddings se calculan en Ollama y, con Ollama local, nada sale del ordenador. Qdrant guarda sus datos en `data/qdrant/` y Mem0 sus ficheros en `data/mem0/` (`MEMORY_DATA_PATH`); git ignora `data/`. Mem0 lleva el historial de cambios en memoria, no en disco: quitar la marca saca la oferta de Qdrant y su texto no queda en `data/mem0/`. Un `data/mem0/history.db` de una versión anterior ya no se usa y se puede borrar.

Marcar una oferta la guarda en la memoria o le cambia la marca; quitar la marca la saca. Al empezar cada ejecución, `build_select_and_score_offers` y la celda de LinkedIn ponen la memoria al día con la base de datos: entran las ofertas marcadas que faltan o tienen otra marca y salen las que ya no tienen marca.

Para cada aceptada, la ejecución busca en la memoria las marcadas más parecidas, por encima de un umbral de similitud fijo (0,7, `SIMILARITY_THRESHOLD` del adaptador), sin la propia oferta y como mucho 3, de más a menos parecida. La petición al modelo añade la marca, el título y la empresa de cada una; la descripción no llega al modelo. Sin parecidas, la petición es la de siempre. Las parecidas entran en la huella de la nota ([Estado guardado de las ofertas](#estado-guardado-de-las-ofertas)): si una marca nueva cambia las parecidas de una oferta, se puntúa de nuevo.

Si no hay conexión con Qdrant, o si Ollama no calcula un embedding porque no responde o no tiene `nomic-embed-text`, la memoria falla con `memory.unreachable` y los casos de uso siguen sin ella. `build_select_and_score_offers` puntúa sin parecidas, no vuelve a llamar a la memoria en esa ejecución y devuelve `memory_available` en `False`. `build_mark_offer` y `build_unmark_offer` guardan la marca en la base de datos y devuelven `memory_updated` en `False`; la ejecución siguiente con Qdrant arrancado pone la memoria al día. Quitar la marca a una oferta sin marca no llama a la memoria. Otro fallo de Mem0 o de Qdrant sube sin traducir.

| Código | `kind` | Cuándo | `source` y `field` |
| --- | --- | --- | --- |
| `memory.unreachable` | `UNAVAILABLE` | Qdrant no responde en `127.0.0.1:6334`, u Ollama no responde o no tiene `nomic-embed-text` al calcular un embedding. Los casos de uso lo capturan: no sale como excepción. | `source`: la dirección de Qdrant o el modelo de embeddings. `field`: vacío. |

El mensaje no copia datos de las ofertas, y el error conserva su causa.

Para borrar la memoria entera se para Qdrant y se borran sus dos carpetas:

```sh
docker compose down
rm -rf data/qdrant data/mem0
```

Las marcas siguen en `data/offers.sqlite3`: con Qdrant arrancado, la ejecución siguiente vuelve a guardar en la memoria las ofertas marcadas. Para que no vuelvan, se quitan antes sus marcas o se borra también la base de datos.

### Usar el notebook

`notebooks/select_and_score_offers.ipynb` selecciona y puntúa ofertas desde dos celdas: la de ficheros locales ejecuta `build_select_and_score_offers` sobre `offers.yaml` y no abre Chrome; la de LinkedIn ejecuta `build_read_and_select_linkedin_offers`, que lee las ofertas de LinkedIn (ver [Celda de LinkedIn](#celda-de-linkedin)). Las dos necesitan `profile.md` y `criteria.yaml` en la raíz del repositorio y Ollama arrancado con el modelo instalado; la de ficheros locales, además `offers.yaml`. Guarda el estado de las ofertas en `data/offers.sqlite3`, como [Estado guardado de las ofertas](#estado-guardado-de-las-ofertas). Carga `.env` de la raíz del repositorio, así que no hace falta `--env-file`, y no sustituye las variables que ya tiene el entorno del proceso. Con el kernel abierto, una variable que se añade a `.env` y que el kernel aún no tiene entra al volver a ejecutar la celda que carga `.env` y las que le siguen. Una variable ya cargada conserva su valor aunque se cambie o se borre en `.env`, hasta que se reinicia el kernel y se vuelven a ejecutar las celdas.

Para abrirlo en el navegador y ejecutar sus celdas en orden:

```sh
uv run jupyter lab notebooks/select_and_score_offers.ipynb
```

Para ejecutarlo sin abrirlo, la primera línea ejecuta todas las celdas sin guardar las salidas ni mostrarlas, y falla si una celda deja subir un error; un `DomainError` no la hace fallar, porque el notebook lo captura. Ejecutar el notebook entero también ejecuta la celda de LinkedIn: abre Chrome y gasta topes. La segunda lo ejecuta y escribe en la terminal las celdas y sus salidas, también sin guardarlas:

```sh
uv run jupyter execute notebooks/select_and_score_offers.ipynb
uv run jupyter nbconvert --to markdown --execute --stdout notebooks/select_and_score_offers.ipynb
```

Cada celda muestra cuatro listas con título, una por grupo del resultado, y «Lista vacía.» si un grupo no tiene ofertas. De cada oferta muestra el título, la empresa, el `offer_id` y el enlace, y además:

- Las mejores: el total, con dos decimales, y la nota y el motivo de cada aspecto.
- Las puntuadas que quedan fuera: el total y el motivo, `below_threshold` o `best_limit`.
- Las descartadas: cada motivo con su detalle, si lo tiene.
- Las no puntuadas: el código del fallo.

Si la ejecución lanza `DomainError`, como un error de carga de los ficheros o un `model.*`, la celda muestra el texto del error, sin traza, y no muestra las listas. Cualquier otro error sube con la traza de Python. Si `memory_available` es `False`, la celda muestra antes de las listas un aviso de que la memoria de ofertas marcadas no respondió. El notebook no filtra, ordena ni calcula: solo carga `.env`, llama a la raíz de composición y muestra los campos del resultado.

La última celda define `mark_offer(offer_id, mark)` y `unmark_offer(offer_id)`, que usan `build_mark_offer` y `build_unmark_offer` y muestran el título, la empresa, el `offer_id`, el enlace y la marca resultante, o «sin marca», y un aviso si `memory_updated` es `False`. Ninguna celda las llama: ejecutar el notebook entero no marca ni desmarca nada. Para marcar o desmarcar, se añade al final una celda con la llamada y el `offer_id` que muestran las listas, como `mark_offer("<offer_id>", "not_interested")`, y se ejecuta; la marca cuenta desde la siguiente ejecución de una de las celdas que seleccionan y puntúan. Si la llamada lanza `DomainError`, el notebook muestra su texto sin traza.

Antes de guardar el notebook en git, borra la celda añadida para marcar, o descártala con `git restore` (abajo). Si una celda llama a `mark_offer`, `unmark_offer`, `build_mark_offer` o `build_unmark_offer` fuera de las dos funciones, `uv run pytest` falla.

El notebook se versiona sin salidas ni números de ejecución, con el formato que escribe Jupyter y con la versión de Python con la que se guardó en `language_info.version`. Con un kernel de esa versión, ejecutarlo y borrar después las salidas lo deja igual que el versionado; con otra versión, cambia `language_info.version`. Después de ejecutarlo en Jupyter Lab, y antes de guardarlo en git, las salidas se borran con:

```sh
uv run jupyter nbconvert --clear-output --inplace notebooks/select_and_score_offers.ipynb
```

Si el notebook no tiene cambios que conservar, una ejecución, con su cambio de `language_info.version` si lo hay, y las celdas añadidas para marcar se descartan con el comando siguiente. Devuelve el fichero a lo que tiene el índice de git: descarta todos los cambios no añadidos con `git add`, también los que no son de la ejecución, y conserva los añadidos:

```sh
git restore notebooks/select_and_score_offers.ipynb
```

Si un notebook de `notebooks/` se guarda con salidas o con número de ejecución, `uv run pytest` falla y nombra el notebook y la celda. También falla, y nombra el notebook, si el fichero no tiene el formato que escribe Jupyter.

#### Celda de LinkedIn

La celda «Desde LinkedIn» comprueba la sesión de LinkedIn, lee las ofertas de las búsquedas de `criteria.yaml` con el perfil de Chrome del proyecto, como [Límites del uso de LinkedIn](#límites-del-uso-de-linkedin), y selecciona y puntúa lo leído igual que la celda de ficheros locales. Se lanza como cualquier celda, después de la que carga `.env` y la que define las funciones que muestran las listas. Abre Chrome; la celda de ficheros locales no lo abre.

Antes de las cuatro listas muestra las búsquedas y las ofertas abiertas de la ejecución, las ofertas leídas y el motivo de la parada, o «no hubo». Una lectura parada por un tope, un captcha o una verificación pasa lo leído a la selección.

La celda carga `profile.md` antes de abrir Chrome: un error del perfil sale sin abrirlo ni gastar tope. Con el perfil cargado, cada oferta que abre la celda cuenta en `max_offers_opened_per_day` aunque después falle la selección o la puntuación, así que volver a ejecutarla gasta más tope del día. Ejecutar el notebook entero también ejecuta esta celda.

Interrumpir la celda deja terminar la búsqueda o la apertura de oferta en curso, cierra Chrome y no empieza otra.

Si la celda lanza `DomainError`, muestra su texto sin traza y, en dos casos, qué hacer:

- `linkedin.session`: LinkedIn no tiene la sesión iniciada. Inicia la sesión con `uv run python -m job_helper.login` (ver [Iniciar sesión en LinkedIn](#iniciar-sesión-en-linkedin)) y vuelve a ejecutar la celda.
- `browser.in_use`: otra ventana de Chrome usa el perfil del proyecto. Ciérrala y vuelve a ejecutar la celda.

## Iniciar sesión en LinkedIn

`uv run python -m job_helper.login` abre una ventana de Google Chrome en la página de login de LinkedIn y espera. La persona escribe ahí su usuario y su contraseña; el código no lee campos ni cookies. Al cerrar la ventana, el comando termina con código 0.

La sesión queda en el perfil de Chrome `data/chrome-profile/`, que git ignora (`.gitignore` deja fuera `data/`) y que se conserva entre ejecuciones: no hay que volver a iniciar sesión mientras LinkedIn la mantenga. Chrome no abre el mismo perfil dos veces, así que hay que cerrar antes cualquier ventana de Chrome que lo use; si no, el comando falla con `browser.in_use`. Un error de dominio sale por stderr y el comando termina con código 1.

## Límites del uso de LinkedIn

El acuerdo de usuario de LinkedIn prohíbe automatizar su web, y la cuenta que lo haga puede quedar restringida. La lectura de ofertas sigue estos límites:

- Solo lectura. El adaptador `ChromeOfferBoard` busca, lee las tarjetas de la primera página y abre cada oferta para leer su detalle, con una navegación por búsqueda y otra por oferta. El login solo abre la página de LinkedIn para que la persona escriba sus datos.
- Pocas búsquedas y pocas ofertas por ejecución y por día, con los topes de `criteria.yaml`, y cada ejecución se lanza a mano desde la celda de LinkedIn del notebook.
- Parada ante un captcha o una verificación, sin ningún intento más.
- Sin técnicas para ocultar la automatización: sin scroll, paginación ni pausas artificiales.
- Sin visitar perfiles de personas: el adaptador lee las tarjetas de la búsqueda y el detalle de cada oferta abierta, nunca el perfil de nadie.

El caso de uso `ReadLinkedInOffers` lee las ofertas a través del puerto `OfferBoard`, que busca y abre ofertas, y anota cada paso en el registro de actividad. `ChromeOfferBoard` implementa `search`: busca con los filtros de la búsqueda planificada y devuelve las tarjetas de la primera página (identificador, título, empresa y lugar), con una sola por `offer_id`: la primera en el orden de la página. Antes comprueba la sesión, la verificación y el captcha. `open_offer` abre la oferta con una sola navegación, con las mismas comprobaciones de sesión, verificación y captcha, espera a que la página pinte la descripción y lee título (del `<title>` de la página, porque LinkedIn ya no publica `h1` ni clases estables), empresa, descripción, lugar, modalidad y tipo de contrato; lugar, modalidad y tipo de contrato quedan en `None` si la página no los muestra. Seniority y sector no se leen, porque la página no los publica, y quedan en `None`; por eso `exclusions.seniority` y `exclusions.sectors` no descartan estas ofertas. La modalidad sale de una etiqueta de la página cuyo texto entero es una de las palabras de `MODALITY_WORDS` (`remoto`, `remote`, `híbrido`, `hibrido`, `hybrid`, `presencial`, `on-site` u `onsite`), sin distinguir mayúsculas; si ninguna etiqueta es solo una de esas palabras, la modalidad es `None`, como con «Semipresencial» o «Híbrido (2 días remoto)». El sueldo y los idiomas no se leen. Si falta el identificador en la URL o un dato obligatorio (título, empresa o descripción), falla con `offer.invalid`; `ReadLinkedInOffers` salta esa oferta (ver más abajo). Los tests prueban el caso de uso con un portal simulado.

### Topes de la lectura

La lectura carga `criteria.yaml` y hace las búsquedas planificadas en el orden de los criterios: por cada búsqueda de `searches`, cada rol en su orden y, por cada rol, cada lugar en su orden. Antes de abrir una tarjeta la descarta, sin anotarla ni gastar topes, si el título lleva una palabra de `exclusions.title_words` (`title_word`) o si la oferta ya está guardada (`already_saved`). Solo esos dos motivos descartan antes de abrir, porque la tarjeta no trae modalidad, seniority ni tipo de contrato: una oferta abierta, que ya gastó su intento, puede quedar descartada después en la selección, por ejemplo por su modalidad. Abre en orden la URL de cada tarjeta que queda. Una URL que ya abrió en la ejecución no la abre otra vez ni la cuenta; la comparación es exacta. Una búsqueda sin resultados cuenta, y la lectura sigue con la siguiente.

Tres claves de `limits` en `criteria.yaml` fijan los topes:

| Tope | Qué limita |
| --- | --- |
| `max_searches` | Los intentos de búsqueda de una ejecución. |
| `max_offers_opened` | Los intentos de abrir una oferta en una ejecución. |
| `max_offers_opened_per_day` | Las ofertas abiertas en el día: las que el registro anota con la fecha de hoy más las de la ejecución. |

Cada búsqueda y cada apertura de una oferta es un intento y cuenta, también si falla. El puerto no reintenta por su cuenta, así que cada reintento es una llamada más y cuenta como otro intento. La lectura anota el intento en el registro antes de hacerlo.

Un tope detiene la lectura cuando impide el siguiente intento. La lectura termina entonces con normalidad: devuelve lo leído y el motivo de la parada, que es el nombre del tope. El diario se mira antes que los de la ejecución: si los dos impiden el mismo intento, el motivo es `max_offers_opened_per_day`. Con el tope diario agotado al empezar, la ejecución no busca ni abre ninguna oferta; si se agota durante la lectura, también la corta, con el motivo `max_offers_opened_per_day`. Si la ejecución acaba justo en un tope sin más intentos pendientes, no hay parada. El tope diario y los de la ejecución son independientes y la carga de los criterios no los compara; sí impide planificar más búsquedas que `limits.max_searches` (`criteria.budget`).

Ante un captcha o una verificación, el puerto lanza `DomainError` con `linkedin.captcha` o `linkedin.verification`. La lectura se detiene al instante, sin ningún intento más, y devuelve lo leído con el motivo `captcha` o `verification`; el error no sale del caso de uso. Si el aviso llega al abrir una oferta, esa oferta no está en lo leído, pero su intento cuenta.

Si `open_offer` falla con `offer.invalid`, la lectura salta esa oferta: anota `offer_skipped` con su URL, sigue con la tarjeta siguiente y conserva lo ya leído. La oferta saltada no entra en `offers`, no cambia `stop` y su intento cuenta en `offers_opened` y en los topes. Solo se salta el `offer.invalid` de `open_offer`; el de una búsqueda y cualquier otro error distinto de `linkedin.captcha` y `linkedin.verification` se anota como `error` y suben.

Una interrupción manual (`KeyboardInterrupt`) anota la parada con el motivo `interrupted` y sigue subiendo. Cualquier otro error durante la lectura, también un `DomainError` del puerto con otro código, anota la parada con el motivo `error` y sube sin cambios.

`execute` devuelve `LinkedInReading`, con `offers` (las ofertas leídas, en orden), `searches` y `offers_opened` (los intentos de la ejecución) y `stop` (el motivo de la parada, o `None` si no la hubo). Los motivos son `max_searches`, `max_offers_opened`, `max_offers_opened_per_day`, `captcha`, `verification`, `interrupted` y `error`; los dos últimos solo quedan en el registro, porque la lectura sube sin devolver resultado.

### Registro de la actividad

La lectura anota sus eventos en el fichero de texto UTF-8 `data/linkedin_activity.log`, la ruta de `ACTIVITY_LOG_PATH` en `job_helper.composition`. `.gitignore` deja fuera la carpeta `data/`. Crear el adaptador `TextActivityLog` no toca el disco; la primera escritura crea la carpeta y el fichero, y un registro que no existe cuenta como uno sin eventos.

Cada evento ocupa una línea, en el orden en que ocurren, y se escribe cuando ocurre, no al final:

| Evento | Cuándo |
| --- | --- |
| `start` | Al empezar, después de cargar los criterios, leer el registro y cargar las ofertas guardadas. |
| `search` | Antes de cada búsqueda. |
| `offer_opened` | Antes de abrir cada oferta. |
| `offer_skipped` | Después de `offer_opened`, si la oferta falla con `offer.invalid` y se salta. |
| `stop` | Si la lectura para, con su motivo. |
| `end` | Al terminar, también después de una parada, una interrupción o un error. |

Cada línea tiene la forma `AAAA-MM-DD HH:MM:SS evento`, con la fecha y la hora del reloj que recibe el caso de uso, al segundo. Ese reloj debe dar la hora local del ordenador, porque con ella se cuenta «hoy» en el recuento diario. La de `offer_opened` y la de `offer_skipped` añaden la URL de la oferta y la de `stop`, su motivo, separados por un espacio:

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

El registro no copia el perfil, los criterios, los datos de las ofertas salvo su URL, ni las respuestas del modelo. Una URL vacía o con espacios o saltos de línea no cabe en una línea: el evento falla con `activity.invalid`, y la lectura anota la parada con el motivo `error` y sube.

El recuento diario sale del registro: al empezar, la lectura cuenta las líneas `offer_opened` con la fecha de hoy (`offer_skipped` no suma); las de otros días no cuentan. Borrar el registro, o sus líneas de hoy, reinicia ese recuento. Un error de carga de `criteria.yaml` sube antes de leer el registro, y `activity.malformed` y `store.malformed` suben antes de anotar `start`: en los tres casos el registro no cambia. Una última línea sin salto de línea final se lee igual, y la escritura siguiente añade antes el salto que falta. Otro fallo del sistema de ficheros al leer o escribir el registro, como la falta de permiso o una carpeta en su ruta, sube sin traducir.

Los mensajes de los errores `activity.*` y `linkedin.*` no copian ninguna línea del registro, URL ni motivo. `activity.malformed` conserva su causa.

| Código | `kind` | Cuándo | `source` y `field` |
| --- | --- | --- | --- |
| `activity.malformed` | `VALIDATION` | El registro no se puede leer como UTF-8, o una línea no tiene la forma esperada: fecha y hora, un evento conocido y, solo en `offer_opened` y `offer_skipped`, la URL y, solo en `stop`, un motivo conocido. | `source`: la ruta del registro, tal como se pasó. `field`: el número de la línea que falla, contado desde 1, o `None` si el fichero no es UTF-8. |
| `activity.invalid` | `VALIDATION` | Un evento que se va a anotar no tiene la forma esperada: una URL en un evento que no es `offer_opened` ni `offer_skipped`, o que falta, está vacía o tiene espacios o saltos de línea, o un motivo que falta en `stop` o sobra en otro evento. | `source`: `None`. `field`: `url` o `reason`. |
| `linkedin.captcha` | `UNAVAILABLE` | El puerto encuentra un captcha. La lectura lo convierte en la parada `captcha` y no lo deja salir. | `ChromeOfferBoard` los lanza con `source` `linkedin.com` y `field` vacío (`None`). |
| `linkedin.verification` | `UNAVAILABLE` | El puerto encuentra una verificación. La lectura lo convierte en la parada `verification` y no lo deja salir. | `ChromeOfferBoard` los lanza con `source` `linkedin.com` y `field` vacío (`None`). |
| `linkedin.session` | `UNAVAILABLE` | `LinkedInSession.check` o `ChromeOfferBoard.search` encuentran que LinkedIn no tiene la sesión iniciada. La lectura lo anota como `error` y lo deja subir. La celda de LinkedIn carga `profile.md` y después comprueba la sesión, antes de leer: un error `profile.*` sube antes de esa comprobación, y si falta la sesión, el error sube sin buscar y el registro no cambia. | `source`: `linkedin.com`. `field`: `None`. |
| `browser.in_use` | `CONFLICT` | Chrome no arranca y el perfil de Chrome tiene el bloqueo de otra instancia: otra ventana usa el perfil. Lo lanzan el login, la comprobación de la sesión y la lectura. Sin ese bloqueo, el fallo de Playwright sube sin traducir. | `source`: la ruta del perfil de Chrome. `field`: `None`. |

## Arquitectura

El mapa de capas, las rutas y los contratos de fronteras están en [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).
