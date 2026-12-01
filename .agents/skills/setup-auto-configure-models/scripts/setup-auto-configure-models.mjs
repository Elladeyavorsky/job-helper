#!/usr/bin/env node
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { pathToFileURL } from "node:url";

export const MARK = "setup-auto-configure-models";
export const DESC_INSTALL = `Restaurar modelos tras apm install (${MARK})`;
export const DESC_UPDATE = `Restaurar modelos tras apm update (${MARK})`;
export const EVENTS = ["post-install", "post-update"];
export const TIMEOUT_SEC = 90;
const APM_YML = "apm.yml";

export class SetupAutoConfigureModelsError extends Error {
  constructor(message, code = 1) {
    super(message);
    this.code = code;
  }
}

export const USAGE = [
  "Uso: setup-auto-configure-models.mjs <detect|apply|reset> [opciones]",
  "  detect   Estado del bloque lifecycle en apm.yml (JSON). No escribe.",
  "  apply    Escribe post-install y post-update que llaman a post-apm-apply.mjs.",
  "  reset    Quita solo las entradas gestionadas por esta skill.",
  "Opciones: --root RUTA",
].join("\n");

export function parseArgs(argv) {
  const [command, ...rest] = argv;
  const opts = { command, root: null };
  for (let i = 0; i < rest.length; i++) {
    const a = rest[i];
    if (a === "--root") {
      const value = rest[++i];
      if (value === undefined || value === "" || value.startsWith("--")) {
        throw new SetupAutoConfigureModelsError("--root necesita una ruta.", 2);
      }
      opts.root = value;
    } else throw new SetupAutoConfigureModelsError(`Argumento desconocido: ${a}\n${USAGE}`, 2);
  }
  return opts;
}

export function gitRoot(cwd) {
  try {
    return execFileSync("git", ["rev-parse", "--show-toplevel"], { cwd, encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] }).trim();
  } catch {
    return null;
  }
}

export function postApmApplyRel(root) {
  const candidates = [
    ".agents/skills/configure-models/scripts/post-apm-apply.mjs",
    ".claude/skills/configure-models/scripts/post-apm-apply.mjs",
  ];
  for (const rel of candidates) {
    if (existsSync(join(root, rel))) return rel.replace(/\\/g, "/");
  }
  return null;
}

export function lifecycleCommand(root) {
  const rel = postApmApplyRel(root);
  if (!rel) return null;
  return `node ${rel}`;
}

export function buildEntry(description, command) {
  return [
    "    - type: command",
    `      description: "${description}"`,
    `      command: ${command}`,
    `      timeoutSec: ${TIMEOUT_SEC}`,
  ];
}

export function buildLifecycleYaml(command) {
  return [
    "lifecycle:",
    "  post-install:",
    ...buildEntry(DESC_INSTALL, command),
    "  post-update:",
    ...buildEntry(DESC_UPDATE, command),
    "",
  ].join("\n");
}

function normalizeNewlines(text) {
  return text.replace(/\r\n/g, "\n");
}

function isManagedBlockLines(lines) {
  return lines.some((l) => /^ {6}description:\s*/.test(l) && l.includes(`(${MARK})`));
}

