#!/usr/bin/env node
// Instala, comprueba y quita la guardia del ciclo en una herramienta.
// En Claude Code, Cursor y Codex el hook lo registra `apm install` (paquetes cycle-guard-*);
// `apply` solo lo escribe si falta. En OpenCode, que no recibe hooks de APM, copia el plugin.
// En Codex además fija el umbral de compactación.
import { createHash } from "node:crypto";
import { execFileSync } from "node:child_process";
import { copyFileSync, existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

import { CONTEXT_LIMIT, TOOLS } from "./guard.mjs";

const here = dirname(fileURLToPath(import.meta.url));
export const PLUGIN_SRC = join(here, "..", "assets", "opencode-plugin", "index.ts");
export const PLUGIN_DIR = ".opencode/plugins/delivery-workflow-cycle-guard";
export const AGENTS_DIRS = { opencode: ".opencode/agents", claude: ".claude/agents", cursor: ".cursor/agents", codex: ".codex/agents" };

/** Eventos que la guardia necesita en cada herramienta con hooks. */
export const REQUIRED_EVENTS = {
  claude: ["PreToolUse", "SubagentStart", "SubagentStop", "UserPromptSubmit"],
  cursor: ["preToolUse", "subagentStart", "subagentStop", "beforeSubmitPrompt"],
  codex: ["SessionStart", "PreToolUse", "SubagentStart", "SubagentStop", "UserPromptSubmit"],
};

const HOOK_FILES = { claude: ".claude/settings.json", cursor: ".cursor/hooks.json", codex: ".codex/hooks.json" };

/** Ruta del guard.mjs de la skill instalada, como la ve cada herramienta. */
export const SKILL_GUARD = {
  claude: ".claude/skills/cycle-guard/scripts/guard.mjs",
  cursor: ".agents/skills/cycle-guard/scripts/guard.mjs",
  codex: ".agents/skills/cycle-guard/scripts/guard.mjs",
  opencode: ".agents/skills/cycle-guard/scripts/guard.mjs",
};

export function fallbackCommand(tool) {
  if (tool === "claude") return `node "\${CLAUDE_PROJECT_DIR}/${SKILL_GUARD.claude}" --tool claude`;
  return `node ${SKILL_GUARD[tool]} --tool ${tool}`;
}

class SetupError extends Error {
  constructor(message, code = 1) {
    super(message);
    this.code = code;
  }
}

export function parseArgs(argv) {
  const opts = { command: argv[0] ?? null, tool: null, root: null };
  for (let i = 1; i < argv.length; i += 1) {
    if (argv[i] === "--tool") opts.tool = argv[++i] ?? null;
    else if (argv[i] === "--root") opts.root = argv[++i] ?? null;
    else throw new SetupError(`Opción desconocida: ${argv[i]}`);
  }
  return opts;
}

function gitRoot(cwd) {
  try {
    return execFileSync("git", ["rev-parse", "--show-toplevel"], { cwd, encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] }).trim();
  } catch {
    return cwd;
  }
}

function readText(path) {
  return existsSync(path) ? readFileSync(path, "utf8") : null;
}

function readJson(path) {
  const text = readText(path);
  if (text === null) return null;
  try {
    return JSON.parse(text);
  } catch {
    throw new SetupError(`${path} no es JSON válido; no se toca.`);
  }
}

const sha = (text) => createHash("sha256").update(text).digest("hex");

// ── Hooks ────────────────────────────────────────────────────────────────────

function entryCommands(entry) {
  if (!entry || typeof entry !== "object") return [];
  if (typeof entry.command === "string") return [entry.command];
  return Array.isArray(entry.hooks) ? entry.hooks.map((h) => h?.command).filter((c) => typeof c === "string") : [];
}

export function isGuardCommand(command) {
  return /cycle-guard[^"'\s]*[\\/]scripts[\\/]guard\.mjs/.test(String(command ?? ""));
}

/** Para cada evento, los comandos de la guardia registrados. */
export function guardCommands(config, tool) {
  const out = {};
  for (const event of REQUIRED_EVENTS[tool]) {
    const entries = Array.isArray(config?.hooks?.[event]) ? config.hooks[event] : [];
    out[event] = entries.flatMap(entryCommands).filter(isGuardCommand);
  }
  return out;
}

function scriptFromCommand(command, root) {
  const match = /node\s+"?([^"]+?guard\.mjs)"?(?:\s|$)/.exec(command);
  if (!match) return null;
  return resolve(root, match[1].replace(/\$\{?CLAUDE_PROJECT_DIR\}?/g, root));
}

export function hookStatus(root, tool) {
  const config = readJson(join(root, HOOK_FILES[tool]));
  const commands = guardCommands(config, tool);
  const missing = Object.entries(commands)
    .filter(([, list]) => list.length === 0)
    .map(([event]) => event);
  if (missing.length === REQUIRED_EVENTS[tool].length) return { state: "falta", reason: `sin hooks en ${HOOK_FILES[tool]}` };
  if (missing.length) return { state: "desincronizada", reason: `faltan ${missing.join(", ")} en ${HOOK_FILES[tool]}` };
  const broken = [...new Set(Object.values(commands).flat())].map((c) => scriptFromCommand(c, root)).filter((p) => p && !existsSync(p));
  if (broken.length) return { state: "desincronizada", reason: `no existe ${broken[0]}` };
  return { state: "activa", reason: null };
}

