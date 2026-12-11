<!-- setup-compliance sha256=08bbf9a13a2297919c617809a63eb1559a481bfed955ccbf49656672fce0f7f6 -->
# Modelo de amenazas

Revisión del 2026-12-11.

## Activos

| Activo | Ubicación | Impacto de exposición o alteración |
| --- | --- | --- |
| Perfil, CV, foto y criterios | `profile.md`, `data/`, `criteria.yaml` | Exposición de identidad, historial y preferencias |
| Sesión de LinkedIn | `data/chrome-profile/` | Acceso a la sesión del navegador |
| Ofertas, marcas y notas | SQLite, copias, registro de actividad y memoria opcional | Revelación de actividad o recomendaciones erróneas |
| Borradores y ZIP | `output/candidaturas/` y copia en el escritorio | Exposición de CV, carta y datos de una oferta |
| Credenciales y trazas de desarrollo | `.env` y Langfuse cuando está configurado | Acceso a servicios o a contenido registrado |

Fuente: [README.md](../README.md), `src/job_helper/composition.py`, `.gitignore` y `.env.example`.

## Actores y límites

| Actor | Acceso pertinente |
| --- | --- |
| Persona que busca empleo | Perfil, sesión local, configuración y exportaciones |
| Editor de una oferta o de un YAML importado | Texto externo que llega al lector, la memoria o el modelo |
| Otro usuario o proceso del equipo | Archivos, sesión o servicios locales según sus permisos |
| Operador del servicio de embeddings, si se cambia el endpoint | Texto enviado para calcular similitud |

Fuente: [Constitución](CONSTITUTION.md), [README.md](../README.md) y [Arquitectura](ARCHITECTURE.md).

## Amenazas y mitigaciones

| Id | Amenaza | Mitigación y límite |
| --- | --- | --- |
| T-01 | Una oferta contiene instrucciones que desvían la generación de la carta. | El adaptador pasa la oferta como dato estructurado, aplica un esquema a la respuesta y entrega un borrador para revisión. El esquema verifica forma, idioma y límites. La persona verifica los hechos. |
| T-02 | La carta o el ZIP exponen datos procedentes del CV o de la oferta. | El flujo de carta usa un endpoint en loopback, sin proxies del entorno ni redirecciones. El escritor crea carpetas y archivos privados. Revisar la carta y los archivos adjuntos antes de compartirlos. |
| T-03 | Datos de ofertas alterados afectan a la memoria o a la shortlist. | Validar la entrada y el detalle almacenado, utilizar la rúbrica determinista y revisar el origen. La memoria usa ofertas marcadas y añade similitud tras el ranking. |
| T-04 | Un fichero local o una salida del notebook acaba en Git. | Excluir perfil, datos, configuración y exportaciones con `.gitignore`. Limpiar las celdas y revisar lo preparado para commit. |
| T-05 | Una señal de riesgo en LinkedIn se ignora y la lectura continúa. | Aplicar los topes, guardar el parcial y detener la lectura mediante el bloqueo local del proyecto. |
| T-06 | Un endpoint de embeddings remoto o una traza recibe datos inesperados. | Mantener el endpoint local para datos reales, revisar el destino cuando cambie la configuración y limitar acceso y contenido en las trazas. |

Fuente: [README.md](../README.md), [Referencia](REFERENCIA.md), `src/job_helper/infrastructure/documents/ollama_application_composer.py`, `src/job_helper/infrastructure/documents/application_bundle_writer.py`, `src/job_helper/infrastructure/storage/offer_schema.py` y `.gitignore`.

## Riesgo residual

La validación de la carta no acredita la veracidad de cada frase. Quedan por revisar los permisos del entorno real, la exposición del servicio Jupyter y el ciclo de vida de las trazas y copias. La persona que prepara la candidatura decide si el borrador es apto para compartir.

Fuente: [Constitución](CONSTITUTION.md), [README.md](../README.md) y `src/job_helper/infrastructure/documents/ollama_application_composer.py`.

> **Hueco:** Verificación en el entorno de uso de los accesos efectivos y de la eliminación de copias y trazas.

Documento orientativo: no certifica cumplimiento ni es asesoramiento jurídico.