/** Quita entradas `- type: command` gestionadas bajo lifecycle. */
export function stripManagedLifecycle(text) {
  const lines = normalizeNewlines(text).split("\n");
  const out = [];
  let i = 0;
  let inLifecycle = false;
  while (i < lines.length) {
    const line = lines[i];
    if (!inLifecycle && /^lifecycle:\s*$/.test(line)) {
      inLifecycle = true;
      out.push(line);
      i++;
      continue;
    }
    if (inLifecycle && /^[^\s#]/.test(line) && line.trim() !== "") {
      inLifecycle = false;
    }
    if (!inLifecycle) {
      out.push(line);
      i++;
      continue;
    }
    if (/^    - /.test(line)) {
      const block = [line];
      i++;
      while (i < lines.length) {
        const l = lines[i];
        if (/^    - /.test(l)) break;
        if (/^  [a-z-]+:\s*$/.test(l)) break;
        if (/^[^\s#]/.test(l) && l.trim() !== "") break;
        block.push(l);
        i++;
      }
      if (!isManagedBlockLines(block)) out.push(...block);
      continue;
    }
    out.push(line);
    i++;
  }
  return pruneEmptyLifecycle(out.join("\n"));
}

function pruneEmptyLifecycle(text) {
  const lines = normalizeNewlines(text).split("\n");
  const start = lines.findIndex((l) => /^lifecycle:\s*$/.test(l));
  if (start === -1) return text;
  let end = start + 1;
  while (end < lines.length) {
    const l = lines[end];
    if (/^[^\s#]/.test(l) && l.trim() !== "") break;
    end++;
  }
  const section = lines.slice(start, end);
  if (section.some((l) => /^    - /.test(l))) return text;
  const merged = [...lines.slice(0, start), ...lines.slice(end)].join("\n");
  return merged.replace(/\n{3,}/g, "\n\n");
}

function readCommandForDescription(text, description) {
  const esc = description.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const re = new RegExp(`description:\\s*"${esc}"\\s*\\n\\s*command:\\s*(.+?)(?:\\s*$)`, "m");
  const m = re.exec(normalizeNewlines(text));
  return m ? m[1].trim() : null;
}

function ensureNewline(text) {
  const t = text.replace(/\s+$/, "");
  return `${t}\n`;
}

/**
 * Inserta o sustituye las entradas gestionadas bajo cada evento de lifecycle.
 */
export function mergeApmYaml(text, command) {
  if (!command) throw new SetupAutoConfigureModelsError("No hay skill configure-models desplegada. Ejecuta apm install.", 3);
  let body = stripManagedLifecycle(text);
  if (!/^lifecycle:/m.test(body)) {
    return ensureNewline(body.trimEnd()) + "\n" + buildLifecycleYaml(command);
  }

  const lines = normalizeNewlines(body).split("\n");
  const result = [];
  let i = 0;
  let insideLifecycle = false;
  const eventPresent = Object.fromEntries(EVENTS.map((e) => [e, false]));

  while (i < lines.length) {
    const line = lines[i];
    if (/^lifecycle:\s*$/.test(line)) {
      insideLifecycle = true;
      result.push(line);
      i++;
      continue;
    }
    if (insideLifecycle && /^[^\s#]/.test(line) && line.trim() !== "") {
      for (const ev of EVENTS) {
        if (!eventPresent[ev]) {
          result.push(`  ${ev}:`);
          result.push(...buildEntry(ev === "post-install" ? DESC_INSTALL : DESC_UPDATE, command));
        }
      }
      insideLifecycle = false;
    }
    const eventMatch = insideLifecycle ? /^  (post-install|post-update):\s*$/.exec(line) : null;
    if (eventMatch) {
      const ev = eventMatch[1];
      eventPresent[ev] = true;
      result.push(line);
      result.push(...buildEntry(ev === "post-install" ? DESC_INSTALL : DESC_UPDATE, command));
      i++;
      while (i < lines.length) {
        const l = lines[i];
        if (/^  [a-z-]+:\s*$/.test(l)) break;
        if (/^[^\s#]/.test(l) && l.trim() !== "") break;
        if (/^    - /.test(l)) {
          const block = [l];
          i++;
          while (i < lines.length) {
            const n = lines[i];
            if (/^    - /.test(n)) break;
            if (/^  [a-z-]+:\s*$/.test(n)) break;
            if (/^[^\s#]/.test(n) && n.trim() !== "") break;
            block.push(n);
            i++;
          }
          if (!isManagedBlockLines(block)) result.push(...block);
          continue;
        }
        if (l.trim() === "") {
          i++;
          continue;
        }
        break;
      }
      continue;
    }
    result.push(line);
    i++;
  }
  if (insideLifecycle) {
    for (const ev of EVENTS) {
      if (!eventPresent[ev]) {
        result.push(`  ${ev}:`);
        result.push(...buildEntry(ev === "post-install" ? DESC_INSTALL : DESC_UPDATE, command));
      }
    }
  }
  return ensureNewline(result.join("\n"));
}

export function detectState(root) {
  const path = join(root, APM_YML);
  const expectedCmd = lifecycleCommand(root);
  let text = "";
  let exists = false;
  try {
    text = readFileSync(path, "utf8");
    exists = true;
  } catch (e) {
    if (e.code !== "ENOENT") throw e;
  }
  const events = {};
  for (const ev of EVENTS) {
    const desc = ev === "post-install" ? DESC_INSTALL : DESC_UPDATE;
    let result = "ausente";
    const cmd = exists ? readCommandForDescription(text, desc) : null;
    if (cmd) {
      result = expectedCmd && cmd === expectedCmd ? "igual" : "desincronizado";
    }
    events[ev] = { result, command: cmd };
  }
  return {
    apmYml: exists ? "presente" : "ausente",
    postApmApply: expectedCmd ? "presente" : "ausente",
    expectedCommand: expectedCmd,
    events,
  };
}

export async function run(argv) {
  const opts = parseArgs(argv);
  if (!["detect", "apply", "reset"].includes(opts.command)) {
    throw new SetupAutoConfigureModelsError(USAGE, 2);
  }
  const root = resolve(opts.root ?? gitRoot(process.cwd()) ?? process.cwd());
  if (!opts.root && !gitRoot(root)) {
    throw new SetupAutoConfigureModelsError("No es un repositorio git.", 3);
  }
  const path = join(root, APM_YML);

  if (opts.command === "detect") {
    return JSON.stringify(detectState(root), null, 2);
  }

  if (opts.command === "reset") {
    let text;
    try {
      text = readFileSync(path, "utf8");
    } catch (e) {
      if (e.code === "ENOENT") {
        return JSON.stringify({ apmYml: "ausente", result: "igual" }, null, 2);
      }
      throw e;
    }
    const next = stripManagedLifecycle(text);
    const changed = normalizeNewlines(next) !== normalizeNewlines(text);
    if (changed) writeFileSync(path, ensureNewline(next), "utf8");
    return JSON.stringify({ apmYml: changed ? "actualizado" : "igual", result: changed ? "quitado" : "igual" }, null, 2);
  }

  const command = lifecycleCommand(root);
  if (!command) {
    throw new SetupAutoConfigureModelsError(
      "No se encuentra post-apm-apply.mjs. Ejecuta apm install venturars/delivery-workflow.",
      3,
    );
  }
  let text = "";
  try {
    text = readFileSync(path, "utf8");
  } catch (e) {
    if (e.code === "ENOENT") throw new SetupAutoConfigureModelsError(`Falta ${APM_YML} en la raíz del proyecto.`, 3);
    throw e;
  }
  const next = mergeApmYaml(text, command);
  const changed = normalizeNewlines(next) !== normalizeNewlines(text);
  if (changed) writeFileSync(path, next, "utf8");
  return JSON.stringify(
    {
      apmYml: changed ? "actualizado" : "igual",
      expectedCommand: command,
      events: detectState(root).events,
      notes: [
        "Ejecuta «apm lifecycle trust» en la raíz del proyecto para autorizar estos scripts en tu máquina.",
        "La primera elección de modelos sigue siendo con /configure-models si aún no hay nada en .git/delivery-workflow-models.json.",
      ],
    },
    null,
    2,
  );
}

if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href === import.meta.url) {
  run(process.argv.slice(2))
    .then((out) => console.log(out))
    .catch((e) => {
      console.error(e.message);
      process.exitCode = typeof e.code === "number" ? e.code : 1;
    });
}