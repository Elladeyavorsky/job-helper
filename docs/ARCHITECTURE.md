# Mapa de capas

Estas rutas son la única referencia válida para ubicar archivos. La plantilla se adapta al proyecto, nunca al revés.

job-helper es un único paquete Python, `job_helper`, gestionado con uv. Aplicación, dominio e infraestructura son paquetes vacíos de `job_helper`. La presentación es la carpeta `notebooks/`, fuera del paquete, que solo contiene `.gitkeep`. La lógica llega en issues posteriores. La columna «Estado» distingue lo que existe en el repositorio de lo previsto.

## Mapa de capas

| Rol | Ruta o glob | Estado | Notas |
| --- | --- | --- | --- |
| Presentación | `notebooks/*.ipynb` | Carpeta existente, solo con `.gitkeep` | Interfaz de la persona. Fuera del paquete. |
| Aplicación | `src/job_helper/application/` | Paquete vacío | Casos de uso y puertos de salida que la infraestructura implementa. |
| Dominio | `src/job_helper/domain/` | Paquete vacío | Conceptos y reglas de negocio, sin entrada/salida ni frameworks. |
| Infraestructura | `src/job_helper/infrastructure/` | Paquete con tres adaptadores vacíos | Un subpaquete por adaptador, independientes entre sí. |
| Infraestructura: navegador | `src/job_helper/infrastructure/browser/` | Paquete vacío | Único sitio autorizado a importar Playwright (contrato 4). |
| Infraestructura: IA | `src/job_helper/infrastructure/ai/` | Paquete vacío | Único sitio autorizado a importar LangChain y LangGraph (contrato 3). |
| Infraestructura: almacenamiento | `src/job_helper/infrastructure/storage/` | Paquete vacío | Previsto: guardará en `data/` y `output/`, carpetas que aún no existen y que `.gitignore` deja fuera de git. |
| Shared | — | No existe | Se crea en `src/job_helper/shared/` cuando una pieza genérica la necesite. |
| Platform | — | No aplica | |
| Raíz de composición | `src/job_helper/composition.py` | Módulo sin lógica | Único sitio autorizado a crear y conectar las dependencias concretas. |
| Pruebas | `tests/` | Existente, con `test_package_imports.py` y `test_config_templates.py` | Árbol paralelo al paquete (R-TST-05). |

## Módulos

- Cómo se reconoce un módulo: el proyecto tiene un solo módulo, el paquete `job_helper`, organizado por capa.
- API pública: lo que exporta el `__init__.py` de cada capa. Previsto: se define con el primer caso de uso.

## Framework

| Ruta impuesta | Rol | Restricción |
| --- | --- | --- |
| `notebooks/*.ipynb` (Jupyter) | Presentación | Solo importa `job_helper.application` y `job_helper.composition`. Celdas delgadas: sin negocio (R-PRE-02, R-EST-08). |
| `pyproject.toml`, `uv.lock`, `.python-version` (uv) | Configuración | Python 3.13. `uv.lock` versionado. |

## Intensidad y organización

- Intensidad:
  - `job_helper`: completa. La issue #2 fija las cuatro capas desde el principio, antes de la primera regla de negocio.
- Variante: invertida (R-GEN-03). El dominio y la aplicación definen los puertos; la infraestructura los implementa.
- Organización: solo por capa.
- Nombres de archivo: `snake_case.py` (PEP 8).
- Unidades por archivo: Por decidir con el primer caso de uso.

## Estilo de los casos de uso

Por decidir con el primer caso de uso (clases o funciones fábrica). El estilo es único en todos los módulos (R-PAR-08).

## Errores de dominio

- Cómo se entregan (excepciones o valores de error): excepciones, la forma natural de Python (R-ERR-05).
- Dónde vive el catálogo: previsto en `src/job_helper/domain/errors.py`.
- `kind` además de VALIDATION, NOT_FOUND y CONFLICT: Por decidir con el primer error de dominio.
- Qué se hace fuera del dominio (protocolo, logs, trazabilidad): Por decidir con el primer notebook.

## Verificación de fronteras

- Herramienta: import-linter, dependencia de desarrollo. Los contratos viven en `[tool.importlinter]` de `pyproject.toml`.
- Comando: `uv run lint-imports`

Contratos:

1. Capas: `job_helper.composition` > `job_helper.infrastructure` > `job_helper.application` > `job_helper.domain`. Cada capa importa solo las de debajo.
2. Independencia: `job_helper.infrastructure.browser`, `job_helper.infrastructure.ai` y `job_helper.infrastructure.storage` no se importan entre sí.
3. LangChain y LangGraph (`langchain`, `langchain_core`, `langchain_ollama`, `langgraph`) prohibidos fuera de `job_helper.infrastructure.ai`.
4. Playwright (`playwright`) prohibido fuera de `job_helper.infrastructure.browser`.

Los contratos 3 y 4 revisan todo el paquete `job_helper` e ignoran solo los imports que hacen el adaptador autorizado y sus submódulos. Así `job_helper.composition` puede importar ese adaptador sin romper el contrato por la cadena indirecta, y un import en `job_helper/__init__.py` también se detecta. El contrato 3 cubre solo los cuatro paquetes que nombra: otro paquete de LangChain, como `langchain_community`, no queda cubierto.

**R-EST-06 (DEF)** El proyecto DEBERÍA verificar en integración continua las reglas R-GEN-04, R-DOM-01, R-PRE-04, R-SHR-01 y R-EST-02 con una herramienta automática de análisis de dependencias del ecosistema del proyecto, configurada con contratos de capas y de importaciones prohibidas sobre las rutas del mapa.

## Excepciones y decisiones

Cualquier salto de un INV o desviación de un DEBERÍA se registra aquí.

| Fecha | Regla | Decisión | Motivo |
| --- | --- | --- | --- |
| 2026-12-01 | R-EST-06 | import-linter se ejecuta en local; el proyecto no tiene integración continua. | Proyecto personal sin CI. |
| 2026-12-01 | R-PRE-04 | La restricción de `notebooks/*.ipynb` en la tabla «Framework» se revisa a mano. | import-linter solo analiza paquetes Python, no ficheros `.ipynb`. |