function addFallbackHooks(config, tool) {
  const next = config && typeof config === "object" ? structuredClone(config) : {};
  if (tool === "cursor") next.version = next.version ?? 1;
  next.hooks = next.hooks ?? {};
  const command = fallbackCommand(tool);
  const present = guardCommands(next, tool);
  for (const event of REQUIRED_EVENTS[tool]) {
    if (present[event].length) continue;
    const list = Array.isArray(next.hooks[event]) ? next.hooks[event] : [];
    if (tool === "cursor") list.push({ command, timeout: 10 });
    else list.push({ ...(tool === "claude" ? { matcher: "*" } : {}), hooks: [{ type: "command", command, timeout: 10 }] });
    next.hooks[event] = list;
  }
  return next;
}

function removeGuardHooks(config) {
  if (!config?.hooks) return { config, removed: 0 };
  const next = structuredClone(config);
  let removed = 0;
  for (const [event, entries] of Object.entries(next.hooks)) {
    if (!Array.isArray(entries)) continue;
    const kept = [];
    for (const entry of entries) {
      if (typeof entry?.command === "string") {
        if (isGuardCommand(entry.command)) removed += 1;
        else kept.push(entry);
        continue;
      }
      if (Array.isArray(entry?.hooks)) {
        const hooks = entry.hooks.filter((h) => !isGuardCommand(h?.command));
        removed += entry.hooks.length - hooks.length;
        if (hooks.length) kept.push({ ...entry, hooks });
        continue;
      }
      kept.push(entry);
    }
    if (kept.length) next.hooks[event] = kept;
    else delete next.hooks[event];
  }
  if (Object.keys(next.hooks).length === 0) delete next.hooks;
  return { config: next, removed };
}

// ── Codex: umbral de compactación ────────────────────────────────────────────

const COMPACT_KEY = /^\s*model_auto_compact_token_limit\s*=\s*([0-9_]+)/m;

export function codexCompactLimit(text) {
  const match = COMPACT_KEY.exec(text ?? "");
  return match ? Number(match[1].replace(/_/g, "")) : null;
}

