# job-helper

job-helper es una ayuda personal para la búsqueda de empleo. Hoy contiene la base del proyecto. El paquete Python `job_helper` tiene vacías sus tres capas: aplicación, dominio e infraestructura. La presentación es la carpeta `notebooks/`, fuera del paquete y sin notebooks. Completan la base las plantillas del perfil y de los criterios, los tests, el linter y la verificación de fronteras entre capas.

## Estado

Existe:

- El proyecto uv con Python 3.13 y `uv.lock` versionado.
- El paquete `src/job_helper/` con las capas de aplicación, dominio e infraestructura (adaptadores `browser/`, `ai/` y `storage/`) y la raíz de composición `composition.py`, todos sin lógica.
- La carpeta `notebooks/` de la presentación, fuera del paquete y sin notebooks.
- Las plantillas `profile.example.md` y `criteria.example.yaml`, con datos inventados. Ver [Perfil y criterios](#perfil-y-criterios).
- Un test que importa el paquete, sus capas y sus adaptadores.
- Un test que comprueba la estructura de las plantillas y que git ignora los ficheros reales.
- Los contratos de import-linter que protegen las fronteras entre capas.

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

## Límites del uso de LinkedIn

El acuerdo de usuario de LinkedIn prohíbe automatizar su web, y la cuenta que lo haga puede quedar restringida. Las issues que añadan la lectura de ofertas seguirán estos límites:

- Solo lectura.
- Pocas búsquedas y pocas ofertas por ejecución, y cada ejecución se lanza a mano.
- Parada ante un captcha o una verificación.
- Sin técnicas para ocultar la automatización.
- Sin visitar perfiles de personas.

## Arquitectura

El mapa de capas, las rutas y los contratos de fronteras están en [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).
