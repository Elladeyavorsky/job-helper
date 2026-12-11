# job-helper

job-helper compara ofertas de empleo con tu perfil y tus criterios. Lee `offers.yaml` o las búsquedas de LinkedIn, aplica los filtros y muestra hasta cinco ofertas que alcanzan el umbral. Las seis notas y sus motivos salen de reglas deterministas.

## Requisitos

- macOS, [uv](https://docs.astral.sh/uv/) y Python 3.13. Si falta Python, `uv sync` usa la versión de `.python-version`.
- Google Chrome para iniciar sesión y leer LinkedIn. Playwright usa el Chrome instalado.
- Para la memoria opcional, Docker Compose, Ollama y el modelo de embeddings `nomic-embed-text`. La puntuación funciona sin estos servicios.

## Empezar

1. Instala las dependencias desde la raíz del repositorio.

   ```sh
   uv sync
   ```

2. Copia las plantillas que te falten y rellénalas.

   ```sh
   [ -f .env ] || cp .env.example .env
   [ -f profile.md ] || cp profile.example.md profile.md
   [ -f criteria.yaml ] || cp criteria.example.yaml criteria.yaml
   [ -f offers.yaml ] || cp offers.example.yaml offers.yaml
   ```

   Si ya tienes un `criteria.yaml` anterior, migra sus claves a mano y ajusta los límites. SQLite migra de forma automática y conserva un respaldo de la versión anterior. [Migración de criteria.yaml](docs/REFERENCIA.md#migrar-criteriayaml) · [Migración de SQLite](docs/REFERENCIA.md#migrar-y-restaurar-sqlite)

3. Si quieres ver ofertas marcadas parecidas, arranca Ollama y levanta la memoria.

   ```sh
   ollama pull nomic-embed-text
   docker compose up -d
   ```

4. Para usar LinkedIn, inicia sesión con el perfil de Chrome del proyecto.

   ```sh
   uv run python -m job_helper.login
   ```

5. Abre el notebook.

   ```sh
   uv run jupyter lab notebooks/select_and_score_offers.ipynb
   ```

### Variables de entorno

`OLLAMA_BASE_URL` indica la dirección de Ollama para los embeddings. Por defecto es `http://localhost:11434`. `OLLAMA_MODEL` se puede quitar de tu configuración. `GITHUB_TOKEN` y `LANGFUSE_*` pertenecen a herramientas de desarrollo.

El notebook carga el `.env` de la raíz con `python-dotenv`. Las variables del proceso tienen prioridad. Reinicia el kernel para aplicar cambios a valores ya cargados. Fuera del notebook, pasa la variable al proceso. [Configurar Ollama](docs/REFERENCIA.md#configurar-ollama)

## Usar el notebook

La comprobación inicial muestra las búsquedas previstas y cuántos términos encontró en «Dominado» y «En aprendizaje». Después puedes ejecutar una de las dos celdas de selección.

| Celda | Qué hace |
| --- | --- |
| Desde los ficheros locales | Lee `offers.yaml` y vuelve a puntuar las ofertas que pasan los filtros. |
| Desde LinkedIn | Abre Chrome, lee ofertas nuevas y evalúa las pendientes y las descartadas que conservan el detalle. Muestra las búsquedas, aperturas, lecturas y pendientes reevaluadas. |

Las dos celdas guardan el estado en `data/offers.sqlite3`. Muestran la shortlist de hasta cinco ofertas, las puntuadas que quedan fuera y las descartadas. Cada oferta puntuada muestra el total entero y seis notas con su motivo. La shortlist muestra las ofertas marcadas parecidas cuando la memoria está disponible. [Puntuación](docs/REFERENCIA.md#puntuación)

Ejecutar el notebook entero también abre Chrome. Para trabajar solo con ficheros locales, ejecuta las celdas de preparación y «Desde los ficheros locales». Antes de guardar el notebook en Git, borra sus salidas y números de ejecución.

```sh
uv run jupyter nbconvert --clear-output --inplace notebooks/select_and_score_offers.ipynb
```

## Preparar candidaturas

Ejecuta **Preparar candidaturas** después de la selección que quieras usar. La celda prepara un ZIP descargable por cada oferta de la shortlist. Incluye `Oferta.txt` con el enlace y la descripción, `CV.pdf` y `Carta.docx`. Los archivos se guardan en `output/candidaturas/` del proyecto o, si Jupyter se abrió desde `notebooks/`, en `notebooks/output/candidaturas/`.

Para probar la descarga con una oferta ya guardada, ejecuta la primera celda del notebook y después **Preparar candidaturas**. Cuando no hay ofertas en «Las mejores», la celda muestra un desplegable con las ofertas de LinkedIn que tienen descripción. Elige una y pulsa **Generar ZIP**. La prueba se hace con el detalle local guardado.

El CV base es `data/cv-base.md`. Usa un título de nivel 1 con tu nombre, líneas de contacto y secciones con párrafos y viñetas. El PDF usa tipografía Inter, encabezados verde petróleo y texto seleccionable en una columna. La foto circular se carga de `data/cv-portrait.png` cuando está disponible. Las viñetas pertinentes pasan primero dentro de su bloque y conservan sus datos y texto. El notebook muestra aparte las palabras clave respaldadas por el CV y las que merecen revisión. La evaluación del ATS depende del sistema que use cada empresa.

La carta se redacta con un modelo de Ollama en el equipo, en inglés, español o francés según la oferta. Para esta celda hace falta Ollama escuchando en `127.0.0.1:11434` y un modelo local. Usa `llama3.2` por defecto. Puedes elegir otro modelo local instalado con `OLLAMA_APPLICATION_MODEL`. Lee ambos borradores antes de usarlos para aplicar.

## Marcar ofertas

La última celda define `mark_offer(offer_id, mark)` y `unmark_offer(offer_id)`. Añade una celda con el identificador que aparece junto a la oferta y ejecuta una llamada.

```python
mark_offer("<offer_id>", "applied")
mark_offer("<offer_id>", "not_interested")
unmark_offer("<offer_id>")
```

La marca excluye la oferta en los dos flujos a partir de la próxima ejecución. Al quitarla, la oferta vuelve a seguir las reglas de su estado y origen. [Marcas](docs/REFERENCIA.md#marcas)

## LinkedIn

### Iniciar sesión en LinkedIn

`uv run python -m job_helper.login` abre Chrome para que inicies sesión y espera hasta que cierres la ventana. La sesión queda en `data/chrome-profile/`. Si otra ventana usa ese perfil, ciérrala antes de leer LinkedIn.

### Límites y desbloqueo

La lectura aplica los topes de `criteria.yaml`, con un máximo de 3 búsquedas por ejecución, 30 aperturas por ejecución y 60 al día. Lee resultados con desplazamientos acotados de rueda y abre los detalles de las ofertas elegibles. Los selectores dependen del idioma y de la interfaz que sirva LinkedIn. [Lectura de LinkedIn](docs/REFERENCIA.md#lectura-de-linkedin)

Si aparece un captcha, un aviso de restricción u otra señal de riesgo, la lectura se detiene, crea `data/run-block` y guarda lo que alcanzó a leer. Los errores `linkedin.risk` y `run.blocked` se resuelven revisando primero LinkedIn con el perfil del proyecto. Si se cerró la sesión, vuelve a iniciarla. Una vez resuelta la incidencia, borra `data/run-block` y vuelve a ejecutar la celda. [Señales de riesgo](docs/REFERENCIA.md#señales-de-riesgo-y-desbloqueo)

## Privacidad

- `data/offers.sqlite3` guarda identificadores, datos básicos, notas, marcas y texto de ofertas. El campo `offer_json` contiene una lista blanca de datos del detalle para reevaluarlo sin abrirlo otra vez. Las URL del detalle son canónicas y se excluyen el HTML bruto, las credenciales, los iframes y la sección del equipo de contratación. Los respaldos `.bak` contienen los datos de las versiones previas. [Estado guardado de las ofertas](docs/REFERENCIA.md#estado-guardado-de-las-ofertas)
- `data/run-block` guarda la señal, la fecha y la URL sin parámetros ni fragmento. `data/linkedin_activity.log` guarda timestamps, eventos, motivos de parada y URL de las ofertas abiertas u omitidas.
- Con la memoria activa, Ollama recibe texto de ofertas para calcular embeddings en `OLLAMA_BASE_URL`. Si configuras un servidor remoto, ese servidor recibe el texto. Mem0 guarda las marcadas sin inferencia y Qdrant queda en `127.0.0.1:6334`. La puntuación usa el perfil dentro del proceso. [Memoria de ofertas marcadas](docs/REFERENCIA.md#memoria-de-ofertas-marcadas)
- Git ignora `data/`, `.env`, `profile.md`, `criteria.yaml` y `offers.yaml`. Para borrar los datos guardados, cierra las sesiones del proyecto y elimina los ficheros correspondientes. Eliminar la base y sus copias también elimina las marcas allí guardadas. [Borrar datos](docs/REFERENCIA.md#borrar-datos)

## Comprobaciones

| Comprobación | Comando |
| --- | --- |
| Tests | `uv run pytest` |
| Linter | `uv run ruff check` |
| Formato | `uv run ruff format --check` |
| Fronteras entre capas | `uv run lint-imports` |

Los tests de navegador usan dobles de Playwright. La verificación en vivo se hace desde el notebook con una búsqueda y `max_offers_opened: 3`, repitiendo la ejecución para confirmar que no reabre los identificadores conocidos y comprobando después que un `data/run-block` creado a mano impide abrir Chrome. [Arquitectura y pruebas](docs/ARCHITECTURE.md)
