# Arquitectura

`job_helper` es un paquete Python organizado en capas. El notebook y el comando de inicio de sesión forman la presentación. Ambos llaman a casos de uso vinculados por la raíz de composición.

## Mapa de capas

| Rol | Ruta | Responsabilidad |
| --- | --- | --- |
| Presentación | `notebooks/select_and_score_offers.ipynb`, `src/job_helper/login.py` | Llama a los casos de uso y presenta sus resultados y errores. |
| Composición | `src/job_helper/composition.py` | Construye los casos de uso, conecta los adaptadores y fija las rutas por defecto. |
| Infraestructura | `src/job_helper/infrastructure/` | Implementa los puertos para Chrome, almacenamiento, memoria y documentos. |
| Aplicación | `src/job_helper/application/` | Orquesta los casos de uso y expone sus puertos y resultados. |
| Dominio | `src/job_helper/domain/` | Define los datos y las reglas de puntuación, selección, seguimiento, riesgo y presupuesto. |

Las dependencias van de composición a infraestructura, de infraestructura a aplicación y de aplicación a dominio. Los adaptadores de infraestructura son independientes entre sí.

## Módulos

### Dominio

- `criteria.py`, `company.py`, `seniority.py` y `profile_terms.py` representan y validan lo que se usa para seleccionar y puntuar.
- `fit_score.py` calcula las seis notas y las razones. `offer_scoring.py` ordena la shortlist y clasifica las ofertas que quedan fuera.
- `offer_card.py` filtra tarjetas. `offer_selection.py` aplica marcas, duplicados y exclusiones de detalle. `languages.py` reconoce idiomas. `offer_detail_text.py` extrae señales y tamaño del HTML.
- `offer_tracking.py` reúne estado, origen, marca y detalle guardado. `counts_as_known` define qué identificadores se omiten en LinkedIn y `mark_of` aplica una marca por identidad en todos los orígenes.
- `application_documents.py` prioriza hechos del CV y contrasta términos con el detalle de la oferta.
- `risk_signal.py` identifica señales. `volume_budget.py` mantiene los topes de una lectura. `linkedin_activity.py` define los eventos y su recuento diario.
- `offer_memory.py` determina qué marcas sincronizar y qué parecidas mostrar. `errors.py` contiene el catálogo de errores.

### Aplicación

- `CheckProfileAndCriteria` valida las entradas y resume búsquedas y términos del stack. `SelectOffers` filtra las ofertas de un fichero y `ScoreOffers` calcula una shortlist sin usar almacenamiento.
- `SelectAndScoreOffers` revisa y guarda el fichero local. `SelectLinkedInOffers` revisa el resultado de la lectura junto con los detalles pendientes o excluidos. Ambos comparten el formato de resultados de `shortlist_result.py` y los resúmenes de `offer_summaries.py`. La similitud se añade después del ranking.
- `ReadAndSelectLinkedInOffers` carga perfil y criterios e invoca `ReadLinkedInOffers` y `SelectLinkedInOffers`. La lectura comprueba `RunBlocker`, consulta los identificadores de `OfferStore`, usa `ActivityLog` para el presupuesto y trabaja con un `OfferReader` dentro de `OfferBoard.open_reading()`. La comprobación de `LinkedInSession` ocurre dentro de esa lectura y antes de buscar.
- `PrepareApplicationDocuments` toma la shortlist y reúsa el detalle de SQLite por origen e identificador. Lee el CV, pide una propuesta de carta y guarda los dos borradores por oferta.
- `ReadLinkedInOffers` es el dueño de la parada por riesgo. Persiste el bloqueo, anota la parada y el fin, guarda un parcial y vuelve a lanzar el error. `MarkOffer` y `UnmarkOffer` cambian las marcas y sincronizan `OfferMemory`.

Los casos de uso reciben dependencias por constructor con argumentos por nombre y exponen `execute`. Su API pública vive en `application/__init__.py`. Los datos del dominio se representan con dataclasses inmutables y tuplas.

### Infraestructura y composición

