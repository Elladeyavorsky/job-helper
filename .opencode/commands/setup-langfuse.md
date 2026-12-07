---
description: 'Activa de forma opcional el monitoreo local con Langfuse en este proyecto:
  levanta Langfuse v4 en Docker solo en localhost, registra el hook o el plugin de
  telemetría de la herramienta que se le indica con --tool (opencode, Claude Code,
  Cursor o Codex), y deja las claves LANGFUSE_* en el .env. Úsala cuando la persona
  quiera trazas privadas del ciclo de agentes; sin ella, apm install no añade nada
  de Langfuse.'
---

Carga la skill `setup-langfuse` y ejecútala con estos argumentos: $ARGUMENTS