<!-- setup-compliance sha256=3eef1ea7586412a6c7171b24821d1d57e099d705ec18bf8e94d8baf7639a7215 -->
# Ficha del sistema

Revisión del 2026-12-11.

## Descripción del sistema

`job-helper` se ejecuta en un notebook de Jupyter. Lee ofertas de YAML o de una sesión local de Chrome en LinkedIn, aplica los filtros y calcula una shortlist de hasta cinco ofertas con notas y motivos. Usa SQLite para el estado y, si se habilita la memoria, Qdrant para mostrar ofertas guardadas similares. Prepara un CV en PDF y una carta en Word para la oferta elegida.

Fuente: [README.md](../README.md), [Referencia](REFERENCIA.md) y [Arquitectura](ARCHITECTURE.md).

## Uso previsto y fuera de uso

- **Uso previsto:** Ayudar a la persona que busca empleo a elegir ofertas y preparar sus propios documentos.
- **Usuarios:** Una persona que ejecuta la herramienta en su equipo.
- **Fuera de uso:** Cribar candidatos por cuenta de un empleador, decidir contrataciones o enviar candidaturas automáticamente.

Fuente: [Constitución](CONSTITUTION.md) y entrevista (2026-12-11).

## Modelos y datos

- **Redacción y orden del CV:** Ollama ejecuta `llama3.2` por defecto. El usuario puede elegir otro modelo local. El adaptador envía los bloques del CV y la oferta. Usa la respuesta para redactar la carta y priorizar viñetas conservando su texto.
- **Memoria opcional:** `nomic-embed-text` calcula similitud sobre ofertas. `OLLAMA_BASE_URL` permite cambiar el servidor que recibe el texto.
- **Entradas:** Perfil, criterios y CV aportados por la persona, foto opcional para el PDF y ofertas de YAML o LinkedIn.
- **Entrenamiento:** La detección encontró inferencia con Ollama y ningún artefacto de entrenamiento propio.

Fuente: `pyproject.toml`, `src/job_helper/composition.py`, `src/job_helper/infrastructure/documents/ollama_application_composer.py`, `src/job_helper/infrastructure/memory/mem0_offer_memory.py`, [README.md](../README.md) y `setup-compliance detect`.

## Evaluación

Las pruebas de repositorio cubren la rúbrica, los adaptadores y la preparación de documentos con datos ficticios y dobles. La persona revisa el borrador y las palabras clave sugeridas antes de usar los documentos. Langfuse aparece configurado para trazas de desarrollo. La retención declarada por la detección es de 30 días y su aplicación queda por verificar. Las trazas describen ejecuciones y no sirven por sí solas para evaluar la exactitud de las cartas.

Fuente: `tests/test_application_documents.py`, `tests/test_notebooks.py`, [README.md](../README.md), `.env` y `.langfuse/docker-compose.yml`.

> **Hueco:** Acordar un criterio para medir afirmaciones sin respaldo y calidad de cartas por idioma en respuestas reales.

## Limitaciones y riesgos

La shortlist depende del perfil, los criterios y la información disponible en cada oferta. Los selectores y el texto de LinkedIn pueden cambiar. Una carta con el formato válido puede incluir afirmaciones que necesiten corrección. Consulta la [clasificación de AI Act](ai-act.md), el [análisis de impacto](dpia.md) y el [modelo de amenazas](security.md).

Fuente: [README.md](../README.md), [Referencia](REFERENCIA.md) y `src/job_helper/infrastructure/documents/ollama_application_composer.py`.

Documento orientativo: no certifica cumplimiento ni es asesoramiento jurídico.
