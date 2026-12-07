---
description: 'Guardia obligatoria del ciclo de delivery-workflow: un hook que impide
  al orquestador esperar a un subagente con llamadas vacías, llevar dos issues en
  una sesión y seguir con el contexto por encima del umbral de la sesión (su arranque
  más 50.000 tokens, con 80.000 como mínimo). apm install la registra en Claude Code,
  Cursor y Codex; en OpenCode, y si falta en cualquiera, se instala con /cycle-guard
  --tool. Úsala cuando check-status diga «Guardia: falta» o «desincronizada».'
---

Carga la skill `cycle-guard` y ejecútala con estos argumentos: $ARGUMENTS