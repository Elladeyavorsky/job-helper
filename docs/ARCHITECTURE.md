# Arquitectura

Estas rutas son la única referencia válida para ubicar archivos.

job-helper es un único paquete Python, `job_helper`, gestionado con uv y organizado en cuatro capas: presentación, aplicación, dominio e infraestructura. La presentación es el notebook de `notebooks/`, fuera del paquete, y el comando `src/job_helper/login.py` (`python -m job_helper.login`), dentro del paquete. La tabla da la ruta y el contenido de cada capa; la columna «Estado» distingue lo que existe en el repositorio de lo previsto.

Los códigos de regla (R-GEN-04, R-PRE-04…) son los de la guía de arquitectura en capas que siguen los agentes del proyecto, `layered-architecture-guideline`.

## Mapa de capas

| Rol | Ruta o glob | Estado | Notas |
| --- | --- | --- | --- |
| Presentación | `notebooks/*.ipynb`, `src/job_helper/login.py` | Carpeta con `select_and_score_offers.ipynb`, con una celda para los ficheros locales y otra para LinkedIn | Interfaz de la persona. Fuera del paquete. |
| Aplicación | `src/job_helper/application/` | Paquete con los casos de uso y sus resultados, los puertos de salida (la lista está en la API pública de `job_helper.application`, en «Módulos»), los resúmenes por oferta (con `OfferMarkSummary`, el de una oferta marcada) y el reintento de la puntuación que comparten | Casos de uso y puertos de salida que la infraestructura implementa. |
| Dominio | `src/job_helper/domain/` | Paquete con `Profile`, `Criteria` (con las búsquedas planificadas, `SearchQuery`), `Offer`, `Modality`, la identidad de una oferta (`OfferIdentity` y `same_identity`), la selección de ofertas (`select_offers`, con la marca `OfferMark` y sus motivos `applied` y `not_interested`, que van tras `duplicate` y antes de las exclusiones), la puntuación de ofertas (`RubricAspect`, `score_offer`, `best_offers` y el reparto `rank_offers`), el seguimiento de las ofertas guardadas (`offer_tracking.py`: `OfferStatus`, `TrackedOffer`, `review_offers`, `scoring_fingerprint`, `reuse_score`, `record_sighting` y `find_by_offer_id`), la actividad en LinkedIn (`linkedin_activity.py`: `ActivityEvent`, `StopReason`, `ActivityEntry`, `opened_offers_on` y `ReadingBudget`), la tarjeta de resultados de una búsqueda (`offer_card.py`: `OfferCard`, `DiscardReason` y `discard_reason`), la memoria de ofertas marcadas (`offer_memory.py`: `MarkedOffer`, `MemoryChanges`, `SIMILAR_OFFERS_LIMIT`, `marked_offer`, `memory_changes` y `similar_offers`), la oferta parecida que llega a la puntuación (`similar_offer.py`: `SimilarOffer`) y los errores de dominio | Conceptos y reglas de negocio, sin entrada/salida ni frameworks. `OfferMark` vive en `offer_selection.py` porque `offer_tracking.py` ya importa de ese módulo: definirla en `offer_tracking.py` crearía un ciclo (R-GEN-04). Por lo mismo, `SimilarOffer` tiene módulo propio: `offer_tracking.py` la usa en `scoring_fingerprint` y `offer_memory.py` importa de `offer_tracking.py`. |
| Infraestructura | `src/job_helper/infrastructure/` | Paquete con cuatro adaptadores | Un subpaquete por adaptador, independientes entre sí. |
| Infraestructura: navegador | `src/job_helper/infrastructure/browser/` | Paquete con `ChromeLinkedInSession`, que implementa `LinkedInSession`, y `ChromeOfferBoard`, que implementa `OfferBoard` | Abre Google Chrome con Playwright y un perfil persistente. `ChromeLinkedInSession` deja que la persona inicie sesión en LinkedIn y comprueba si la sesión sigue abierta; no lee campos ni cookies. Qué hacen `ChromeOfferBoard.search` y `ChromeOfferBoard.open_offer` está en [Lectura de LinkedIn](REFERENCIA.md#lectura-de-linkedin). Los selectores y la dirección de búsqueda viven en módulos propios. Único sitio autorizado a importar Playwright (contrato 4). |
| Infraestructura: IA | `src/job_helper/infrastructure/ai/` | Paquete con `OllamaOfferScorer`, el esquema de la respuesta del modelo y la petición al modelo | Único sitio autorizado a importar LangChain. LangGraph no es dependencia del proyecto; el contrato 3 lo prohíbe fuera de este adaptador. El cliente `ollama` lo importan este adaptador y el de memoria (contrato 3). Traduce los fallos de la respuesta y de Ollama a errores de dominio. |
| Infraestructura: almacenamiento | `src/job_helper/infrastructure/storage/` | Paquete con `MarkdownProfileSource`, `YamlCriteriaSource`, `YamlOfferSource`, los esquemas Pydantic de los criterios y de las ofertas, `SqliteOfferStore` y `TextActivityLog` | Carga `profile.md`, `criteria.yaml` y `offers.yaml`, guarda el estado de las ofertas con `sqlite3` en `data/offers.sqlite3` (esquema 2, con la descripción de la oferta; una base en esquema 1 se migra al abrirla), anota la actividad en LinkedIn en `data/linkedin_activity.log` y traduce sus fallos a errores de dominio. |
| Infraestructura: memoria | `src/job_helper/infrastructure/memory/` | Paquete con `Mem0OfferMemory`, que implementa `OfferMemory`, y `LocalOllamaEmbedding`, el embedder de Mem0 con un cliente de Ollama que no usa proxies del entorno ni descarga modelos | Guarda las ofertas marcadas con Mem0 sin inferencia, en Qdrant, con embeddings de `nomic-embed-text` en Ollama; los ficheros propios de Mem0 van a `data/mem0/`. Crea `mem0.Memory` en la primera llamada y apaga la telemetría de Mem0 antes de importarlo. Traduce a `memory.unreachable` los fallos de conexión con Qdrant y los de Ollama al calcular el embedding. Único sitio autorizado a importar Mem0 y el cliente de Qdrant (contrato 6). |
| Shared | — | No existe | Se crea en `src/job_helper/shared/` cuando una pieza genérica la necesite. |
| Platform | — | No aplica | |
| Raíz de composición | `src/job_helper/composition.py` | Módulo con `build_check_profile_and_criteria`, `build_select_offers`, `build_score_offers`, `build_select_and_score_offers`, `build_mark_offer`, `build_unmark_offer`, `build_log_in_to_linkedin`, `build_read_and_select_linkedin_offers`, las rutas por defecto de los ficheros de la persona, de la base de datos (`DATABASE_PATH`), del registro de actividad (`ACTIVITY_LOG_PATH`), del perfil de Chrome (`CHROME_PROFILE_PATH`) y de los ficheros de Mem0 (`MEMORY_DATA_PATH`, `data/mem0`), la dirección de Qdrant (`QDRANT_URL`, `http://127.0.0.1:6334`), la ruta del `.env` (`ENV_PATH`) y la lectura de la configuración de Ollama (`read_ollama_settings`). Cada `build_*` crea su caso de uso con los cargadores que necesita. Los que puntúan reciben `OllamaOfferScorer`. Los que seleccionan y puntúan y los que marcan y desmarcan reciben `SqliteOfferStore` y `Mem0OfferMemory`. `build_log_in_to_linkedin` recibe `ChromeLinkedInSession`, y `build_read_and_select_linkedin_offers`, `ChromeLinkedInSession`, `ChromeOfferBoard`, `SqliteOfferStore`, `TextActivityLog`, `OllamaOfferScorer` y `Mem0OfferMemory` | Único sitio autorizado a crear y conectar las dependencias concretas. |
| Pruebas | `tests/` | Existente, con `domain/`, `application/`, `infrastructure/storage/`, `infrastructure/ai/`, `infrastructure/browser/` e `infrastructure/memory/`, y en la raíz `test_login.py`, `test_package_imports.py`, `test_config_templates.py`, `test_composition.py`, `test_dependencies.py`, `test_docker_compose.py` y `test_notebooks.py` | Árbol paralelo al paquete (R-TST-05). |

## Módulos

- Cómo se reconoce un módulo: el proyecto tiene un solo módulo, el paquete `job_helper`, organizado por capa.
- API pública: lo que exporta el `__init__.py` de cada capa.
  - `job_helper.domain`: `Profile`, `Criteria` y sus partes, `RubricAspect`, `Offer`, `OfferIdentity`, `same_identity`, `Modality`, `select_offers`, `OfferSelection`, `RejectedOffer`, `Rejection`, `RejectionReason`, `OfferMark`, `score_offer`, `best_offers`, `rank_offers`, `OfferRanking`, `LeftOutOffer`, `LeftOutReason`, `BEST_OFFERS_LIMIT`, `AspectScore`, `ScoredOffer`, `OfferStatus`, `StoredScore`, `TrackedOffer`, `Sighting`, `OfferReview`, `review_offers`, `scoring_fingerprint`, `reuse_score`, `record_sighting`, `find_by_offer_id`, `SearchQuery`, `ActivityEvent`, `StopReason`, `ActivityEntry`, `opened_offers_on`, `ReadingBudget`, `OfferCard`, `DiscardReason`, `discard_reason`, `MarkedOffer`, `MemoryChanges`, `SIMILAR_OFFERS_LIMIT`, `marked_offer`, `memory_changes`, `similar_offers`, `SimilarOffer`, `DomainError`, `Kind`, `domain_error` y `fail`.
  - `job_helper.application`: `CheckProfileAndCriteria`, `ProfileAndCriteriaCheck`, `SelectOffers`, `SelectedOffers`, `OfferSummary`, `RejectionSummary`, `ScoreOffers`, `ScoredOffers`, `ScoredOfferSummary`, `AspectScoreSummary`, `UnscoredOfferSummary`, `SelectAndScoreOffers`, `SelectedAndScoredOffers`, `LeftOutOfferSummary`, `MarkOffer`, `UnmarkOffer`, `OfferMarkSummary`, `ReadLinkedInOffers`, `LinkedInReading`, `ReadAndSelectLinkedInOffers`, `LinkedInSelection`, `LogInToLinkedIn`, `ProfileSource`, `CriteriaSource`, `OfferSource`, `OfferScorer`, `OfferStore`, `ActivityLog`, `OfferBoard`, `LinkedInSession`, `OfferMemory` y `DomainError`, reexportado para que la presentación lo reciba de la aplicación (R-PRE-04).
  - `job_helper.infrastructure.storage`: `MarkdownProfileSource`, `YamlCriteriaSource`, `YamlOfferSource`, `SqliteOfferStore` y `TextActivityLog`.
  - `job_helper.infrastructure.ai`: `OllamaOfferScorer`.
  - `job_helper.infrastructure.browser`: `ChromeLinkedInSession` y `ChromeOfferBoard`.
  - `job_helper.infrastructure.memory`: `Mem0OfferMemory`.

## Framework

| Ruta impuesta | Rol | Restricción |
| --- | --- | --- |
| `src/job_helper/login.py` | Presentación | Punto de entrada `python -m job_helper.login`, fuera de las rutas de los casos de uso. De `job_helper` solo importa `job_helper.application` y `job_helper.composition`. Captura `DomainError`, imprime su texto en stderr y devuelve 1. |
| `notebooks/*.ipynb` (Jupyter) | Presentación | De `job_helper` solo importa `job_helper.application` y `job_helper.composition`; la regla no limita otras librerías, como `dotenv`. Celdas delgadas: sin negocio (R-PRE-02, R-EST-08). |
| `pyproject.toml`, `uv.lock`, `.python-version` (uv) | Configuración | Python 3.13. `uv.lock` versionado. |
| `docker-compose.yml` (Docker Compose) | Configuración | Docker es solo para Qdrant: un servicio `qdrant` en el proyecto `job-helper`, contenedor `job-helper-qdrant`, publicado en `127.0.0.1:6334` para no chocar con otro Qdrant en el 6333, con los datos en `data/qdrant`. Ollama y el paquete corren fuera de Docker. |

## Intensidad y organización

- Intensidad:
  - `job_helper`: completa. El proyecto fijó las cuatro capas desde el principio, antes de la primera regla de negocio.
- Variante: invertida (R-GEN-03). El dominio y la aplicación definen los puertos; la infraestructura los implementa.
- Organización: solo por capa.
- Nombres de archivo: `snake_case.py` (PEP 8).
- Unidades por archivo: un concepto de dominio por módulo, con sus value objects; un caso de uso por módulo, con su DTO de resultado; un puerto por módulo; un adaptador por módulo. Lo que comparten varios casos de uso vive en su propio módulo de la aplicación: los resúmenes por oferta en `offer_summaries.py` y el reintento de la puntuación en `scoring_retry.py`.
- Datos del dominio: `@dataclass(frozen=True, kw_only=True)`, con tuplas para las colecciones. Las reglas se comprueban en `__post_init__` y fallan con la fábrica de errores.

## Estilo de los casos de uso

Clases que reciben sus dependencias por constructor, con argumentos solo por nombre, y exponen `execute`. El estilo es único en todos los módulos (R-PAR-08). `ReadLinkedInOffers` recibe, entre ellas, `OfferStore`: carga las ofertas guardadas una vez al empezar y descarta cada tarjeta con `discard_reason` antes de abrirla. Las tarjetas son las `OfferCard` que devuelve `OfferBoard.search`, no URL. `ReadAndSelectLinkedInOffers` carga el perfil con `ProfileSource`, comprueba la sesión con `LinkedInSession` y después llama a `ReadLinkedInOffers` y a `SelectAndScoreOffers` (ver «Excepciones y decisiones»).

## Errores de dominio

- Cómo se entregan (excepciones o valores de error): excepciones, la forma natural de Python (R-ERR-05).
- Dónde vive el catálogo: `src/job_helper/domain/errors.py`, con la fábrica única `domain_error` y el atajo `fail`. Cada `DomainError` lleva `kind`, `code` (`etiqueta.razón`), `source` y `field`. Los códigos, con su `source` y su `field`, están en [Errores](REFERENCIA.md#errores).
  - `MEMORY_UNREACHABLE`, en `application/offer_memory.py`, es el código `memory.unreachable` que capturan los casos de uso.
  - Su texto nombra `source` y el campo y nunca un valor de los ficheros, de la base de datos, del registro ni de la respuesta del modelo.
  - La infraestructura traduce los fallos de lectura, de validación, de SQLite y de Ollama a estos códigos y conserva la causa, salvo en `model.invalid` (ver «Excepciones y decisiones»).
- `kind` además de VALIDATION, NOT_FOUND y CONFLICT: UNAVAILABLE, para un servicio externo que no responde (`model.unreachable` y `memory.unreachable`), que pide un captcha o una verificación (`linkedin.captcha` y `linkedin.verification`) o que no tiene la sesión iniciada (`linkedin.session`).
- Qué se hace fuera del dominio (protocolo, logs, trazabilidad): el notebook captura `DomainError`, que recibe de `job_helper.application`, muestra su texto sin traza y no muestra el resultado. En la celda de LinkedIn añade, con `linkedin.session`, la instrucción de iniciar sesión con `job_helper.login` y, con `browser.in_use`, la de cerrar la ventana de Chrome que usa el perfil. `login.py` hace lo mismo con su salida de error. Cualquier otro error sube con la traza de Python. `ReadLinkedInOffers` no deja salir `linkedin.captcha` ni `linkedin.verification`: los convierte en el motivo de parada de su resultado. Salta la oferta cuyo `open_offer` falla con `offer.invalid` y la anota como `offer_skipped`; el `offer.invalid` de otra llamada sube. Descartar una tarjeta (palabra excluida del título u oferta ya guardada) no es un error: la lectura la salta sin anotarla ni gastar topes. `SelectAndScoreOffers`, `MarkOffer` y `UnmarkOffer` capturan solo `memory.unreachable` y siguen sin memoria: el primero lo indica con `memory_available` en `False` y no vuelve a llamar a la memoria en esa ejecución; los otros dos, con `memory_updated` en `False`, después de guardar la marca en SQLite. El notebook muestra un aviso en esos casos.

## Verificación de fronteras

- Herramienta: import-linter, dependencia de desarrollo. Los contratos viven en `[tool.importlinter]` de `pyproject.toml`.
- Comando: `uv run lint-imports`

Contratos:

1. Capas: `job_helper.composition` > `job_helper.infrastructure` > `job_helper.application` > `job_helper.domain`. Cada capa importa solo las de debajo.
2. Independencia: `job_helper.infrastructure.browser`, `job_helper.infrastructure.ai`, `job_helper.infrastructure.memory` y `job_helper.infrastructure.storage` no se importan entre sí.
3. LangChain, LangGraph y el cliente de Ollama (`langchain`, `langchain_core`, `langchain_ollama`, `langgraph`, `ollama`) prohibidos fuera de `job_helper.infrastructure.ai`. Ignora también los imports de `ollama` que hace `job_helper.infrastructure.memory` y sus submódulos.
4. Playwright (`playwright`) prohibido fuera de `job_helper.infrastructure.browser`.
5. PyYAML (`yaml`), Pydantic (`pydantic`) y `sqlite3` prohibidos en `job_helper.domain` y `job_helper.application`.
6. Mem0 (`mem0`) y el cliente de Qdrant (`qdrant_client`) prohibidos fuera de `job_helper.infrastructure.memory`.

Los contratos 3, 4 y 6 revisan todo el paquete `job_helper` e ignoran solo los imports que hacen el adaptador autorizado y sus submódulos. Así `job_helper.composition` puede importar ese adaptador sin romper el contrato por la cadena indirecta, y un import en `job_helper/__init__.py` también se detecta. El contrato 3 cubre solo los cinco paquetes que nombra: otro paquete de LangChain, como `langchain_community`, no queda cubierto, ni tampoco `httpx` ni `langsmith`, que el adaptador también importa. `httpx` tampoco lo cubre ningún contrato en el adaptador de memoria.

R-EST-06, un DEBERÍA, pide verificar R-GEN-04, R-DOM-01, R-PRE-04, R-SHR-01 y R-EST-02 en integración continua. Este proyecto ejecuta la verificación en local ([Excepciones y decisiones](#excepciones-y-decisiones)).

## Pruebas

`tests/` sigue el árbol del paquete. Ningún test lee los ficheros reales de la persona ni los de `data/`: usan las plantillas, copias modificadas y bases de datos y registros en un directorio temporal.

- Dominio y casos de uso: datos en memoria; la lectura de LinkedIn, con un portal simulado, sin navegador.
- `storage/`: los tres cargadores, `SqliteOfferStore` y `TextActivityLog`.
- `browser/`: dobles de Playwright; no abren Chrome ni LinkedIn.
- `ai/`: un modelo de chat falso de LangChain o el cliente real de Ollama con el transporte de httpx sustituido, que responde, no conecta, agota la espera o corta la respuesta sin abrir ninguna conexión. La suite pasa sin Ollama arrancado.
- `memory/`: dobles de Mem0 y servidores de bucle local en lugar de Qdrant y Ollama; no conectan con ninguna dirección fuera de `127.0.0.1`. La suite pasa sin Qdrant arrancado.
- Raíz de `tests/`: el comando de login, la raíz de composición, los imports del paquete y sus capas, la estructura de las plantillas, que git ignora los ficheros reales, la base de datos y el registro, las dependencias y los contratos de `pyproject.toml`, y que `docker-compose.yml` solo levanta Qdrant en `127.0.0.1` y en el puerto de `QDRANT_URL`.
- `test_notebooks.py` lee el notebook sin ejecutarlo: que se guarda sin salidas y con el formato que escribe Jupyter, qué importa de `job_helper`, que carga `.env` y crea sus casos de uso con la raíz de composición, que la celda de LinkedIn distingue `linkedin.session` y `browser.in_use`, que muestra el `offer_id` de cada oferta, que define `mark_offer` y `unmark_offer` y ninguna celda las llama, y que git no lo ignora.

## Excepciones y decisiones

Cualquier salto de un INV o desviación de un DEBERÍA se registra aquí.

| Fecha | Regla | Decisión | Motivo |
| --- | --- | --- | --- |
| 2026-12-01 | R-EST-06 | import-linter se ejecuta en local; el proyecto no tiene integración continua. | Proyecto personal sin CI. |
| 2026-12-08 | R-PRE-04 | La restricción de `notebooks/*.ipynb` en la tabla «Framework» no la comprueba import-linter. `tests/test_notebooks.py` comprueba que `select_and_score_offers.ipynb` solo importa de `job_helper` los módulos `job_helper.application` y `job_helper.composition`; un notebook nuevo se revisa a mano hasta que el test lo cubra. | import-linter solo analiza paquetes Python, no ficheros `.ipynb`. |
| 2026-12-08 | R-ERR-03 | `model.invalid` de `OLLAMA_BASE_URL` sale sin causa: ni `__cause__` ni `__context__`. | La excepción de `urllib.parse` copia en su texto trozos de la dirección, que pueden incluir la contraseña (R-ERR-04). |
| 2026-12-10 | R-APL-04, R-GEN-06 | `ReadAndSelectLinkedInOffers` llama a los casos de uso `ReadLinkedInOffers` y `SelectAndScoreOffers`; el segundo lo recibe como una función que lo crea sobre un `OfferSource` en memoria con lo leído. | Decisión de la persona: la lectura y la selección ya existen como casos de uso y se reutilizan sin repetir su orquestación. |
