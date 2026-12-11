# Referencia de job-helper

## Índice

- [Perfil y criterios](#perfil-y-criterios)
- [Ofertas y exclusiones](#ofertas-y-exclusiones)
- [Puntuación](#puntuación)
- [Lectura de LinkedIn](#lectura-de-linkedin)
- [Estado guardado de las ofertas](#estado-guardado-de-las-ofertas)
- [Memoria de ofertas marcadas](#memoria-de-ofertas-marcadas)
- [Errores](#errores)

## Perfil y criterios

### Formato de profile.md

`profile.md` conserva las nueve secciones de nivel 2 de `profile.example.md`. Los títulos coinciden con la plantilla y las secciones tienen contenido. Dentro de «Stack» van «Dominado» y «En aprendizaje», sin texto fuera de esas subsecciones.

Para leer el stack se quitan las viñetas Markdown y se separan los términos por comas, saltos de línea o « y ». Se convierten a minúsculas, se quita la puntuación final y se ignoran los términos vacíos. En la puntuación se agrupan los nombres equivalentes y, si un término está en ambas listas, se toma como dominado.

### Formato de criteria.yaml

Usa las claves y los tipos de `criteria.example.yaml`. El YAML rechaza claves desconocidas y duplicadas en un mapa, y los textos obligatorios llevan contenido. Las listas de búsquedas, roles, ubicaciones por búsqueda e idiomas aceptados llevan al menos un elemento.

- Los topes configurables son enteros positivos hasta 3 búsquedas y 30 aperturas por ejecución y hasta 60 aperturas por día. `fit_threshold` está entre 0 y 100. Cada lugar cuenta como una búsqueda y los roles del mismo lugar se unen con `OR`.
- `posted_within` tiene la forma `r` seguida de un entero positivo. La interfaz nueva ofrece `r86400` (24 horas), `r604800` (una semana) y `r2592000` (un mes).
- `desired_seniority` es uno de `junior`, `mid` o `senior`. Los salarios son números no negativos y `minimum ≤ desired`. En cada rango de tamaño, `minimum` y `maximum` son enteros y cumplen `0 ≤ minimum ≤ maximum`.
- La rúbrica contiene seis pesos enteros no negativos cuya suma es 100. Las listas de exclusiones y preferencias aceptan listas vacías.

### Migrar criteria.yaml

Edita tu fichero a mano con la plantilla como referencia. Las claves antiguas reconocidas dan `criteria.outdated` con el campo concreto antes de validar el resto del esquema. Las claves obligatorias que falten dan `criteria.missing`.

| Clave anterior | Qué hacer |
| --- | --- |
| `searches[].roles`, `locations`, `modality`, `posted_within` | Conserva las claves. Cuenta una búsqueda por lugar. |
| `limits.max_searches`, `max_offers_opened`, `max_offers_opened_per_day`, `fit_threshold` | Conserva las claves y aplica los topes 3/30/60. Si tienes 12 búsquedas expandidas, reduce los lugares o entradas hasta que queden como máximo tres. |
| `preferences.levels` | Sustituye por `preferences.desired_seniority` con un valor. |
| `preferences.modalities` | Elimina la clave. Para filtrar usa `exclusions.modalities`. La nota de modalidad es fija. |
| `preferences.hybrid_locations` | Renombra a `preferences.locations`. Alimenta el filtro de ubicación y la rúbrica. |
| `preferences.salary.minimum` | Conserva el valor. |
| `preferences.salary.desired` como lista | Usa un solo número. Puedes usar el primer valor del rango anterior. |
| `preferences.company_types`, `preferences.prefers_own_product` | Elimina las claves. |
| `preferences.sectors` | Elimina la clave. Usa `exclusions.sectors` para filtrar. |
| `preferences.contract_preferred`, `preferences.contract_accepted` | Elimina las claves. Usa `exclusions.contract_types` para filtrar. |
| `preferences.company_size`, `preferences.company_trust_signals` | Añade estas listas. El tamaño acepta rangos con `minimum` y `maximum`. Las señales admitidas aparecen en la rúbrica. |
| `exclusions.seniority`, `modalities`, `title_words`, `description_words`, `sectors`, `contract_types`, `salary_below_minimum` | Conserva las claves. El filtro salarial compara el máximo publicado con el mínimo aceptable. |
| `exclusions.hybrid_outside_preferred_locations` | Renombra a `exclusions.outside_preferred_locations`. Cubre híbridos y presenciales fuera de los lugares preferidos o sin lugar publicado. |
| `exclusions.technologies`, `exclusions.companies` | Añade las dos listas, vacías si no tienes vetos. |
| `accepted_languages` | Conserva la lista. También se contrasta con los idiomas mencionados en el texto. |
| `model_guidance` | Elimina la clave. |
| `rubric.role_fit`, `rubric.company_and_sector` | Sustituye la rúbrica por `stack_fit`, `seniority`, `modality_and_location`, `salary`, `company_trust` y `company_size`. Distribuye 100 puntos de peso entre las seis claves. |
| `rules.missing_data_does_not_penalize` | Renombra a `rules.missing_salary_does_not_penalize`. Solo rige el salario ausente. |

### Comprobar el perfil y los criterios

La comprobación devuelve `planned_searches`, `max_searches`, `dominated_terms` y `learning_terms`. El notebook muestra esos cuatro valores. También se puede ejecutar desde la raíz del repositorio.

```sh
uv run python -c "from job_helper.composition import build_check_profile_and_criteria; print(build_check_profile_and_criteria().execute())"
```

## Ofertas y exclusiones

### Formato de offers.yaml

El fichero es una lista YAML y puede estar vacío. Cada oferta lleva `offer_id`, `url`, `title`, `company` y `description`. Los cuatro primeros son textos no vacíos. Son opcionales `location`, `modality` (`remote`, `hybrid` u `onsite`), `seniority`, `salary_min`, `salary_max`, `contract_type`, `sector` y `required_languages`. Escribe el salario en euros brutos anuales, sin separadores de miles y con `salary_min ≤ salary_max`.

### Comparaciones de texto e identidad

Las comparaciones ignoran mayúsculas, acentos y espacios de más. Los vetos por término coinciden con palabras o frases completas. «Java» coincide con «Java Developer» y deja pasar «JavaScript».

Dos ofertas tienen la misma identidad si coincide su identificador, su URL o la combinación de título, empresa y ubicación. La última comparación requiere ubicación en ambas. En el fichero local se conserva la primera aparición y se devuelve `duplicate` con su identificador en las repeticiones. LinkedIn deduplica las tarjetas por identificador. Las marcas se buscan por identidad en todas las filas guardadas.

### Seleccionar las ofertas

`build_select_offers` devuelve aceptadas y descartadas en el orden del fichero. Las descartadas llevan los motivos y sus detalles.

```sh
uv run python -c "from job_helper.composition import build_select_offers; print(build_select_offers().execute())"
```

Después de las duplicadas y, en los flujos con almacén, las marcas, se aplican las exclusiones del detalle en este orden.

| Motivo | Condición |
| --- | --- |
| `title_word` | El título contiene un término de `exclusions.title_words`. |
| `description_word` | La descripción contiene un término de `exclusions.description_words`. |
| `technology` | El título o la descripción contiene una tecnología excluida. |
| `seniority` | El nivel publicado, o el título cuando falta el nivel, contiene un término excluido. |
| `company` | La empresa contiene un término de `exclusions.companies`. |
| `sector` | El sector contiene un término excluido. |
| `contract_type` | El contrato contiene un término excluido. |
| `language` | El título o la descripción menciona un idioma de la tabla de `languages.py` que no está aceptado. También se descarta cada idioma de `required_languages` fuera de la lista. |
| `modality` | La modalidad publicada está en `exclusions.modalities` o falta con `require_known_modality` activo. |
| `outside_location` | Con el filtro activo, las híbridas y presenciales deben coincidir con `preferences.locations`. Si también se configura `remote_locations`, una remota debe coincidir con alguna de las dos listas. |
| `salary` | El filtro está activo y `salary_max` publicado queda debajo de `preferences.salary.minimum`. |

En una tarjeta de LinkedIn se evalúan título, empresa y términos de nivel o tecnología en el título. Un descarte en ese punto queda como `excluded` sin detalle y no consume una apertura.

## Puntuación

`fit_score.py` calcula seis notas de 0 a 100 y una razón por aspecto. El total es la suma de cada nota por su peso, dividida entre 100. Los cocientes usan fracciones y el redondeo lleva las mitades hacia arriba. Las mismas entradas dan las mismas notas y razones.

| Aspecto | Regla |
| --- | --- |
| `stack_fit` | Se calcula el porcentaje de las tecnologías detectadas en los requisitos que cubre el perfil. Una dominada cuenta como 1 y una en aprendizaje como 7/10. Si el anuncio da alternativas, se usa la que tenga más crédito. Sin tecnologías identificadas, el aspecto vale 0. |
| `seniority` | Se usa el campo de seniority cuando está presente y el título cuando falta. Se reconocen términos como `junior`, `entry-level`, `débutant`, `mid` y `senior`. Coincidir con el nivel deseado da 100, detectar solo otros niveles da 0 y la ausencia de nivel reconocido da 50. |
| `modality_and_location` | Media de la modalidad (remoto 100, híbrido 50, presencial 0, desconocida 50) y la ubicación (100 si coincide, 0 si falta o queda fuera). Las ofertas remotas también coinciden con los lugares de `preferences.remote_locations`, una lista opcional que admite `Europe`. |
| `salary` | Usa `salary_max` si existe y `salary_min` si falta el máximo. Por debajo de `minimum` da 0 y a partir de `desired` da 100. Entre ambos interpola linealmente. Si falta el salario, vale 100 con `missing_salary_does_not_penalize: true` y 0 con `false`. |
| `company_trust` | Porcentaje de señales configuradas y presentes. Sin señales configuradas, 0. Son positivas `verified_page`, `employee_count`, `company_age`, `recruitment_agency_or_consultancy` y `repost`. |
| `company_size` | 100 si el intervalo publicado cabe por completo en alguno de los rangos preferidos, con extremos incluidos. 0 si falta o queda fuera. |

La shortlist incluye hasta cinco ofertas con `total ≥ fit_threshold`. El orden es descendente y los empates conservan el orden de entrada. Las demás puntuadas quedan con `below_threshold` o `best_limit`. La memoria solo aporta contexto a la shortlist. En LinkedIn, un salario o un tamaño ausente puede limitar cuántas ofertas alcanzan el umbral.

Con `limits.hybrid_stack_threshold`, las híbridas también deben alcanzar ese mínimo en `stack_fit`. Si quedan por debajo, el motivo es `hybrid_stack_below_threshold`.

La detección de tecnologías usa un vocabulario local de nombres y alias junto con los términos del perfil. Usa la sección de requisitos cuando reconoce su encabezado y corta en los encabezados de requisitos deseables o beneficios que reconoce. Si no encuentra una sección de requisitos, usa el título y el cuerpo del anuncio. El desglose identifica qué términos detectó. Las herramientas fuera del vocabulario pueden quedar sin detectar.

`build_score_offers` puntúa el fichero y devuelve las mejores. `build_select_and_score_offers` aplica también exclusiones, duplicados y marcas, y guarda las ofertas locales revisadas. El fichero local se vuelve a puntuar en cada ejecución para las ofertas elegibles, incluso con una fila `legacy` de la misma identidad.

## Lectura de LinkedIn

La aplicación valida el perfil y los criterios, comprueba el bloqueo, carga los identificadores conocidos y abre un contexto de Chrome. Comprueba la sesión y busca dentro de ese contexto.

Cada elemento de `searches` puede indicar `max_offers_opened` para limitar las aperturas por ubicación de esa búsqueda y dejar margen a las siguientes. Se aplican también los límites por ejecución y por día.

1. Abre `/jobs/search/` y observa las señales de riesgo. Rellena el buscador con los roles unidos por `OR` y el texto de la modalidad, pulsa Enter y espera la página de resultados.
2. Elige la sugerencia cuyo texto normalizado empieza por la ubicación solicitada. Configura la fecha en «Todos los filtros» y aplica los filtros. Hay etiquetas en español e inglés.
3. Espera dos lecturas seguidas con el mismo contador y sin el aviso de actualización. Lee las tarjetas visibles y vuelve a leer después de cada uno de tres desplazamientos de 800 px. Busca primero tarjetas con `componentkey`, después `li[data-occludable-job-id]` y por último enlaces a `/jobs/view/`.
4. Descarta los identificadores conocidos y los vetos de tarjeta. Abre el detalle de las elegibles hasta el tope. Reevalúa los detalles guardados en `opened`, `pending_after_risk` y `excluded` sin volver a abrirlos.

La alternativa por URL requiere una ruta `/jobs` en LinkedIn, ausencia del buscador nuevo, un marcador positivo de la interfaz anterior y observación sin riesgo. Los timeouts del buscador terminan con `linkedin.search`. Una página que sigue actualizándose o carece de un contador estable termina con `linkedin.unstable`.

### Topes de la lectura

Se comprueban antes de cada intento. Una búsqueda vacía cuenta. Cada navegación al detalle cuenta incluso si se omite o descarta la oferta después. Los identificadores conocidos y las exclusiones de tarjeta quedan fuera del recuento de aperturas. El límite diario suma los eventos `offer_opened` de hoy en `data/linkedin_activity.log`. Las pendientes con detalle se pueden evaluar con el presupuesto diario agotado.

### Paridad de extracción

| Dato | Fuente y regla |
| --- | --- |
| Señales de empresa | HTML visible fuera de la descripción y del equipo de contratación. Se detectan, en orden, «verificada»/«verified», empleados, «fundada en» y un año, «agencia de selección»/«consultora» y «republicada»/«reposted». Se ignoran también los encabezados equivalentes en inglés de las secciones excluidas. |
| Tamaño | Primera coincidencia con «N empleados» o «N-M empleados». Admite puntos o comas de millares y guion normal o largo. Si se publica una sola cifra, ambos extremos tienen ese valor. |
| Seniority | LinkedIn deja vacío el campo. La rúbrica recurre al título y reconoce `junior`/`jr`, `mid` y `senior`/`sr`. |
| Salario | Se deja vacío en LinkedIn. En YAML se usan los valores publicados en `salary_min` y `salary_max`. |
| Stack | Se lee de «Dominado» y «En aprendizaje». Se quitan las viñetas Markdown y se conservan las repeticiones. |
| Idiomas | Se buscan nombres y alias españoles e ingleses como términos completos en título y descripción. En YAML también se comprueba `required_languages`. |
| Contrato | Se conserva la lectura de la etiqueta de LinkedIn y puede activar `exclusions.contract_types`. |
| Sector | Se usa el de YAML. LinkedIn deja este campo vacío. |
| Modalidad | Se conserva la lectura de una etiqueta exacta de LinkedIn como remoto, híbrido o presencial. Puede cambiar hasta 25 puntos de `modality_and_location` respecto a venturars, que deja el valor desconocido. |
| Ubicación | Se usa el lugar publicado en el detalle o en la tarjeta. Si falta, la mitad de ubicación vale 0. Con el filtro activo, un híbrido o presencial sin lugar se excluye, como en venturars. |

### Señales de riesgo y desbloqueo

| Señal | Correspondencia en venturars | Marcador |
| --- | --- | --- |
| `captcha` | CAPTCHA | Título con «captcha», URL con `uc=scraping` o selector de captcha. |
| `checkpoint` | CAPTCHA | Ruta `/checkpoint` o «checkpoint» en el título. |
| `challenge_frame` | CAPTCHA por iframe | Iframe visible de desafío fuera de la telemetría conocida. Si falla la lectura de la visibilidad, cuenta como visible. |
| `unusual_activity` | UNUSUAL_ACTIVITY | Título con «unusual activity» o «suspicious activity». |
| `restricted` | UNUSUAL_ACTIVITY | Título con «restricted» o «restringida». |
| `session_closed` | SESSION_CLOSED | Ruta `/login` o `/authwall`, o título con «sign in» o «inicia sesión». |

Al detectar una señal, la lectura detiene las llamadas, crea `data/run-block` con permisos `0600`, escribe `stop` y `end`, guarda el parcial y lanza `linkedin.risk`. El bloqueo contiene `signal`, `blocked_at` y la URL sin query ni fragmento. Se comprueba su existencia antes de abrir Chrome. Un error ajeno al riesgo guarda las ofertas leídas como `opened`. El riesgo las deja en `pending_after_risk`.

Resuelve la incidencia en LinkedIn con el perfil del proyecto. Para una sesión cerrada puedes usar `uv run python -m job_helper.login`. Luego borra `data/run-block` y repite la celda. Eliminar el registro de actividad no desbloquea la lectura.

### Registro de la actividad

`data/linkedin_activity.log` es un fichero de texto UTF-8. Cada línea comienza con la fecha y hora local `AAAA-MM-DD HH:MM:SS`. El adaptador escribe los eventos a medida que ocurren.

| Evento | Momento |
| --- | --- |
| `start` | Después de cargar los criterios, el registro y los identificadores conocidos. |
| `search` | Antes de intentar una búsqueda. |
| `offer_opened` | Antes de intentar una apertura. Incluye la URL de la oferta. |
| `offer_skipped` | Si el detalle dio `offer.invalid`. Incluye la URL. |
| `stop` | En una parada por tope, señal, interrupción o error. Incluye el motivo. Los registros anteriores pueden llevar `verification`. |
| `end` | Al terminar la lectura. |

## Estado guardado de las ofertas

SQLite guarda en `data/offers.sqlite3` las fechas, el estado, el origen, la marca, el texto de la oferta y, al puntuar, la nota entera y sus seis aspectos con razones. La clave lógica es `(origin, offer_id)`.

| Estado de una fila LinkedIn | Qué significa | ¿Id conocido? |
| --- | --- | --- |
| `discovered` | Tarjeta sin detalle abierto. | No. |
| `opened` | Detalle guardado tras un corte ajeno al riesgo o pendiente de poder evaluarse. | Sí. |
| `pending_after_risk` | Detalle guardado cuando apareció una señal. | Sí. |
| `scored` | Ya evaluada. | Sí. |
| `excluded` | Descartada por criterios. Con detalle se reevalúa en cada ejecución. Sin detalle se reevalúa cuando la tarjeta reaparece. | Solo con detalle. |
| `rejected`, `seen` | Estados históricos que se conservan. | Sí. |

`origin = linkedin` identifica lo leído desde LinkedIn y `origin = local` lo procesado desde YAML. Todas las filas que ya existían en SQLite se migran como `legacy` y sus identificadores cuentan como conocidos en LinkedIn. Una fila `legacy` puede coexistir con una fila `local` de la misma oferta. Se consulta la marca de ambas y de cualquier otra fila de la misma identidad.

### Datos del detalle

`offer_json` guarda `offer_id`, `url`, `title`, `company`, `location`, `description`, `modality`, `seniority`, `salary_min`, `salary_max`, `contract_type`, `sector`, `required_languages`, `company_trust_signals` y `company_size`. La URL de LinkedIn tiene la forma `https://www.linkedin.com/jobs/view/<id>`. La carga rechaza claves adicionales. El detalle se construye con el texto de la oferta y datos de empresa, y excluye credenciales, HTML bruto, iframes y la sección del equipo de contratación.

### Migrar y restaurar SQLite

Al abrir un esquema v1 o v2, el almacén comprueba sus columnas y tipos, crea una copia con la API de respaldo de SQLite y verifica `PRAGMA integrity_check`. El nombre sigue `offers.sqlite3.v<N>-<fecha>T<hora>.bak`. Cada copia tiene un nombre exclusivo. El esquema v3 añade `origin`, `offer_json` y las columnas de nota nuevas. Conserva los valores anteriores en `legacy_total`, `legacy_aspects` y `legacy_fingerprint`. El cambio y el índice único se confirman juntos. Ante un fallo, SQLite deshace la migración y el error señala la copia cuando está disponible.

Para restaurar una copia, cierra el notebook y los demás procesos que usan la base. Conserva una copia de la base actual con un nombre nuevo. Comprueba el respaldo elegido y luego restáuralo. Cambia el nombre y la fecha del ejemplo por los de tu respaldo.

```sh
sqlite3 data/offers.sqlite3 ".backup data/offers.sqlite3.antes-de-restaurar.bak"
sqlite3 data/offers.sqlite3.v2-20261211T120000.bak "PRAGMA integrity_check;"
sqlite3 data/offers.sqlite3 ".restore data/offers.sqlite3.v2-20261211T120000.bak"
```

Al volver a abrir la versión restaurada con esta versión de job-helper, se ejecutará otra vez la migración. Puedes reclasificar una fila concreta a `local` si te consta su origen y todavía no hay una fila local con ese identificador. Haz una copia primero. Ejemplo para el identificador `123`.

```sql
UPDATE tracked_offers
SET origin = 'local'
WHERE origin = 'legacy' AND offer_id = '123'
  AND NOT EXISTS (
    SELECT 1 FROM tracked_offers WHERE origin = 'local' AND offer_id = '123'
  );
```

### Marcas

La marca `applied` o `not_interested` se guarda aparte del estado. Marcar o desmarcar actúa sobre el primer registro con ese `offer_id`. La selección respeta las marcas de cualquier origen de la misma identidad. Una marca cambiada durante una ejecución se conserva porque el guardado de las notas actualiza el resto de columnas. La selección en curso usa la marca que leyó al preparar sus candidatas.

```sh
uv run python -c "from job_helper.composition import build_mark_offer; print(build_mark_offer().execute(offer_id='<offer_id>', mark='not_interested'))"
uv run python -c "from job_helper.composition import build_unmark_offer; print(build_unmark_offer().execute(offer_id='<offer_id>'))"
```

### Borrar datos

Con las sesiones cerradas, elimina `data/offers.sqlite3` y sus copias `.bak` para borrar los historiales y marcas; elimina también los archivos auxiliares de SQLite `-wal` y `-shm` si quedan. El registro `data/linkedin_activity.log` se puede borrar por separado y su recuento diario vuelve a cero. Resuelve la incidencia en LinkedIn antes de borrar `data/run-block`. Para quitar los datos de sesión elimina el perfil de Chrome con Chrome cerrado. Si también quieres borrar las ofertas que recuerda la memoria, detén Qdrant y borra `data/qdrant/` y `data/mem0/`.

## Memoria de ofertas marcadas

Mem0 guarda título, empresa, ubicación, descripción, identificador y marca de las ofertas que marcas. La memoria se sincroniza con SQLite al seleccionar. Las ofertas de la shortlist muestran hasta tres parecidas, ordenadas por similitud, por encima de 0,7 y excluyendo la propia oferta. Quitar una marca la elimina de la memoria. Si falla con `memory.unreachable`, la rúbrica y la shortlist se calculan igual y el notebook avisa.

Qdrant se publica en `127.0.0.1:6334` y conserva datos en `data/qdrant/`. Los archivos de Mem0 van a `data/mem0/`. Mem0 usa `infer=False` y su historial de cambios vive en memoria. La telemetría de Mem0 y Qdrant está desactivada.

### Configurar Ollama

Configura `OLLAMA_BASE_URL` en `.env` o en el entorno si ejecutas fuera del notebook. La dirección predeterminada es `http://localhost:11434`. Ollama calcula los embeddings con `nomic-embed-text`. El cliente se conecta a la dirección configurada sin usar proxies del entorno ni seguir redirecciones.

## Errores

`DomainError` tiene `code`, `kind`, `source` y `field`. Los errores de carga sitúan el fichero y, cuando se conoce, la clave. El notebook imprime el mensaje sin traza. Los errores técnicos sin código suben como excepciones de Python.

### Errores del perfil y los criterios

| Código | Cuándo |
| --- | --- |
| `profile.not_found`, `criteria.not_found` | Falta el fichero o la ruta es una carpeta. |
| `profile.malformed`, `criteria.malformed` | El contenido es ilegible o su estructura base es inválida. |
| `profile.missing`, `criteria.missing` | Falta una sección o clave obligatoria. |
| `profile.empty` | Una sección está vacía. |
| `profile.unexpected`, `criteria.unexpected` | Sobra o se repite una sección o clave. |
| `criteria.outdated` | Aparece una clave de la versión anterior. |
| `criteria.invalid` | El tipo o valor del campo es inválido. |
| `criteria.order` | El mínimo supera al máximo o al salario deseado. |
| `criteria.total` | La suma de los pesos de la rúbrica difiere de 100. |
| `criteria.budget` | Los lugares de las búsquedas superan `max_searches`. |
| `criteria.limit_exceeded` | Un límite configurado supera su tope duro. |

### Errores de las ofertas

| Código | Cuándo |
| --- | --- |
| `offer.not_found` | Falta el fichero o la ruta es una carpeta. |
| `offer.malformed` | El YAML es ilegible o su raíz no es una lista. |
| `offer.missing` | Falta una clave obligatoria. |
| `offer.unexpected` | Sobra o se repite una clave. |
| `offer.invalid` | Un dato es inválido o falta un valor requerido. En el detalle de LinkedIn, la lectura anota `offer_skipped` y sigue. |
| `offer.order` | El salario mínimo supera al máximo. |

### Errores de la base de datos, marcas y memoria

| Código | Cuándo |
| --- | --- |
| `store.malformed` | SQLite es ilegible o el esquema, el detalle JSON o un dato guardado son inválidos. |
| `store.migration_failed` | Falla la copia, su verificación o la migración. `source` indica la ruta de recuperación si hay una copia. |
| `mark.unknown` | El identificador no coincide con ninguna oferta guardada. |
| `mark.invalid` | La marca queda fuera de los dos valores admitidos. |
| `memory.unreachable` | Qdrant no responde u Ollama no puede calcular el embedding. El flujo sigue y muestra un aviso. |

### Errores de LinkedIn y del registro

| Código | Cuándo |
| --- | --- |
| `run.blocked` | Existe `data/run-block`. |
| `linkedin.risk` | Se observó una señal. `field` indica cuál y `source` lleva la URL sin parámetros ni fragmento. |
| `linkedin.search` | Falló la navegación o la interacción del buscador. |
| `linkedin.unstable` | No se obtuvo un contador estable con la actualización oculta. |
| `linkedin.location_not_found` | Ninguna sugerencia coincide con la ubicación solicitada. |
| `linkedin.malformed` | La página no declara cero resultados y carece de tarjetas legibles. |
| `linkedin.session` | Una comprobación de sesión independiente encontró una página de login. Durante la lectura se usa la señal `session_closed`. |
| `browser.in_use` | El perfil de Chrome está abierto en otra ventana. |
| `activity.malformed` | El registro es ilegible o una línea tiene una fecha, evento, URL o motivo inválidos. |
| `activity.invalid` | El evento que se quiere escribir tiene una URL o motivo ausente o inválido. |
