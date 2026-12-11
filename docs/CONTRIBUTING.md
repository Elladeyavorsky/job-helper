# Cómo contribuir a job-helper

## Contexto

job-helper ayuda a quien busca empleo a comparar ofertas y preparar sus propias candidaturas. Consulta el [README](../README.md) para arrancar el proyecto, la [constitución](CONSTITUTION.md) para conocer su alcance y [AGENTS.md](../AGENTS.md) para los comandos y las reglas de trabajo.

## Reglas que no se rompen

- Mantén los datos reales, las credenciales, las candidaturas generadas y la configuración local de agentes fuera de Git. Usa ejemplos ficticios en las pruebas, las issues y las pull requests.
- Conserva las fronteras entre capas y la puntuación determinista de las ofertas. [Arquitectura](ARCHITECTURE.md)
- Si el cambio toca la lectura de LinkedIn, conserva los topes y la parada ante señales de riesgo. Si toca candidaturas, conserva los hechos del CV y deja los borradores para revisión humana.

## Qué cambios se aceptan

Corrige errores, añade comprobaciones o mejora el flujo de búsqueda y preparación de candidaturas. Si cambia un formato de entrada, una comprobación o un paso de uso, actualiza la documentación correspondiente. Describe primero en la issue cualquier propuesta que amplíe el alcance de la constitución.

## Flujo de trabajo

1. En el modo simple de delivery-workflow, describe el cambio en una issue y define cómo comprobarlo. Trabaja una tarea cada vez en `staging`.
2. Haz el cambio, ejecuta las comprobaciones pertinentes y revisa los archivos que prepara Git. Los commits siguen la convención del repositorio, con prefijos como `fix:` y un resumen breve en inglés.
3. Abre la pull request de `staging` a `main`. Resume el resultado e indica las comprobaciones realizadas para que la persona responsable pueda revisarla y fusionarla.

## Comprobaciones antes de pedir revisión

```sh
uv run pytest
uv run ruff check
uv run ruff format --check
uv run lint-imports
```

Si cambias el notebook, limpia las salidas y los contadores de ejecución antes de preparar el commit.

```sh
uv run jupyter nbconvert --clear-output --inplace notebooks/select_and_score_offers.ipynb
```

## Licencia

La licencia del código del proyecto está pendiente de elección. La atribución del proyecto figura en [NOTICE](../NOTICE). La tipografía Inter incluida conserva su [licencia propia](../src/job_helper/infrastructure/documents/fonts/Inter-LICENSE.txt).