/** Añade la clave en la raíz del TOML, antes de la primera tabla. Conserva un valor que ya exista. */
export function withCodexCompactLimit(text, limit = CONTEXT_LIMIT) {
  const current = codexCompactLimit(text);
  if (current !== null) return { text, changed: false, kept: current };
  const line = `model_auto_compact_token_limit = ${limit} # cycle-guard: compacta el orquestador al pasar ${limit} tokens`;
  const source = text ?? "";
  const lines = source.split("\n");
  const firstTable = lines.findIndex((l) => /^\s*\[/.test(l));
  if (firstTable === -1) return { text: `${source.replace(/\n*$/, source ? "\n" : "")}${line}\n`, changed: true, kept: null };
  lines.splice(firstTable, 0, line, "");
  return { text: lines.join("\n"), changed: true, kept: null };
}

export function withoutCodexCompactLimit(text) {
  if (!text) return { text, changed: false };
  const next = text.replace(/^model_auto_compact_token_limit\s*=.*# cycle-guard:.*\n(\n)?/m, "");
  return { text: next, changed: next !== text };
}

// ── OpenCode ─────────────────────────────────────────────────────────────────

export function opencodeStatus(root) {
  const plugin = join(root, PLUGIN_DIR, "index.ts");
  if (!existsSync(plugin)) return { state: "falta", reason: `sin plugin en ${PLUGIN_DIR}` };
  if (!existsSync(join(root, SKILL_GUARD.opencode))) return { state: "desincronizada", reason: `no existe ${SKILL_GUARD.opencode}` };
  if (existsSync(PLUGIN_SRC) && sha(readFileSync(plugin, "utf8")) !== sha(readFileSync(PLUGIN_SRC, "utf8"))) {
    return { state: "desincronizada", reason: "el plugin no coincide con el del paquete: ejecuta apply" };
  }
  return { state: "activa", reason: null };
}

// ── Órdenes ──────────────────────────────────────────────────────────────────

function requireTool(tool) {
  if (!tool) throw new SetupError(`Falta --tool. Usa --tool ${TOOLS.join("|")}, la misma herramienta que en apm install --target.`, 2);
  if (!TOOLS.includes(tool)) throw new SetupError(`Herramienta desconocida: ${tool}. Usa ${TOOLS.join("|")}.`, 2);
}

export function detect({ root, tool }) {
  requireTool(tool);
  if (tool === "opencode") return { tool, ...opencodeStatus(root) };
  const hooks = hookStatus(root, tool);
  if (tool !== "codex" || hooks.state !== "activa") return { tool, ...hooks };
  const limit = codexCompactLimit(readText(join(root, ".codex", "config.toml")));
  if (limit === null) return { tool, state: "desincronizada", reason: "falta model_auto_compact_token_limit en .codex/config.toml: ejecuta apply" };
  return { tool, state: "activa", reason: null, compactLimit: limit };
}

export function apply({ root, tool }) {
  requireTool(tool);
  const changes = [];
  const warnings = [];
  if (tool === "opencode") {
    const target = join(root, PLUGIN_DIR, "index.ts");
    mkdirSync(dirname(target), { recursive: true });
    copyFileSync(PLUGIN_SRC, target);
    changes.push(`${PLUGIN_DIR}/index.ts`);
  } else {
    const path = join(root, HOOK_FILES[tool]);
    const before = hookStatus(root, tool);
    if (before.state !== "activa") {
      const next = addFallbackHooks(readJson(path), tool);
      mkdirSync(dirname(path), { recursive: true });
      writeFileSync(path, `${JSON.stringify(next, null, 2)}\n`);
      changes.push(HOOK_FILES[tool]);
      warnings.push("apm install no dejó la guardia registrada: se registró la de la skill. Si APM tiene activo el gate de ejecutables, aprueba el paquete con apm approve.");
    }
    if (tool === "codex") {
      const configPath = join(root, ".codex", "config.toml");
      const result = withCodexCompactLimit(readText(configPath));
      if (result.changed) {
        mkdirSync(dirname(configPath), { recursive: true });
        writeFileSync(configPath, result.text);
        changes.push(".codex/config.toml");
      } else if (result.kept !== CONTEXT_LIMIT) {
        warnings.push(`.codex/config.toml ya fija model_auto_compact_token_limit = ${result.kept}: se conserva.`);
      }
    }
  }
  return { tool, command: "apply", changes, warnings, status: detect({ root, tool }) };
}

export function reset({ root, tool }) {
  requireTool(tool);
  const changes = [];
  if (tool === "opencode") {
    const dir = join(root, PLUGIN_DIR);
    if (existsSync(dir)) {
      rmSync(dir, { recursive: true, force: true });
      changes.push(PLUGIN_DIR);
    }
  } else {
    const path = join(root, HOOK_FILES[tool]);
    const config = readJson(path);
    const { config: next, removed } = removeGuardHooks(config);
    if (removed) {
      writeFileSync(path, `${JSON.stringify(next, null, 2)}\n`);
      changes.push(HOOK_FILES[tool]);
    }
    if (tool === "codex") {
      const configPath = join(root, ".codex", "config.toml");
      const result = withoutCodexCompactLimit(readText(configPath));
      if (result.changed) {
        writeFileSync(configPath, result.text);
        changes.push(".codex/config.toml");
      }
    }
  }
  return { tool, command: "reset", changes, note: "La guardia es obligatoria para el ciclo: check-status parará hasta que vuelva." };
}

/** Herramientas instaladas en el proyecto: las que tienen carpeta de agentes. */
export function toolsPresent(root) {
  return TOOLS.filter((tool) => existsSync(join(root, AGENTS_DIRS[tool])));
}

/** Una línea para check-status. */
export function statusLine({ root }) {
  const tools = toolsPresent(root);
  if (tools.length === 0) return "falta (no hay carpeta de agentes; ejecuta apm install --target <herramienta>)";
  const results = tools.map((tool) => {
    try {
      return detect({ root, tool });
    } catch (e) {
      return { tool, state: "desincronizada", reason: e.message };
    }
  });
  const bad = results.filter((r) => r.state !== "activa");
  if (bad.length === 0) return `activa (${tools.join(", ")})`;
  const worst = bad.some((r) => r.state === "falta") ? "falta" : "desincronizada";
  const detail = bad.map((r) => `${r.tool}: ${r.reason}`).join("; ");
  const fix = bad.map((r) => `/cycle-guard --tool ${r.tool}`).join(", ");
  return `${worst} (${detail}). Ejecuta ${fix}`;
}

export function run(argv, { cwd = process.cwd() } = {}) {
  const opts = parseArgs(argv);
  const root = resolve(opts.root ?? gitRoot(cwd));
  switch (opts.command) {
    case "status":
      return statusLine({ root });
    case "detect":
      return JSON.stringify(detect({ root, tool: opts.tool }), null, 2);
    case "apply":
      return JSON.stringify(apply({ root, tool: opts.tool }), null, 2);
    case "reset":
      return JSON.stringify(reset({ root, tool: opts.tool }), null, 2);
    default:
      throw new SetupError("Uso: setup-cycle-guard.mjs status | detect|apply|reset --tool opencode|claude|cursor|codex [--root RUTA]", 2);
  }
}

if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href === import.meta.url) {
  try {
    process.stdout.write(`${run(process.argv.slice(2))}\n`);
  } catch (e) {
    process.stderr.write(`${e.message}\n`);
    process.exit(typeof e.code === "number" ? e.code : 1);
  }
}
