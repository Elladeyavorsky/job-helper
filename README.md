# job-helper

job-helper es una ayuda personal para la búsqueda de empleo. Compara ofertas con el perfil y los criterios de la persona, descarta las que no encajan y puntúa el resto con un modelo local de Ollama. Todo se lanza desde un notebook de Jupyter.

job-helper sigue cuatro capas: presentación (el notebook, fuera del paquete Python `job_helper`, y el comando de login), aplicación, dominio e infraestructura. El mapa de capas, la raíz de composición y los contratos de fronteras están en [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md). Las reglas detalladas y los códigos de error están en [`docs/REFERENCIA.md`](docs/REFERENCIA.md).

## Qué hace

- Carga y valida el perfil (`profile.md`) y los criterios (`criteria.yaml`).
- Separa las ofertas en aceptadas y descartadas: descarta las que no cumplen los criterios y las duplicadas.
- Puntúa las ofertas con un modelo local de Ollama y se queda con las que mejor encajan, como mucho 5.
- Lee ofertas de LinkedIn con un navegador Chrome, con topes diarios y por ejecución y un registro de actividad.
- Guarda el estado de cada oferta en una base de datos SQLite local, reutiliza las notas que no han cambiado y descarta las ofertas que la persona marca como aplicadas o sin interés.
- Opcional: una memoria local de las ofertas marcadas da al modelo las marcadas que más se parecen a la oferta que puntúa.

Previsto: una lista diaria con las 5 ofertas de LinkedIn que mejor encajan con el perfil de la persona.

## Requisitos

