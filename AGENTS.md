# job-helper

Herramienta personal de búsqueda de empleo y preparación de candidaturas. Consulta la [constitución](docs/CONSTITUTION.md) para el objetivo, el alcance, los principios y el tratamiento de datos personales.

## Documentos

- [README.md](README.md) explica los requisitos, el arranque y el uso local.
- [docs/CONSTITUTION.md](docs/CONSTITUTION.md) define las reglas del proyecto y su alcance.
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) describe las capas, los módulos y sus fronteras.
- [docs/REFERENCIA.md](docs/REFERENCIA.md) detalla los formatos de entrada, la rúbrica, los estados y los errores.

## Comandos

| Tarea | Comando |
| --- | --- |
| Instalar dependencias | `uv sync` |
| Abrir el notebook | `uv run jupyter lab notebooks/select_and_score_offers.ipynb` |
| Ejecutar las pruebas | `uv run pytest` |
| Revisar código | `uv run ruff check` |
| Verificar formato | `uv run ruff format --check` |
| Verificar fronteras | `uv run lint-imports` |
| Limpiar el notebook antes de guardarlo en Git | `uv run jupyter nbconvert --clear-output --inplace notebooks/select_and_score_offers.ipynb` |

## Cómo se trabaja

El proyecto usa el modo simple de delivery-workflow, con `staging` como rama base y `main` como rama de destino. Revisa los cambios locales antes de preparar un commit. Conserva las habilidades y configuraciones de agentes como archivos locales según [.gitignore](.gitignore).

## Idioma

Escribe la documentación y las respuestas del proyecto en español. Los commits siguen la convención existente, con prefijos como `feat:` o `fix:` y un resumen en inglés.
