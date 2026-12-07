# job-helper

job-helper es una ayuda personal para la búsqueda de empleo. Hoy carga y valida el perfil y los criterios de la persona. El paquete Python `job_helper` tiene tres capas: dominio, aplicación e infraestructura. La presentación es la carpeta `notebooks/`, fuera del paquete y sin notebooks. Completan la base las plantillas del perfil y de los criterios, los tests, el linter y la verificación de fronteras entre capas.

## Estado

Existe:

- El proyecto uv con Python 3.13 y `uv.lock` versionado.
- El dominio, con los modelos del perfil (`Profile`), los criterios (`Criteria`) y la oferta (`Offer`), la modalidad (`remote`, `hybrid` u `onsite`) y el catálogo de errores. Los criterios y la oferta comprueban sus reglas al crearse.
- La aplicación, con el caso de uso `CheckProfileAndCriteria` y sus dos puertos, `ProfileSource` y `CriteriaSource`.
- El adaptador `storage/`, que carga `profile.md` y `criteria.yaml` y los valida. Los adaptadores `browser/` y `ai/` siguen vacíos.
- La raíz de composición `composition.py`, que crea el caso de uso con los dos cargadores. Ver [Comprobar el perfil y los criterios](#comprobar-el-perfil-y-los-criterios).
- La carpeta `notebooks/` de la presentación, fuera del paquete y sin notebooks.
- Las plantillas `profile.example.md` y `criteria.example.yaml`, con datos inventados. Ver [Perfil y criterios](#perfil-y-criterios).
- Tests del dominio y del caso de uso, que construyen sus datos en memoria, y tests de los dos cargadores y de la raíz de composición, que usan las plantillas y copias modificadas en un directorio temporal. Ninguno lee los ficheros reales.
- Tests que importan el paquete y sus capas, que comprueban la estructura de las plantillas y que git ignora los ficheros reales, y que comprueban las dependencias y los contratos de fronteras de `pyproject.toml`.
- Los contratos de import-linter que protegen las fronteras entre capas y dejan PyYAML y Pydantic fuera del dominio y la aplicación.

Previsto:

- Una lista diaria con las 5 ofertas de LinkedIn que mejor encajan con el perfil de la persona.
- La lectura de ofertas con Playwright sobre Chrome.
- La valoración de las ofertas con un modelo local de Ollama a través de LangChain y LangGraph.
- Un notebook de Jupyter como interfaz.

## Requisitos

- macOS.
- [uv](https://docs.astral.sh/uv/).
- Python 3.13. Si no está instalado, `uv sync` lo descarga según `.python-version`.
- Google Chrome. Previsto: el proyecto aún no lo usa.
- Ollama nativo de macOS, con el servidor en `http://localhost:11434`. Previsto: el proyecto aún no lo usa.

## Instalación y comandos

`uv sync` crea `.venv/` con las dependencias. `uv run playwright install chromium` descarga Chromium para Playwright. La tercera línea crea el `.env` local a partir de `.env.example` solo si no existe, así que no pisa uno ya relleno; git lo ignora.

```sh
uv sync
uv run playwright install chromium
[ -f .env ] || cp .env.example .env
```

`.env.example` trae las claves `GITHUB_TOKEN`, `OLLAMA_BASE_URL` y `OLLAMA_MODEL`. Los valores reales van en `.env`, que no se versiona.

| Comprobación | Comando |
| --- | --- |
| Tests | `uv run pytest` |
| Linter | `uv run ruff check` |
| Formato | `uv run ruff format --check` |
| Fronteras entre capas | `uv run lint-imports` |

Ruff excluye los ficheros de la instalación de APM (`.agents/`, `.claude/`, `.opencode/` y `apm_modules/`), y pytest solo recoge los tests de `tests/`.

## Perfil y criterios

job-helper puntuará las ofertas frente a dos ficheros de la persona, en la raíz del repositorio:

- `profile.md`: el perfil en Markdown (resumen, experiencia, formación, stack, idiomas, qué busca, qué no quiere y ejemplos de ofertas).
- `criteria.yaml`: las búsquedas, los límites, las preferencias, las exclusiones, los idiomas aceptados, las indicaciones para el modelo, la rúbrica de puntuación y sus reglas.

Cada fichero se crea copiando su plantilla y se rellena en local. Cada línea copia solo si el fichero real no existe, así que no pisa un perfil ni unos criterios ya rellenos:

```sh
[ -f profile.md ] || cp profile.example.md profile.md
[ -f criteria.yaml ] || cp criteria.example.yaml criteria.yaml
```

Los comentarios de `criteria.example.yaml` explican cada campo.

`.gitignore` deja fuera `profile.md` y `criteria.yaml` de la raíz, así que los ficheros reales no se suben. Las plantillas sí se versionan.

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

## Límites del uso de LinkedIn

El acuerdo de usuario de LinkedIn prohíbe automatizar su web, y la cuenta que lo haga puede quedar restringida. Las issues que añadan la lectura de ofertas seguirán estos límites:

- Solo lectura.
- Pocas búsquedas y pocas ofertas por ejecución, y cada ejecución se lanza a mano.
- Parada ante un captcha o una verificación.
- Sin técnicas para ocultar la automatización.
- Sin visitar perfiles de personas.

## Arquitectura

El mapa de capas, las rutas y los contratos de fronteras están en [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).