| Adaptador | Implementación |
| --- | --- |
| `browser/` | `ChromeOfferBoard` comparte un contexto y una página con `ChromeLinkedInSession` durante la lectura. Los selectores y las etiquetas viven en `linkedin_selectors.py`. `linkedin_search_url.py` construye la URL para la interfaz anterior. La composición llama a `run_outside_event_loop` con la ejecución completa para mantener Playwright en un solo hilo aunque Jupyter tenga un bucle activo. |
| `storage/` | `MarkdownProfileSource`, `YamlCriteriaSource` y `YamlOfferSource` cargan los ficheros. `SqliteOfferStore` gestiona el esquema v3, la copia y la migración. `FileRunBlocker` persiste `data/run-block` y `TextActivityLog` escribe `data/linkedin_activity.log`. |
| `memory/` | `Mem0OfferMemory` guarda ofertas marcadas en Qdrant con `infer=False`. `LocalOllamaEmbedding` sirve los embeddings con Ollama. La memoria se abre en la primera llamada, con la telemetría apagada. |
| `documents/` | `OllamaApplicationComposer` llama por HTTP al modelo local para redactar cartas y priorizar el CV. `WordApplicationDocumentWriter` guarda el par de documentos en formatos editables. |

`composition.py` define los constructores `build_*`, las rutas del perfil, los criterios y las ofertas, y las de datos, incluido `RUN_BLOCK_PATH`. `OLLAMA_BASE_URL` configura la memoria y `OLLAMA_APPLICATION_MODEL` el modelo local de candidaturas. Qdrant usa `http://127.0.0.1:6334`.

## Errores de dominio

El catálogo vive en `domain/errors.py`. `domain_error` y `fail` crean `DomainError` con código, categoría, fuente y campo. Los adaptadores traducen los fallos previstos y conservan su causa. La presentación importa `DomainError` de la aplicación y muestra su texto. [Catálogo de errores](REFERENCIA.md#errores)

La lectura anota y salta una apertura cuyo detalle falla con `offer.invalid`. Para `linkedin.risk` conserva la señal en `field` y la URL sin query ni fragmento en `source`. La aplicación traduce `memory.unreachable` a los indicadores `memory_available` o `memory_updated`, según el resultado.

## Verificación de fronteras

Los contratos están en `pyproject.toml` y se verifican con `uv run lint-imports`.

- Las capas solo pueden importar hacia dentro. Los adaptadores `browser`, `storage` y `memory` quedan independientes.
- Solo `browser` puede importar Playwright.
- Solo `memory` puede importar el cliente de Python de Ollama, Mem0 y el cliente de Qdrant.
- Los módulos de LangChain, LangGraph y LangSmith quedan fuera de `job_helper`.
- PyYAML, Pydantic y `sqlite3` quedan fuera de dominio y aplicación.

La excepción de importación de cada librería externa se limita al adaptador que implementa su puerto. El notebook y el comando de login importan de `job_helper` solo la aplicación y la composición. Las pruebas estáticas verifican ese límite.

## Framework y pruebas

`uv` fija las dependencias en `uv.lock` y la versión de Python en `.python-version`. Jupyter ejecuta el notebook, Google Chrome sirve la sesión con Playwright, y Docker Compose levanta Qdrant con sus datos en `data/qdrant/`.

`tests/` sigue el árbol del paquete. Dominio y aplicación usan datos inventados. Almacenamiento prueba los cargadores, la migración, el bloqueo y el registro en copias temporales. Los tests de navegador usan dobles de Playwright y HTML ficticio. Los de memoria usan dobles y servidores locales de prueba. Los tests de la raíz verifican también las plantillas, el cableado, los contratos y que el notebook se guarda sin salidas.

## Excepciones y decisiones

| Fecha | Regla | Decisión |
| --- | --- | --- |
| 2026-12-01 | R-EST-06 | Los contratos se verifican en local. El proyecto carece de integración continua. |
| 2026-12-08 | R-PRE-04 | `tests/test_notebooks.py` verifica los imports del notebook, porque import-linter analiza paquetes Python. |
| 2026-12-11 | R-APL-04, R-GEN-06 | `ReadAndSelectLinkedInOffers` compone los casos de lectura y selección de LinkedIn. El origen local conserva su propio caso de uso y comparte la rúbrica y el formato de la shortlist. |
