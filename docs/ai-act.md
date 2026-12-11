<!-- setup-compliance sha256=01a2f6e5619bd61ecbd61805d5391c5ffa3a0f395939011b702ba03c4f5fb02a -->
# Clasificación según el AI Act

Reglamento (UE) 2024/1689. Revisión del 2026-12-11.

## Sistema evaluado

Ollama ejecuta un modelo de terceros para redactar cartas y proponer el orden de viñetas del CV y otro para buscar ofertas marcadas similares. La rúbrica puntúa ofertas mediante reglas. La persona que busca empleo revisa los documentos y decide dónde postularse.

Fuente: `pyproject.toml`, `src/job_helper/composition.py`, [README.md](../README.md) y entrevista (2026-12-11).

> **Hueco:** Identificar el rol de proveedor de cada componente y verificar si el proyecto se distribuye o se pone en servicio en condiciones que activen obligaciones de proveedor.

## Categoría propuesta

Clasificación pendiente. El uso descrito se realiza del lado de quien busca empleo. En ese flujo, las recomendaciones se refieren a ofertas y los documentos se destinan a la propia persona candidata. La generación de texto requiere revisar el art. 50.2 antes de cerrar la clasificación.

Fuente: [Constitución](CONSTITUTION.md), entrevista (2026-12-11) y [Reglamento (UE) 2024/1689, arts. 2, 6 y 50 y anexo III](https://eur-lex.europa.eu/eli/reg/2024/1689).

## Recorrido de la clasificación

| Paso | Evaluación del uso descrito | Referencia |
| --- | --- | --- |
| Prácticas prohibidas | La finalidad y las salidas documentadas no muestran una práctica enumerada. | Art. 5 |
| Producto regulado | El uso previsto es preparar candidaturas desde un notebook local. | Art. 6.1 y anexo I |
| Empleo | Recomienda vacantes al interesado y prepara sus documentos. El supuesto del anexo III.4 requiere revisar la finalidad si se incorpora selección de candidatos o gestión de trabajadores. | Art. 6.2 y anexo III.4 |
| Excepciones al alto riesgo | Se reevalúan si un cambio sitúa el sistema en un supuesto del anexo III. | Arts. 6.3 y 6.4 |
| Transparencia | El modelo genera párrafos que se incorporan a una carta. Hay que determinar si el proveedor queda sujeto al marcado de texto sintético y si procede la excepción de edición estándar o alteración no sustancial. | Art. 50.2 |

Fuente: [README.md](../README.md), `src/job_helper/infrastructure/documents/ollama_application_composer.py` y [texto consolidado del Reglamento (UE) 2024/1689](https://eur-lex.europa.eu/eli/reg/2024/1689).

## Obligaciones asociadas

El art. 2.10 excluye las obligaciones de despliegue de personas físicas en actividades estrictamente personales y no profesionales. Su aplicación depende del uso concreto. Si el art. 50.2 resulta aplicable, corresponde al proveedor evaluar cómo marcar las salidas sintéticas de forma legible por máquina, incluido el texto que se exporta. La revisión humana del borrador forma parte del uso previsto.

Fuente: [Constitución](CONSTITUTION.md), [README.md](../README.md) y [Reglamento (UE) 2024/1689, arts. 2.10 y 50.2](https://eur-lex.europa.eu/eli/reg/2024/1689).

## Siguiente revisión

Revisar el alcance cuando cambie la distribución, cuando un tercero use el sistema para valorar candidaturas o cuando cambie el papel del modelo en la generación y publicación de documentos.

Fuente: [Constitución](CONSTITUTION.md) y [Reglamento (UE) 2024/1689, arts. 2, 6 y 50](https://eur-lex.europa.eu/eli/reg/2024/1689).

Documento orientativo: no certifica cumplimiento ni es asesoramiento jurídico.
