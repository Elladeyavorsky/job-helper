<!-- setup-compliance sha256=dee27d3200d7b72a009de4375027a637c3faa610668e1d3714a793499701b12e -->
# Evaluación de impacto en la protección de datos (DPIA)

Análisis preliminar del 2026-12-11 conforme al art. 35 del RGPD.

## Datos del proyecto

- **Rol en el tratamiento:** Responsable del tratamiento, según lo declarado.
- **Interesados:** La persona que busca empleo y personas identificables mencionadas incidentalmente en ofertas. El uso previsto no incluye menores.
- **Categorías especiales:** No se prevén. La foto opcional solo se usa en la maquetación del CV.
- **Estado de la DPIA:** Sin evaluación previa. Pendiente determinar si se exige una evaluación formal.

Fuente: [Constitución, Datos personales](CONSTITUTION.md#datos-personales) y entrevista (2026-12-11).

## 1. Descripción del tratamiento y sus fines

El sistema lee el perfil y los criterios, y toma ofertas de YAML o LinkedIn. Guarda textos, notas, marcas y estado en SQLite. El perfil de Chrome conserva la sesión de LinkedIn. Para preparar candidaturas, el Ollama local recibe los bloques del CV y la descripción de la oferta. Los borradores se exportan como CV, carta y ZIP. La memoria opcional almacena ofertas marcadas en Qdrant y utiliza la dirección configurada de Ollama para el cálculo de similitud.

Fuente: [README.md](../README.md), [Referencia](REFERENCIA.md), `src/job_helper/infrastructure/documents/ollama_application_composer.py` y `src/job_helper/infrastructure/memory/mem0_offer_memory.py`.

## 2. Necesidad y proporcionalidad

El perfil alimenta la rúbrica local. El flujo de LinkedIn guarda un conjunto acotado de campos para reevaluar ofertas. La similitud y la preparación de una candidatura se activan en flujos separados. Los datos pueden borrarse manualmente en las ubicaciones documentadas.

Fuente: [README.md](../README.md), [Referencia, Borrar datos](REFERENCIA.md#borrar-datos) y `src/job_helper/composition.py`.

> **Hueco:** Determinar el alcance del RGPD para el tratamiento concreto y, si aplica, la base jurídica de cada finalidad, los plazos del almacén y sus copias y el criterio de alto riesgo del art. 35.

## 3. Riesgos para los derechos de los interesados

La probabilidad y la gravedad son estimaciones preliminares para el uso personal documentado.

| Riesgo | Probabilidad | Gravedad | Ítem y artículo |
| --- | --- | --- | --- |
| Acumular detalles y copias de ofertas después de terminar la búsqueda. | Media | Media | DP-01 · RGPD art. 5 |
| Exponer datos del CV en una carta, un ZIP o una salida compartida de Jupyter. | Media | Alta | DP-09 y DP-11 · RGPD arts. 25 y 32 |
| Transferir datos de ofertas a un servidor de embeddings distinto del local. | Depende de la configuración | Media | DP-10 y DP-11 · RGPD arts. 28 y 32 |
| Guardar datos personales incidentales en trazas de desarrollo. | Depende del contenido | Media | DP-01 y DP-11 · RGPD arts. 5 y 32 |
| Conservar copias tras una petición de supresión o rectificación aplicable. | Depende del uso | Media | DP-07 · RGPD arts. 16 y 17 |

Fuente: [README.md](../README.md), [Referencia](REFERENCIA.md) y [RGPD](https://eur-lex.europa.eu/eli/reg/2016/679/oj).

## 4. Medidas previstas

| Riesgo | Medida | Estado |
| --- | --- | --- |
| Acumulación | Guardar campos del detalle en lista permitida y eliminar la base y respaldos según el procedimiento documentado (DP-01). | Lista y borrado manual documentados |
| Exposición de candidaturas | Revisar el borrador antes del envío y resguardar CV, cartas y ZIP en carpetas privadas (DP-09, DP-11). | Revisión manual y permisos restrictivos en el escritor |
| Transferencia de ofertas | Mantener el endpoint de embeddings en el equipo o revisar qué datos recibe el servicio elegido antes de configurarlo (DP-10, DP-11). | Valor local por defecto |
| Datos en trazas | Revisar qué campos reciben los hooks y limitar el acceso al proyecto de Langfuse (DP-01, DP-11). | Configuración local detectada. Accesos por verificar |
| Copias residuales | Incluir SQLite, respaldos, memoria, descargas y archivo del escritorio en el inventario de borrado (DP-07). | Borrado manual de SQLite y memoria documentado |

Fuente: [Referencia](REFERENCIA.md), `src/job_helper/infrastructure/documents/application_bundle_writer.py` y `.langfuse/docker-compose.yml`.

## Registro local de trazas

- **Monitoreo local de trazas:** Los hooks de desarrollo pueden registrar eventos, instrucciones y datos de herramientas, según el evento.
- **Dónde se guardan:** Langfuse tiene un despliegue local con volúmenes de Docker. La configuración detectada declara un host de envío.
- **Retención documentada:** 30 días según la detección de la skill. El borrado efectivo requiere verificación.
- **Ámbito y acceso:** La interfaz de la configuración local escucha en loopback. Pueden consultarla quienes tengan acceso al equipo y al proyecto de Langfuse, según las cuentas y permisos configurados.

Fuente: `.env` y `.langfuse/docker-compose.yml`, señales de `setup-compliance detect`, y hooks declarados en `.claude/settings.json`.

> **Hueco:** Confirmar destino efectivo, usuarios con acceso, campos realmente capturados y aplicación de la retención.

## Revisión

La persona responsable revisa la aplicabilidad y la necesidad de una DPIA antes de ampliar el tratamiento a terceros, automatizar decisiones sobre personas, cambiar de proveedor o aumentar el volumen o la sensibilidad de los datos.

Fuente: entrevista (2026-12-11), [Constitución](CONSTITUTION.md) y [RGPD, art. 35](https://eur-lex.europa.eu/eli/reg/2016/679/oj).

Documento orientativo: no certifica cumplimiento ni es asesoramiento jurídico.