- macOS.
- [uv](https://docs.astral.sh/uv/).
- Python 3.13. Si no está instalado, `uv sync` lo descarga según `.python-version`.
- Google Chrome instalado en macOS. Lo usan el login de LinkedIn y la celda de LinkedIn del notebook.
- Ollama nativo de macOS, con el servidor arrancado y el modelo descargado. Lo usa la puntuación de ofertas.
- Opcional, para la memoria de ofertas marcadas: Docker con Docker Compose y el modelo de embeddings `nomic-embed-text` descargado en Ollama.

## Empezar

Los pasos van en orden desde la raíz del repositorio y terminan con el notebook abierto.

1. Instalar las dependencias. `uv sync` crea `.venv/`. Playwright maneja el Google Chrome ya instalado, así que no hace falta `playwright install`.

   ```sh
   uv sync
   ```

2. Copiar las plantillas. Cada línea copia solo si el fichero no existe, así que no pisa uno ya relleno:

   ```sh
   [ -f .env ] || cp .env.example .env
   [ -f profile.md ] || cp profile.example.md profile.md
   [ -f criteria.yaml ] || cp criteria.example.yaml criteria.yaml
   [ -f offers.yaml ] || cp offers.example.yaml offers.yaml
   ```

3. Rellenar `profile.md`, `criteria.yaml` y `offers.yaml`. `profile.md` conserva las nueve secciones de `profile.example.md`, con el mismo título, y ninguna queda vacía. Los comentarios de `criteria.example.yaml` y de `offers.example.yaml` explican cada clave. El formato que exige la carga está en [Perfil y criterios](docs/REFERENCIA.md#perfil-y-criterios) y en [Formato de offers.yaml](docs/REFERENCIA.md#formato-de-offersyaml).

4. Con el servidor de Ollama arrancado, descargar el modelo de `OLLAMA_MODEL`, o `llama3.2` si la variable no tiene valor:

   ```sh
   ollama pull llama3.2
   ```

5. Opcional: arrancar la memoria de ofertas marcadas ([Memoria de ofertas marcadas](docs/REFERENCIA.md#memoria-de-ofertas-marcadas)):

   ```sh
   ollama pull nomic-embed-text
   docker compose up -d
   ```

6. Solo para leer LinkedIn: iniciar sesión ([Iniciar sesión en LinkedIn](#iniciar-sesión-en-linkedin)).

   ```sh
   uv run python -m job_helper.login
   ```

7. Abrir el notebook en el navegador y ejecutar sus celdas en orden ([Usar el notebook](#usar-el-notebook)):

   ```sh
   uv run jupyter lab notebooks/select_and_score_offers.ipynb
   ```

### Ficheros locales

`.gitignore` deja fuera los ficheros de la persona y los que crea la ejecución, así que no se suben:

- `.env`, con los valores reales de las variables.
- `profile.md`, `criteria.yaml` y `offers.yaml` de la raíz. Las plantillas `*.example.*` sí se versionan y traen datos inventados.
- La carpeta `data/`: la base de datos `data/offers.sqlite3`, el registro de actividad `data/linkedin_activity.log`, el perfil de Chrome `data/chrome-profile/` y los datos de la memoria en `data/qdrant/` y `data/mem0/`.

### Variables de entorno

La tabla lista las claves sin comentar de `.env.example`; los valores reales van en `.env`. job-helper usa las dos de Ollama. Las claves `LANGFUSE_*`, comentadas en `.env.example`, son opcionales y job-helper no las lee.

| Variable | Para qué |
| --- | --- |
| `OLLAMA_MODEL` | El modelo de Ollama que puntúa. Ver [Configurar Ollama](docs/REFERENCIA.md#configurar-ollama). |
| `OLLAMA_BASE_URL` | La dirección del servidor de Ollama. Ver [Configurar Ollama](docs/REFERENCIA.md#configurar-ollama). |
| `GITHUB_TOKEN` | No lo usa job-helper. Lo lee, si existe, el indexador del RAG local de documentación de los agentes (`setup-docs-rag`) para subir el límite de peticiones a la API de GitHub. |

El notebook carga `.env` con `python-dotenv`. El paquete `job_helper` no lee `.env`: fuera del notebook, los valores se pasan al proceso como explica [Configurar Ollama](docs/REFERENCIA.md#configurar-ollama).

## Usar el notebook

`notebooks/select_and_score_offers.ipynb` selecciona y puntúa ofertas desde dos celdas:

| Celda | Qué ejecuta | Qué necesita |
| --- | --- | --- |
| Desde los ficheros locales | `build_select_and_score_offers` sobre `offers.yaml`. No abre Chrome. | `profile.md`, `criteria.yaml`, `offers.yaml` y Ollama arrancado con el modelo instalado. |
| Desde LinkedIn | `build_read_and_select_linkedin_offers`, que lee las ofertas de LinkedIn. Abre Chrome. Ver [Celda de LinkedIn](#celda-de-linkedin). | `profile.md`, `criteria.yaml`, Ollama arrancado con el modelo instalado y la sesión de LinkedIn iniciada. |

Las dos guardan el estado de las ofertas en `data/offers.sqlite3` ([Estado guardado de las ofertas](docs/REFERENCIA.md#estado-guardado-de-las-ofertas)).

El notebook carga `.env` de la raíz del repositorio, así que no hace falta `--env-file`:

- No sustituye las variables que ya tiene el entorno del proceso.
- Con el kernel abierto, una variable que se añade a `.env` y que el kernel aún no tiene entra al volver a ejecutar la celda que carga `.env` y las que le siguen.
- Una variable ya cargada conserva su valor aunque se cambie o se borre en `.env`, hasta que se reinicia el kernel y se vuelven a ejecutar las celdas.

### Ejecutar sin abrir el navegador

Ejecutar el notebook entero ejecuta también la celda de LinkedIn: abre Chrome y gasta topes.

```sh
uv run jupyter execute notebooks/select_and_score_offers.ipynb
uv run jupyter nbconvert --to markdown --execute --stdout notebooks/select_and_score_offers.ipynb
```

- La primera línea ejecuta todas las celdas sin guardar las salidas ni mostrarlas, y falla si una celda deja subir un error. Un error esperado, de los que lista [Errores](docs/REFERENCIA.md#errores), no la hace fallar, porque el notebook lo captura.
- La segunda escribe en la terminal las celdas y sus salidas, también sin guardarlas.

### Qué muestra

Cada celda muestra cuatro listas con título, una por grupo del resultado, y «Lista vacía.» si un grupo no tiene ofertas. De cada oferta muestra el título, la empresa, el `offer_id` y el enlace, y además:

- Las mejores: el total, con dos decimales, y la nota y el motivo de cada aspecto.
- Las puntuadas que quedan fuera: el total y el motivo, `below_threshold` o `best_limit`.
- Las descartadas: cada motivo con su detalle, si lo tiene.
- Las no puntuadas: el código del fallo.

Si la ejecución lanza un error esperado ([Errores](docs/REFERENCIA.md#errores)), como un error de carga de los ficheros o un `model.*`, la celda muestra el texto del error, sin traza, y no muestra las listas. Cualquier otro error sube con la traza de Python. Si la memoria de ofertas marcadas no respondió (`memory_available` es `False`), la celda muestra un aviso antes de las listas. El notebook no filtra, ordena ni calcula: solo carga `.env`, llama a la raíz de composición y muestra los campos del resultado.

### Celda de LinkedIn

La celda «Desde LinkedIn» comprueba la sesión de LinkedIn, lee las ofertas de las búsquedas de `criteria.yaml` con el perfil de Chrome del proyecto ([Lectura de LinkedIn](docs/REFERENCIA.md#lectura-de-linkedin)) y selecciona y puntúa lo leído igual que la celda de ficheros locales. Se lanza después de la celda que carga `.env` y de la que define las funciones que muestran las listas.

- Antes de las cuatro listas muestra las búsquedas y las ofertas abiertas de la ejecución, las ofertas leídas y el motivo de la parada, o «no hubo». Una lectura parada por un tope, un captcha o una verificación pasa lo leído a la selección.
- Carga `profile.md` antes de abrir Chrome: un error del perfil sale sin abrirlo ni gastar tope.
- Con el perfil cargado, cada oferta que abre cuenta en `max_offers_opened_per_day` aunque después falle la selección o la puntuación, así que volver a ejecutarla gasta más tope del día.
- Una `OLLAMA_BASE_URL` no válida da `model.invalid` después de abrir Chrome y leer LinkedIn: las búsquedas y aperturas que haya hecho la lectura cuentan en los topes ([Configurar Ollama](docs/REFERENCIA.md#configurar-ollama)).
- Interrumpirla deja terminar la búsqueda o la apertura de oferta en curso, cierra Chrome y no empieza otra.

Si la celda lanza un error esperado ([Errores](docs/REFERENCIA.md#errores)), muestra su texto sin traza y, en dos casos, qué hacer:

| Código | Causa | Qué se hace |
| --- | --- | --- |
| `linkedin.session` | LinkedIn no tiene la sesión iniciada. | Se inicia la sesión con `uv run python -m job_helper.login` ([Iniciar sesión en LinkedIn](#iniciar-sesión-en-linkedin)) y se vuelve a ejecutar la celda. |
| `browser.in_use` | Otra ventana de Chrome usa el perfil del proyecto. | Se cierra esa ventana y se vuelve a ejecutar la celda. |

### Guardar el notebook en git

El notebook se versiona sin salidas ni números de ejecución, con el formato que escribe Jupyter y con la versión de Python con la que se guardó en `language_info.version`. Con un kernel de esa versión, ejecutarlo y borrar después las salidas lo deja igual que el versionado; con otra versión, cambia `language_info.version`.

Después de ejecutarlo en Jupyter Lab, y antes de guardarlo en git, las salidas se borran con:

```sh
uv run jupyter nbconvert --clear-output --inplace notebooks/select_and_score_offers.ipynb
```

El comando siguiente devuelve el notebook a lo que tiene el índice de git:

- Cuándo: si el notebook no tiene cambios que conservar.
- Qué descarta: una ejecución, con su cambio de `language_info.version` si lo hay, las celdas añadidas para marcar y cualquier otro cambio no añadido con `git add`, también los que no son de la ejecución.
- Qué conserva: los cambios añadidos con `git add`.

```sh
git restore notebooks/select_and_score_offers.ipynb
```

`uv run pytest` falla y nombra el notebook en estos casos:

- Un notebook de `notebooks/` se guarda con salidas o con número de ejecución. También nombra la celda.
- El fichero no tiene el formato que escribe Jupyter.
- Una celda llama a `mark_offer`, `unmark_offer`, `build_mark_offer` o `build_unmark_offer` fuera de las dos funciones de la última celda.

## Marcar ofertas

La marca dice qué ha hecho la persona con una oferta guardada: `applied` si ya ha aplicado y `not_interested` si no le interesa. La ejecución siguiente descarta la oferta marcada con el motivo de su marca, no la puntúa y no la cuenta entre las mejores ni entre las que quedan fuera. Sin marca, la oferta vuelve a competir como las demás.

La última celda del notebook define `mark_offer(offer_id, mark)` y `unmark_offer(offer_id)`. Ninguna celda las llama: ejecutar el notebook entero no marca ni desmarca nada. Para marcar o desmarcar:

1. Se añade al final una celda con la llamada y el `offer_id` que muestran las listas, como `mark_offer("<offer_id>", "not_interested")`, y se ejecuta.
2. La celda muestra el título, la empresa, el `offer_id`, el enlace y la marca resultante, o «sin marca», y un aviso si la memoria no respondió (`memory_updated` es `False`). Si la llamada lanza un error esperado ([Errores](docs/REFERENCIA.md#errores)), muestra su texto sin traza.
3. La marca cuenta desde la siguiente ejecución de una de las celdas que seleccionan y puntúan.
4. Antes de guardar el notebook en git, se borra la celda añadida o se descarta con `git restore` ([Guardar el notebook en git](#guardar-el-notebook-en-git)).

Las reglas de la marca y los comandos para marcar fuera del notebook están en [Marcas](docs/REFERENCIA.md#marcas).

## LinkedIn

### Iniciar sesión en LinkedIn

`uv run python -m job_helper.login` abre una ventana de Google Chrome en la página de login de LinkedIn y espera. La persona escribe ahí su usuario y su contraseña; el código no lee campos ni cookies. Al cerrar la ventana, el comando termina con código 0.

La sesión queda en el perfil de Chrome `data/chrome-profile/`, que se conserva entre ejecuciones: no hay que volver a iniciar sesión mientras LinkedIn la mantenga. Chrome no abre el mismo perfil dos veces, así que antes se cierra cualquier ventana de Chrome que lo use; si no, el comando falla con `browser.in_use`. Un error de dominio sale por stderr y el comando termina con código 1.

### Límites del uso de LinkedIn

El acuerdo de usuario de LinkedIn prohíbe automatizar su web, y la cuenta que lo haga puede quedar restringida. La lectura de ofertas sigue estos límites:

- Solo lectura: una navegación por búsqueda y otra por oferta ([Lectura de LinkedIn](docs/REFERENCIA.md#lectura-de-linkedin)). El login solo abre la página de LinkedIn para que la persona escriba sus datos.
- Pocas búsquedas y pocas ofertas por ejecución y por día, con los topes de `criteria.yaml` ([Topes de la lectura](docs/REFERENCIA.md#topes-de-la-lectura)), y cada ejecución se lanza a mano desde la celda de LinkedIn del notebook.
- Parada ante un captcha o una verificación, sin ningún intento más.
- Sin técnicas para ocultar la automatización: sin scroll, paginación ni pausas artificiales.
- Sin visitar perfiles de personas: el adaptador lee las tarjetas de la búsqueda y el detalle de cada oferta abierta, nunca el perfil de nadie.

## Privacidad

Qué sale del ordenador:

- **Ollama.** La petición de puntuación lleva el perfil y la oferta a la dirección de `OLLAMA_BASE_URL`. Un servidor remoto los recibe. Lo que Ollama haga con ellos depende del modelo: uno de la nube de Ollama, como los terminados en `-cloud`, los reenvía fuera del ordenador, y el código no lo impide. Las peticiones solo van a esa dirección: no usan los proxies del entorno, no siguen redirecciones y llevan desactivado el trazado de LangSmith aunque el entorno lo active.
- **Qdrant.** Fuera de Ollama, el código solo envía datos de ofertas a Qdrant, en `127.0.0.1:6334`: el texto de las ofertas marcadas y los vectores con los que busca las parecidas. Qdrant está publicado solo en `127.0.0.1`, así que solo se llega desde este ordenador.
- **Mem0.** Guarda el texto tal cual, sin inferencia: no llama a ningún LLM ni pide claves. Los embeddings se calculan en Ollama y, con Ollama local, nada sale del ordenador. La telemetría de Mem0 y la de Qdrant están desactivadas.
- **El perfil** no va a ningún otro servicio.
- **LinkedIn.** La persona escribe su usuario y su contraseña en la ventana de Chrome; el código no lee campos ni cookies.

Qué se queda en el ordenador, en `data/`:

- La base de datos guarda los datos básicos de las ofertas y sus notas, no el texto del perfil ni de los criterios; los motivos que escribe el modelo pueden citar datos del perfil o de la oferta ([Estado guardado de las ofertas](docs/REFERENCIA.md#estado-guardado-de-las-ofertas)).
- El registro de actividad no copia el perfil, los criterios, los datos de las ofertas salvo su URL, ni las respuestas del modelo ([Registro de la actividad](docs/REFERENCIA.md#registro-de-la-actividad)).
- Los mensajes de error no copian el texto del perfil, de las ofertas ni de la respuesta del modelo ([Errores](docs/REFERENCIA.md#errores)).

## Comprobaciones

| Comprobación | Comando |
| --- | --- |
| Tests | `uv run pytest` |
| Linter | `uv run ruff check` |
| Formato | `uv run ruff format --check` |
| Fronteras entre capas | `uv run lint-imports` |

Ruff excluye los ficheros de la instalación de APM (`.agents/`, `.claude/`, `.opencode/` y `apm_modules/`), y pytest solo recoge los tests de `tests/`. Qué cubren los tests está en [Pruebas](docs/ARCHITECTURE.md#pruebas).
