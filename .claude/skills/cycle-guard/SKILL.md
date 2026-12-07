---
name: cycle-guard
description: "Guardia obligatoria del ciclo de delivery-workflow: un hook que impide al orquestador esperar a un subagente con llamadas vacías, llevar dos issues en una sesión y seguir con el contexto por encima del umbral de la sesión (su arranque más 50.000 tokens, con 80.000 como mínimo). apm install la registra en Claude Code, Cursor y Codex; en OpenCode, y si falta en cualquiera, se instala con /cycle-guard --tool. Úsala cuando check-status diga «Guardia: falta» o «desincronizada»."
---

### Herramienta: SETUP_CYCLE_GUARD

- **Descripción**: Comprueba, instala o quita la guardia del ciclo en una herramienta. La guardia es un hook (un plugin en OpenCode) que se ejecuta antes de cada herramienta del orquestador y aplica estas reglas, en este orden:
  1. **Una sesión, una issue.** La primera issue que nombra la sesión (un encargo `Issue: N` o `issue-spec ORDEN N`) queda fijada. Otra issue, o crear una issue nueva con `manage-issue.sh`, se rechaza: la siguiente va en un chat nuevo con «continúa #N».
  2. **Subagente en marcha.** Mientras haya un subagente pendiente, el orquestador no puede usar ninguna herramienta, salvo lanzar otro subagente. El primer intento se rechaza; el segundo corta el turno en Claude Code y OpenCode, y en Cursor y Codex se sigue rechazando cada intento. Un pendiente caduca a los 30 minutos.
  3. **Contexto.** En Claude Code y OpenCode, el umbral de la sesión es max(80.000, punto de partida + 50.000) tokens. El punto de partida es el contexto del primer mensaje del asistente (en OpenCode, del primer paso de la sesión raíz) y queda guardado en el estado de la sesión. `CYCLE_GUARD_CONTEXT_LIMIT` cambia el mínimo de 80.000. En Claude Code, si el último mensaje del orquestador pasa del umbral, la llamada se rechaza y pide `/compact` en este chat. En OpenCode, el plugin pide la compactación de la sesión. En Codex, `apply` fija `model_auto_compact_token_limit = 80000`, sin punto de partida. Cursor no da ni tokens ni compactación: ahí manda la regla 1.
  4. **Esperas vacías.** `true`, `:`, `wait`, `sleep N`, `echo …` y `printf …`, solos o encadenados, se rechazan; la segunda vez, igual que en la regla 2.

  Las llamadas de los subagentes pasan siempre. Un fallo interno de la guardia (JSON roto, estado ilegible) deja pasar la llamada y escribe el motivo por stderr. El estado vive en `.cycle-guard/`, que lleva su propio `.gitignore`.
- **Comando de Terminal**: `node "<carpeta de esta skill>/scripts/setup-cycle-guard.mjs" ORDEN --tool HERRAMIENTA`, desde la raíz del repositorio.

La carpeta de esta skill es la que contiene este `SKILL.md`: en opencode, Cursor y Codex, `.agents/skills/cycle-guard`; en Claude Code, `${CLAUDE_SKILL_DIR}`. Requiere Node 24+.

#### Especificación de Argumentos

1. **Orden** _(Obligatorio)_:
   - `status`: una línea para `check-status`, con todas las herramientas que tienen carpeta de agentes. No lleva `--tool`.
   - `detect`: JSON con `state` (`activa`, `falta` o `desincronizada`) y su motivo. No escribe.
   - `apply`: en OpenCode copia el plugin a `.opencode/plugins/delivery-workflow-cycle-guard/`. En Claude Code, Cursor y Codex comprueba el hook que dejó `apm install` y, si falta, registra el de la skill. En Codex fija además el umbral de compactación, sin pisar un valor que ya exista.
   - `reset`: quita el hook o el plugin y el umbral de Codex que escribió la skill. El ciclo no arranca sin guardia.
2. **`--tool`** _(Obligatorio salvo en `status`)_: `opencode`, `claude`, `cursor` o `codex`, la misma que en `apm install --target`. Sin él, el script para con código 2.
3. **`--root RUTA`** _(Opcional)_: raíz del proyecto; por defecto la del repositorio git.

#### Reglas de Invocación Críticas

- **Tú hablas, el script no**: El script no pregunta. Si la persona no dijo la herramienta, pregúntala antes de lanzar `apply`.
- **Flujo**: lanza `detect --tool X`; si no dice `activa`, lanza `apply --tool X` y vuelve a lanzar `detect`. Después, pide recargar la herramienta para que lea el hook o el plugin.
- **Gate de ejecutables de APM**: si el proyecto lo tiene activo, el hook no corre hasta `apm approve venturars/delivery-workflow`. Dilo si `detect` sigue en `falta` después de `apply`.
- **`reset` es una excepción**: Lánzalo solo si la persona lo pide con sus palabras, y avisa de que `/delivery-workflow` no arrancará el ciclo hasta que vuelva la guardia.
- **Procesamiento de respuestas**: El script escribe JSON por stdout con las claves en inglés. Si sale con un código distinto de 0, enseña el mensaje de stderr.
