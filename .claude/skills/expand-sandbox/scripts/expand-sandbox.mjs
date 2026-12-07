#!/usr/bin/env node
// Diagnostica un fallo del sandbox y fusiona el cambio mínimo: dominio, socket Unix en Claude u origin HTTPS.
// Reutiliza setup-sandbox.mjs. JSON en stdout. No pregunta.
import { spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import { isAbsolute, join, relative, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import {
  SetupSandboxError,
  TOOLS,
  assertInside,
  lineDiff,
  mergeClaude,
  assertToml,
  ignoreState,
  mergeCursor,
  originState,
  parseProjectJson,
  readIfExists,
  redactText,
  toolsPresent,
  writeAll,
} from "../../setup-sandbox/scripts/setup-sandbox.mjs";

const sameJson = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const toText = (data) => `${JSON.stringify(data, null, 2)}\n`;

export const CODEX_FILE = ".codex/config.toml";
export const KEYS = {
  domain: {
    claude: "sandbox.network.allowedDomains",
    cursor: "networkPolicy.allow",
    codex: "permissions.github-net.network.domains",
  },
  socket: { claude: "sandbox.network.allowUnixSockets" },
  origin: { origin: "git remote set-url origin" },
};

const CODEX_SKELETON = [
  'default_permissions = "github-net"',
  "",
  "[features]",
  "network_proxy = true",
  "",
  "[permissions.github-net]",
  'extends = ":workspace"',
  "",
  "[permissions.github-net.network]",
  "enabled = true",
  "",
  "[permissions.github-net.network.domains]",
].join("\n");

export const USAGE = [
  "Uso: expand-sandbox.mjs <detect|apply> [opciones]",
  "  detect    Qué escribiría apply (JSON). No escribe nada. diagnose es un alias.",
  "  apply     Fusiona el cambio mínimo. Si el sandbox impide escribir .claude/settings.local.json, reintenta fuera del sandbox o lánzalo en la terminal. allow es un alias.",
  "Opciones: --domain HOST  --unix-socket RUTA  --origin-https  --error TEXTO",
  "          --target claude|cursor|codex|opencode  --root RUTA",
].join("\n");

export function expandToolsPresent(root) {
  const tools = [...toolsPresent(root)];
  if (existsSync(join(root, ".codex/agents")) && !tools.includes("codex")) tools.push("codex");
  return tools;
}

export function normalizeHost(value) {
  const raw = String(value ?? "").trim().replace(/\.+$/, "");
  if (!raw) throw new SetupSandboxError("El dominio no puede estar vacío.", 2);
  let host = raw;
  if (/^[a-z][a-z0-9+.-]*:\/\//i.test(raw)) {
    let url;
    try {
      url = new URL(raw);
    } catch {
      throw new SetupSandboxError(`Dominio no válido: «${redactText(raw)}».`, 2);
    }
    host = url.hostname;
  }
  host = host.replace(/^\[/, "").replace(/\]$/, "").toLowerCase();
  if (host.includes("*") || host.includes("/") || host.includes("\\") || /[\s@]/.test(host)) {
    throw new SetupSandboxError(`Dominio no válido (sin comodines ni rutas): «${redactText(raw)}».`, 2);
  }
  if (!host) throw new SetupSandboxError("El dominio no puede estar vacío.", 2);
  return host;
}

export function extractHost(text) {
  const src = String(text ?? "");
  const url = src.match(/https?:\/\/[^\s]+/i);
  if (url) {
    try {
      return normalizeHost(url[0]);
    } catch {
      /* la URL no trae un host usable */
    }
  }
  const patterns = [
    /\b(?:ENOTFOUND|getaddrinfo ENOTFOUND)\s+([A-Za-z0-9._-]+)/i,
    /\bCould not resolve(?: host:)?\s+([A-Za-z0-9._-]+)/i,
    /\bblocked(?: by sandbox)?:?\s+([A-Za-z0-9._-]+)/i,
  ];
  for (const re of patterns) {
    const m = src.match(re);
    if (!m) continue;
    // Un host de verdad tiene un punto: «blocked by permission rule» no atribuye el dominio «by».
    if (!m[1].includes(".")) continue;
    try {
      return normalizeHost(m[1]);
    } catch {
      /* el fragmento no es un host usable */
    }
  }
  return null;
}

export function extractSocket(text) {
  const src = String(text ?? "");
  const m = src.match(/(?:unix:\/\/)?(\/[^\s"'`,;]+(?:\.sock|\/sock))\b/) ?? src.match(/\bunix:(\/[^\s"'`]+)/i);
  return m ? m[1] : null;
}

export function attributeChange({ error, domain, unixSocket, originHttps, origin }) {
  const out = [];
  if (domain) out.push({ kind: "domain", domain: normalizeHost(domain) });
  if (unixSocket) out.push({ kind: "unix-socket", socket: unixSocket });
  if (originHttps) out.push({ kind: "origin-https" });
  if (out.length) return out;
  const text = redactText(error ?? "");
  const socket = extractSocket(text);
  if (socket) return [{ kind: "unix-socket", socket }];
  const host = extractHost(text);
  if (host) return [{ kind: "domain", domain: host }];
  if (origin?.ssh) return [{ kind: "origin-https" }];
  return [];
}

export function mergeCodexDomain(text, domain) {
  assertToml(text, CODEX_FILE);
  const base = text ?? `${CODEX_SKELETON}\n`;
  const blockHeader = "[permissions.github-net.network.domains]";
  const lines = String(base).replace(/\r/g, "").split("\n");
  let idx = lines.findIndex((l) => l.trim() === blockHeader);
  if (idx === -1) {
    if (lines.length && lines[lines.length - 1] !== "") lines.push("");
    lines.push(blockHeader);
    idx = lines.length - 1;
  }
  const existing = new Set();
  for (let i = idx + 1; i < lines.length; i++) {
    if (/^\s*\[/.test(lines[i])) break;
    const m = /^\s*"([^"]+)"\s*=\s*"allow"\s*$/.exec(lines[i]);
    if (m) existing.add(m[1]);
  }
  if (existing.has(domain)) return { text: text === null ? `${lines.join("\n").replace(/\n*$/, "")}\n` : text, added: false };
  let insertAt = idx + 1;
  while (insertAt < lines.length && !/^\s*\[/.test(lines[insertAt])) insertAt++;
  lines.splice(insertAt, 0, `"${domain}" = "allow"`);
  return { text: `${lines.join("\n").replace(/\n*$/, "")}\n`, added: true };
}

function jsonPlan(file, path, before, existing, merged) {
  const exists = before !== null;
  const unchanged = exists && sameJson(existing, merged.data);
  const after = unchanged ? before : toText(merged.data);
  return {
    file,
    path,
    before,
    after,
    result: unchanged ? "igual" : exists ? "cambiado" : "nuevo",
    diff: unchanged ? "" : lineDiff(before, after, file),
    notes: [...(merged.notes ?? [])],
  };
}

function planClaude(root, wanted) {
  const file = TOOLS.claude.file;
  const path = join(root, file);
  const before = readIfExists(path);
  const existing = parseProjectJson(before, file);
  return { tool: "claude", name: TOOLS.claude.name, ...jsonPlan(file, path, before, existing, mergeClaude(existing, wanted)) };
}

function planCursor(root, domain) {
  const file = TOOLS.cursor.file;
  const path = join(root, file);
  const before = readIfExists(path);
  const existing = parseProjectJson(before, file);
  return { tool: "cursor", name: TOOLS.cursor.name, ...jsonPlan(file, path, before, existing, mergeCursor(existing, { networkPolicy: { allow: [domain] } })) };
}

function planCodex(root, domain) {
  const path = join(root, CODEX_FILE);
  const before = readIfExists(path);
  const merged = mergeCodexDomain(before, domain);
  const after = merged.added || before === null ? merged.text : before;
  const unchanged = before !== null && after === before;
  return {
    tool: "codex",
    name: "Codex",
    file: CODEX_FILE,
    path,
    before,
    after,
    result: unchanged ? "igual" : before === null ? "nuevo" : "cambiado",
    diff: unchanged ? "" : lineDiff(before, after, CODEX_FILE),
    notes: [KEYS.domain.codex],
  };
}

function git(root, args) {
  const r = spawnSync("git", args, { cwd: root, encoding: "utf8", timeout: 20000 });
  return { status: r.status, stdout: (r.stdout ?? "").trim(), stderr: (r.stderr ?? "").trim(), error: r.error };
}

function selectTools(root, target) {
  const present = expandToolsPresent(root);
  if (!present.length) {
    throw new SetupSandboxError(
      "No hay local de Claude Code (.claude/agents o .claude/skills), Cursor (.cursor/agents), Codex (.codex/agents o .codex) ni opencode (.opencode/agents u opencode.json). Ejecuta apm install antes.",
      3,
    );
  }
  if (!target) return present;
  if (target === "claude" || target === "cursor" || target === "opencode") {
    if (!present.includes(target)) throw new SetupSandboxError(`No hay local de ${TOOLS[target]?.name ?? "opencode"} en este proyecto. ¿Has ejecutado apm install?`, 3);
    return [target];
  }
  if (target === "codex") {
    if (!present.includes("codex")) throw new SetupSandboxError("No hay local de Codex en este proyecto. ¿Has ejecutado apm install?", 3);
    return ["codex"];
  }
  throw new SetupSandboxError(`Herramienta desconocida: «${target}». Vale claude, cursor, codex u opencode.`, 2);
}

// Un fichero versionado en git no se escribe, igual que en setup-sandbox (RF-07): sale como versionado con aviso.
function guardVersioned(root, plan) {
  if (!ignoreState(root, plan.file).tracked) return plan;
  return {
    ...plan,
    result: "versionado",
    after: plan.before,
    diff: "",
    notes: [...plan.notes, `${plan.file} ya está versionado en git: no se escribe. Si quieres que sea tuyo, «git rm --cached ${plan.file}» y vuelve a lanzar detect.`],
  };
}

function plansFor(root, tools, change) {
  if (change.kind === "unix-socket") {
    if (!isAbsolute(change.socket)) throw new SetupSandboxError(`--unix-socket necesita una ruta absoluta: «${change.socket}».`, 2);
    assertInside(root, change.socket);
    if (!tools.includes("claude")) return [];
    return [guardVersioned(root, planClaude(root, { sandbox: { network: { allowUnixSockets: [change.socket] } } }))];
  }
  if (change.kind === "origin-https") return [];
  const domain = change.domain;
  const plans = [];
  if (tools.includes("claude")) plans.push(planClaude(root, { sandbox: { network: { allowedDomains: [domain] } } }));
  if (tools.includes("cursor")) plans.push(planCursor(root, domain));
  if (tools.includes("codex")) plans.push(planCodex(root, domain));
  return plans.map((p) => guardVersioned(root, p));
}

const SCRIPT = fileURLToPath(import.meta.url);

export function applyCommand(root, opts, changes) {
  const rel = relative(root, SCRIPT);
  const script = rel.startsWith("..") || isAbsolute(rel) ? SCRIPT : rel;
  const args = ["node", JSON.stringify(script), "apply"];
  for (const c of changes) {
    if (c.kind === "domain") args.push("--domain", c.domain);
    if (c.kind === "unix-socket") args.push("--unix-socket", JSON.stringify(c.socket));
    if (c.kind === "origin-https") args.push("--origin-https");
  }
  if (opts.target) args.push("--target", opts.target);
  if (opts.root) args.push("--root", JSON.stringify(opts.root));
  return args.join(" ");
}

function keysFor(changes, tools) {
  const keys = {};
  for (const c of changes) {
    if (c.kind === "domain") {
      if (tools.includes("claude")) keys.claude = KEYS.domain.claude;
      if (tools.includes("cursor")) keys.cursor = KEYS.domain.cursor;
      if (tools.includes("codex")) keys.codex = KEYS.domain.codex;
    }
    if (c.kind === "unix-socket" && tools.includes("claude")) keys.claude = KEYS.socket.claude;
    if (c.kind === "origin-https") keys.origin = KEYS.origin.origin;
  }
  return keys;
}

function publicFiles(plans) {
  return plans.map(({ after, before, path, ...rest }) => rest);
}

function applyOrigin(root, origin) {
  if (!origin.ssh) return { result: "sin cambios", url: origin.url };
  const r = git(root, ["remote", "set-url", "origin", origin.https]);
  return r.status === 0
    ? { result: "cambiado", url: origin.https }
    : {
        result: "fallido",
        url: origin.url,
        error: redactText(r.stderr.split("\n")[0]),
        command: `git remote set-url origin ${origin.https}`,
        note: "Dentro del sandbox .git/config puede estar protegido: lanza el comando en tu terminal.",
      };
}

export function detectReport({ root, tools, opts, changes, origin }) {
  const plans = changes.flatMap((c) => plansFor(root, tools, c));
  const files = publicFiles(plans);
  const notes = [];
  if (changes.some((c) => c.kind === "unix-socket") && !tools.includes("claude")) {
    notes.push("El socket Unix solo se escribe en Claude Code: no hay local de Claude.");
  }
  if (tools.includes("opencode")) {
    notes.push("opencode no tiene sandbox de dominios ni de sockets: no se escribe nada para opencode. Si un comando shell falla por una regla de permiso, revisa permissions en opencode.json.");
  }
  if (changes.some((c) => c.kind === "origin-https") && !origin.ssh) {
    notes.push("origin ya es HTTPS: no se cambia.");
  }
  return {
    root,
    changes,
    keys: keysFor(changes, tools),
    files,
    applyCommand: applyCommand(root, opts, changes),
    origin: { url: origin.url, ssh: origin.ssh, https: origin.https, notes: origin.notes },
    notes,
  };
}

export function applyAll({ root, tools, opts, changes, origin }) {
  const plans = changes.flatMap((c) => plansFor(root, tools, c));
  const writes = plans.filter((p) => p.result === "nuevo" || p.result === "cambiado").map((p) => ({ file: p.file, path: p.path, before: p.before, after: p.after }));
  writeAll(root, writes);
  let originResult = { result: origin.ssh ? "ssh sin cambiar" : "sin cambios", url: origin.url };
  if (changes.some((c) => c.kind === "origin-https") && origin.ssh) originResult = applyOrigin(root, origin);
  return {
    changes,
    keys: keysFor(changes, tools),
    files: plans.map(({ after, diff, before, path, ...rest }) => rest),
    origin: originResult,
    notes: [],
  };
}

export function parseArgs(argv) {
  const opts = { command: argv[0], domain: null, unixSocket: null, originHttps: false, error: null, target: null, root: null };
  const value = (i, flag) => {
    if (i >= argv.length || argv[i].startsWith("--")) throw new SetupSandboxError(`${flag} necesita un valor.\n${USAGE}`, 2);
    return argv[i];
  };
  for (let i = 1; i < argv.length; i++) {
    const a = argv[i];
    if (a === "--domain") opts.domain = value(++i, a);
    else if (a === "--unix-socket") opts.unixSocket = value(++i, a);
    else if (a === "--origin-https") opts.originHttps = true;
    else if (a === "--error") opts.error = value(++i, a);
    else if (a === "--target") opts.target = value(++i, a);
    else if (a === "--root") opts.root = value(++i, a);
    else throw new SetupSandboxError(`Argumento desconocido: ${a}\n${USAGE}`, 2);
  }
  return opts;
}

function resolveRoot(opts) {
  if (opts.root) return resolve(opts.root);
  const r = spawnSync("git", ["rev-parse", "--show-toplevel"], { encoding: "utf8" });
  return r.status === 0 && r.stdout.trim() ? r.stdout.trim() : process.cwd();
}

function normalizeCommand(command) {
  if (command === "diagnose") return "detect";
  if (command === "allow") return "apply";
  return command;
}

export function run(argv) {
  const opts = parseArgs(argv);
  opts.command = normalizeCommand(opts.command);
  if (!["detect", "apply"].includes(opts.command)) throw new SetupSandboxError(USAGE, 2);
  const root = resolveRoot(opts);
  const tools = selectTools(root, opts.target);
  const origin = originState(root);
  const changes = attributeChange({ error: opts.error, domain: opts.domain, unixSocket: opts.unixSocket, originHttps: opts.originHttps, origin });
  if (!changes.length && tools.includes("opencode") && /permission rule|regla de permiso|denied by permission|\bshell\b/i.test(opts.error ?? "")) {
    // opencode no tiene sandbox de dominios: un fallo de permisos se explica, no se escribe nada.
    return JSON.stringify(
      {
        root,
        changes: [],
        keys: [],
        files: [],
        origin: { url: origin.url, ssh: origin.ssh, https: origin.https, notes: origin.notes },
        notes: [
          `El fallo parece una regla de permiso de opencode: «${redactText(String(opts.error).split("\n")[0]).slice(0, 200)}». Revisa «permissions» en opencode.json: gana la última regla que coincide. No se ha escrito nada.`,
        ],
      },
      null,
      2,
    );
  }
  if (!changes.length) {
    throw new SetupSandboxError(
      "No se puede atribuir el fallo a un host, un socket Unix o un origin SSH. No se escribe nada.",
      3,
    );
  }
  const args = { root, tools, opts, changes, origin };
  return JSON.stringify(opts.command === "detect" ? detectReport(args) : applyAll(args), null, 2);
}

if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href === import.meta.url) {
  try {
    console.log(run(process.argv.slice(2)));
  } catch (e) {
    console.error(e.message);
    process.exit(e instanceof SetupSandboxError ? e.code : 1);
  }
}
