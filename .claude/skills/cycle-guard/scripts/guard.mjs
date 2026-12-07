#!/usr/bin/env node
// Guardia del ciclo de delivery-workflow. Un solo fichero, sin imports del paquete:
// APM copia esta carpeta `scripts/` tal cual a `.claude/hooks/…`, `.cursor/hooks/…` y `.codex/hooks/…`.
// La fuente es `.apm/skills/cycle-guard/scripts/guard.mjs`; las copias de `cycle-guard-*/` las genera
// `.github/scripts/sync-cycle-guard.mjs` y un test comprueba que son iguales.
//
// Reglas, en este orden, solo para llamadas del orquestador:
//   1. issue distinta de la de la sesión → rechazo (una sesión = una issue);
//   2. subagente pendiente → rechazo; el segundo intento corta el turno;
//   3. contexto por encima del umbral → rechazo; el umbral es max(mínimo, contexto del primer mensaje del asistente + 50.000);
//   4. espera vacía (`true`, `sleep N`, `echo …`) → rechazo; el segundo intento corta el turno.
// Un fallo interno deja pasar la llamada y escribe un diagnóstico por stderr.
import { existsSync, mkdirSync, openSync, readdirSync, readFileSync, readSync, closeSync, fstatSync, renameSync, unlinkSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

export const TOOLS = ["claude", "cursor", "codex", "opencode"];
export const STATE_DIR = ".cycle-guard/sessions";
export const CONTEXT_LIMIT = 80000;
export const CONTEXT_MARGIN = 50000;
export const PENDING_TTL_MS = 30 * 60 * 1000;
const SEEN_MAX = 50;
const SUBAGENT_LOG_MAX = 200;
const TAIL_BYTES = 64 * 1024;

export const MESSAGES = {
  pending: "Hay un subagente en marcha. Cierra el turno: el aviso llega solo.",
  pendingStop: "Hay un subagente en marcha y ya se rechazó una llamada. El turno se corta: el aviso llega solo.",
  wait: "Esperar con órdenes vacías gasta una llamada al modelo por espera. Cierra el turno: el aviso llega solo.",
  waitStop: "Segunda espera vacía. El turno se corta: el aviso llega solo.",
  issue: (current, next) =>
    `Esta sesión ya lleva la issue #${current}. Una sesión lleva una sola issue: abre un chat nuevo y di «continúa #${next ?? "N"}».`,
  context: (tokens, limit) =>
    `El contexto del orquestador va por ${tokens} tokens (límite ${limit}). Cierra el turno y pide a la persona /compact para seguir en este chat.`,
};

// ── Herramienta ──────────────────────────────────────────────────────────────

export function toolFromPath(path) {
  const match = /[\\/]\.(claude|cursor|codex)[\\/]hooks[\\/]/.exec(String(path ?? ""));
  return match ? match[1] : null;
}

export function parseArgs(argv = []) {
  const out = { tool: null };
  for (let i = 0; i < argv.length; i += 1) {
    if (argv[i] === "--tool") out.tool = argv[++i] ?? null;
  }
  return out;
}

/** `--tool` manda; si no, la carpeta donde APM dejó el hook. */
export function detectTool({ argv = [], scriptPath = "" } = {}) {
  const { tool } = parseArgs(argv);
  if (tool && TOOLS.includes(tool)) return tool;
  return toolFromPath(scriptPath);
}

// ── Lectura del evento ───────────────────────────────────────────────────────

const KIND_BY_EVENT = {
  PreToolUse: "pre_tool",
  preToolUse: "pre_tool",
  beforeShellExecution: "pre_tool",
  beforeMCPExecution: "pre_tool",
  SubagentStart: "subagent_start",
  subagentStart: "subagent_start",
  SubagentStop: "subagent_stop",
  subagentStop: "subagent_stop",
  UserPromptSubmit: "user_prompt",
  beforeSubmitPrompt: "user_prompt",
  SessionStart: "session_start",
  sessionStart: "session_start",
};

function str(value) {
  return value === undefined || value === null ? null : String(value);
}

function commandOf(toolInput, payload) {
  const raw = toolInput?.command ?? toolInput?.cmd ?? payload?.command ?? null;
  if (Array.isArray(raw)) return raw.map(String).join(" ");
  return raw === null || raw === undefined ? null : String(raw);
}

export function normalize(tool, payload = {}) {
  const event = String(payload.hook_event_name ?? payload.event ?? "");
  const toolInput = payload.tool_input && typeof payload.tool_input === "object" ? payload.tool_input : {};
  const base = {
    tool,
    event,
    kind: KIND_BY_EVENT[event] ?? "other",
    callId: str(payload.tool_use_id ?? payload.generation_id ?? payload.tool_call_id),
    toolName: str(payload.tool_name ?? (event === "beforeShellExecution" ? "Shell" : null)),
    toolInput,
    command: commandOf(toolInput, payload),
    transcriptPath: str(payload.transcript_path),
    agentKey: str(payload.agent_id ?? payload.subagent_id),
    prompt: str(payload.prompt ?? payload.task ?? toolInput.prompt),
    cwd: str(payload.cwd ?? (Array.isArray(payload.workspace_roots) ? payload.workspace_roots[0] : null)),
  };

  if (tool === "cursor") {
    const conversation = str(payload.conversation_id);
    return {
      ...base,
      conversation,
      session: str(payload.parent_conversation_id ?? conversation) ?? "cursor-default",
      hasSubagentMark: Boolean(payload.subagent_id || payload.parent_conversation_id),
    };
  }
  return {
    ...base,
    session: str(payload.session_id ?? payload.sessionId) ?? `${tool}-default`,
    hasSubagentMark: Boolean(payload.agent_id),
  };
}

/** Quién hace la llamada: el orquestador, un subagente o no se sabe. Lo que no se sabe pasa. */
export function callerOf(norm, state) {
  if (norm.tool === "claude") return norm.hasSubagentMark ? "subagent" : "orchestrator";
  if (norm.tool === "codex") {
    if (norm.hasSubagentMark) return "subagent";
    if (!state.mainTranscript || !norm.transcriptPath) return "unknown";
    return norm.transcriptPath === state.mainTranscript ? "orchestrator" : "subagent";
  }
  if (norm.tool === "cursor") {
    if (norm.hasSubagentMark) return "subagent";
    if (norm.conversation && (state.subagents ?? []).includes(norm.conversation)) return "subagent";
    if (state.mainConversation && norm.conversation === state.mainConversation) return "orchestrator";
    return "unknown";
  }
  if (norm.tool === "opencode") return norm.hasSubagentMark ? "subagent" : "orchestrator";
  return "unknown";
}

// ── Reglas ───────────────────────────────────────────────────────────────────

const EMPTY_PART = /^(?:true|:|wait|sleep\s+[\d.]+[smhd]?|echo(?:\s.*)?|printf(?:\s.*)?)$/;

/** Una orden que solo espera o imprime: todos sus trozos (`;`, `&&`, `||`, saltos) son vacíos. */
export function isEmptyWait(command) {
  if (typeof command !== "string" || !command.trim()) return false;
  const parts = command
    .split(/;|&&|\|\||\n/)
    .map((part) => part.trim())
    .filter(Boolean);
  return parts.length > 0 && parts.every((part) => EMPTY_PART.test(part));
}

const LAUNCH_TOOLS = new Set(["Agent", "Task", "task", "spawn_agent", "Subagent"]);
const RESULT_TOOLS = { codex: new Set(["wait", "wait_agent"]) };

/** Lanzar un subagente no es esperar: se permite aunque haya otro pendiente. */
export function isLaunch(norm) {
  if (norm.toolName && LAUNCH_TOOLS.has(norm.toolName)) return true;
  return typeof norm.toolInput?.subagent_type === "string";
}

function isResultTool(norm) {
  return Boolean(norm.toolName && RESULT_TOOLS[norm.tool]?.has(norm.toolName));
}

/** El número de issue que nombra la llamada: un encargo `Issue: N` o `issue-spec ORDEN N`. */
export function issueOf(norm) {
  const text = [norm.prompt, norm.command, typeof norm.toolInput === "object" ? JSON.stringify(norm.toolInput) : null]
    .filter(Boolean)
    .join("\n");
  const assignment = /(?:^|\\n|\n)Issue:\s+([1-9][0-9]*)\s*(?:$|\\n|\n)/m.exec(text);
  if (assignment) return assignment[1];
  const spec = /issue-spec(?:\.mjs)?["']?\s+(?:read|status|top-hash|write|tick|close-round|state|comment|rounds|trace|reviews|revision|can-edit)\s+([1-9][0-9]*)\b/.exec(text);
  return spec ? spec[1] : null;
}

/** Crear otra issue: la llamada lanza `manage-issue.sh`. */
export function createsIssue(norm) {
  return /manage-issue\.sh\b/.test(norm.command ?? "");
}

export function emptyState() {
  return { pending: [], strikes: 0, waitStrikes: 0, issue: null, seen: {}, subagents: [], contextBaseline: null };
}

/** El id de un subagente pendiente: el de la herramienta, o el de la llamada, o uno con la hora. */
export function pendingIdOf(norm, now = Date.now()) {
  return norm.agentKey ?? norm.callId ?? `pending-${now}`;
}

function prunePending(state, now) {
  state.pending = (state.pending ?? []).filter((p) => now - Number(p.startedAt ?? 0) < PENDING_TTL_MS);
}

function remember(state, norm, result) {
  if (!norm.callId) return;
  state.seen = state.seen ?? {};
  state.seen[norm.callId] = result;
  const keys = Object.keys(state.seen);
  if (keys.length > SEEN_MAX) for (const key of keys.slice(0, keys.length - SEEN_MAX)) delete state.seen[key];
}

function isPositive(value) {
  return typeof value === "number" && Number.isFinite(value) && value > 0;
}

/**
 * Decide sobre un evento normalizado. Devuelve `{ decision, reason, state }`.
 * `decision` es `allow`, `deny` o `stop` (rechaza y corta el turno).
 */
export function decide(norm, inputState, { now = Date.now(), contextTokens = null, contextLimit = CONTEXT_LIMIT, contextBaseline = null } = {}) {
  const state = { ...emptyState(), ...(inputState ?? {}) };
  state.pending = [...(state.pending ?? [])];
  state.subagents = [...(state.subagents ?? [])];
  state.seen = { ...(state.seen ?? {}) };
  prunePending(state, now);
  const allow = { decision: "allow", reason: null, state };

  switch (norm.kind) {
    case "session_start":
      if (!norm.hasSubagentMark) {
        if (norm.transcriptPath) state.mainTranscript = norm.transcriptPath;
        if (norm.conversation) state.mainConversation = norm.conversation;
      }
      return allow;
    case "user_prompt":
      if (norm.transcriptPath && !state.mainTranscript) state.mainTranscript = norm.transcriptPath;
      if (norm.conversation && !norm.hasSubagentMark) state.mainConversation = norm.conversation;
      state.strikes = 0;
      state.waitStrikes = 0;
      return allow;
    case "subagent_start": {
      const id = pendingIdOf(norm, now);
      state.pending = state.pending.filter((p) => p.id !== id);
      state.pending.push({ id, startedAt: now });
      if (norm.agentKey && !state.subagents.includes(norm.agentKey)) state.subagents.push(norm.agentKey);
      return allow;
    }
    case "subagent_stop": {
      const index = state.pending.findIndex((p) => p.id === norm.agentKey);
      if (index >= 0) state.pending.splice(index, 1);
      else state.pending.shift();
      state.strikes = 0;
      state.waitStrikes = 0;
      return allow;
    }
    case "pre_tool":
      break;
    default:
      return allow;
  }

  const caller = callerOf(norm, state);
  if (caller !== "orchestrator") return allow;
  if (!isPositive(state.contextBaseline) && isPositive(contextBaseline)) state.contextBaseline = contextBaseline;
  if (norm.callId && state.seen[norm.callId]) return { ...state.seen[norm.callId], state };

  const finish = (decision, reason) => {
    const result = { decision, reason };
    remember(state, norm, result);
    return { ...result, state };
  };

  const issue = issueOf(norm);
  if (issue && state.issue && issue !== state.issue) return finish("deny", MESSAGES.issue(state.issue, issue));
  if (createsIssue(norm) && state.issue) return finish("deny", MESSAGES.issue(state.issue, null));

  if (state.pending.length > 0 && !isLaunch(norm) && !isResultTool(norm)) {
    state.strikes = (state.strikes ?? 0) + 1;
    return state.strikes >= 2 ? finish("stop", MESSAGES.pendingStop) : finish("deny", MESSAGES.pending);
  }

  if (typeof contextTokens === "number") {
    const threshold = contextThreshold(state.contextBaseline, contextLimit);
    if (contextTokens > threshold) return finish("deny", MESSAGES.context(contextTokens, threshold));
  }

  if (isEmptyWait(norm.command)) {
    state.waitStrikes = (state.waitStrikes ?? 0) + 1;
    return state.waitStrikes >= 2 ? finish("stop", MESSAGES.waitStop) : finish("deny", MESSAGES.wait);
  }

  if (issue && !state.issue) state.issue = issue;
  return finish("allow", null);
}

// ── Contexto (Claude) ────────────────────────────────────────────────────────

function usageTotal(entry) {
  const usage = entry?.message?.usage ?? entry?.usage;
  if (!usage || typeof usage !== "object") return null;
  const total =
    Number(usage.input_tokens ?? 0) + Number(usage.cache_read_input_tokens ?? 0) + Number(usage.cache_creation_input_tokens ?? 0);
  return Number.isFinite(total) && total > 0 ? total : null;
}

function totalOfLine(line) {
  if (!line.includes('"usage"')) return null;
  try {
    return usageTotal(JSON.parse(line));
  } catch {
    return null;
  }
}

/** Tokens de entrada del último mensaje del asistente, leyendo solo el final del transcript. */
export function lastInputTokens(transcriptPath) {
  if (!transcriptPath || !existsSync(transcriptPath)) return null;
  let fd;
  try {
    fd = openSync(transcriptPath, "r");
    const size = fstatSync(fd).size;
    const length = Math.min(size, TAIL_BYTES);
    const buffer = Buffer.alloc(length);
    readSync(fd, buffer, 0, length, size - length);
    const lines = buffer.toString("utf8").split("\n").reverse();
    for (const line of lines) {
      const total = totalOfLine(line);
      if (total !== null) return total;
    }
    return null;
  } catch {
    return null;
  } finally {
    if (fd !== undefined) closeSync(fd);
  }
}

/** Tokens de entrada del primer mensaje del asistente con tokens: el punto de partida de la sesión. */
export function firstInputTokens(transcriptPath) {
  if (!transcriptPath || !existsSync(transcriptPath)) return null;
  let fd;
  try {
    fd = openSync(transcriptPath, "r");
    const size = fstatSync(fd).size;
    const buffer = Buffer.alloc(TAIL_BYTES);
    let position = 0;
    let rest = Buffer.alloc(0);
    while (position < size) {
      const read = readSync(fd, buffer, 0, TAIL_BYTES, position);
      if (read <= 0) break;
      position += read;
      let chunk = Buffer.concat([rest, buffer.subarray(0, read)]);
      let newline;
      while ((newline = chunk.indexOf(10)) >= 0) {
        const total = totalOfLine(chunk.subarray(0, newline).toString("utf8"));
        if (total !== null) return total;
        chunk = chunk.subarray(newline + 1);
      }
      rest = chunk;
    }
    return totalOfLine(rest.toString("utf8"));
  } catch {
    return null;
  } finally {
    if (fd !== undefined) closeSync(fd);
  }
}

/** Umbral de contexto: el mínimo, o el punto de partida + el margen si eso es más. */
export function contextThreshold(baseline, minimum = CONTEXT_LIMIT) {
  return isPositive(baseline) ? Math.max(minimum, baseline + CONTEXT_MARGIN) : minimum;
}

export function contextLimitFrom(env = process.env) {
  const value = Number(env.CYCLE_GUARD_CONTEXT_LIMIT);
  return Number.isFinite(value) && value > 0 ? value : CONTEXT_LIMIT;
}

// ── Estado ───────────────────────────────────────────────────────────────────

function safeId(id) {
  return String(id || "default").replace(/[^A-Za-z0-9._-]+/g, "_").slice(0, 120);
}

export function statePath(root, session) {
  return join(root, STATE_DIR, `${safeId(session)}.json`);
}

export function loadState(root, session) {
  const path = statePath(root, session);
  if (!existsSync(path)) return emptyState();
  try {
    return { ...emptyState(), ...JSON.parse(readFileSync(path, "utf8")) };
  } catch {
    return emptyState();
  }
}

function ensureStateDir(root) {
  mkdirSync(join(root, STATE_DIR), { recursive: true });
  const ignore = join(root, ".cycle-guard", ".gitignore");
  if (!existsSync(ignore)) writeFileSync(ignore, "*\n");
}

export function saveState(root, session, state) {
  ensureStateDir(root);
  const path = statePath(root, session);
  const tmp = `${path}.${process.pid}.tmp`;
  writeFileSync(tmp, `${JSON.stringify({ ...state, updatedAt: Date.now() })}\n`);
  renameSync(tmp, path);
}

// ── Subagentes pendientes: un fichero por subagente (#271) ───────────────────
// Solo SubagentStart crea su fichero y SubagentStop lo borra. Las llamadas del orquestador
// solo leen la carpeta, así que una copia antigua del estado compartido no puede volver a meter un pendiente.

export const SUBAGENT_RESULT = {
  created: "creado",
  retired: "retirado",
  oldest: "sin coincidencia: retirado el más antiguo",
  none: "sin coincidencia: no había pendientes",
};

export function pendingDirOf(root, session) {
  return join(root, STATE_DIR, `${safeId(session)}.pending`);
}

export function subagentLogOf(root, session) {
  return join(root, STATE_DIR, `${safeId(session)}.subagents.log`);
}

function removeFile(path) {
  try {
    unlinkSync(path);
  } catch {
    /* ya no está */
  }
}

/** Los pendientes de la sesión, del más antiguo al más nuevo. Caducados y no legibles se borran. */
export function listPending(root, session, now = Date.now()) {
  const dir = pendingDirOf(root, session);
  if (!existsSync(dir)) return [];
  const out = [];
  for (const name of readdirSync(dir)) {
    if (!name.endsWith(".json")) continue;
    const file = join(dir, name);
    let entry;
    try {
      entry = JSON.parse(readFileSync(file, "utf8"));
      if (typeof entry?.id !== "string" || !Number.isFinite(Number(entry.startedAt))) throw new Error("formato desconocido");
    } catch (e) {
      process.stderr.write(`[cycle-guard] pendiente ilegible, se ignora y se borra: ${name}: ${e?.message ?? e}\n`);
      removeFile(file);
      continue;
    }
    const startedAt = Number(entry.startedAt);
    if (now - startedAt >= PENDING_TTL_MS) {
      removeFile(file);
      continue;
    }
    out.push({ id: entry.id, startedAt, file });
  }
  return out.sort((a, b) => a.startedAt - b.startedAt);
}

export function writePending(root, session, id, now = Date.now()) {
  ensureStateDir(root);
  const dir = pendingDirOf(root, session);
  mkdirSync(dir, { recursive: true });
  const path = join(dir, `${safeId(id)}.json`);
  const tmp = `${path}.${process.pid}.tmp`;
  writeFileSync(tmp, `${JSON.stringify({ id, startedAt: now })}\n`);
  renameSync(tmp, path);
}

/** Retira el pendiente del id dado; si no hay ninguno con ese id, el más antiguo. Devuelve el resultado del registro. */
export function removePending(root, session, agentKey, now = Date.now()) {
  const pending = listPending(root, session, now);
  if (pending.length === 0) return SUBAGENT_RESULT.none;
  const match = agentKey ? pending.find((p) => p.id === agentKey) : null;
  if (match) {
    removeFile(match.file);
    return SUBAGENT_RESULT.retired;
  }
  removeFile(pending[0].file);
  return SUBAGENT_RESULT.oldest;
}

/** Añade una línea al registro de la sesión y conserva solo las últimas `SUBAGENT_LOG_MAX`. */
export function recordSubagent(root, session, entry, now = Date.now()) {
  ensureStateDir(root);
  const path = subagentLogOf(root, session);
  const previous = existsSync(path) ? readFileSync(path, "utf8").split("\n").filter(Boolean) : [];
  const lines = [...previous, JSON.stringify({ at: new Date(now).toISOString(), ...entry })].slice(-SUBAGENT_LOG_MAX);
  const tmp = `${path}.${process.pid}.tmp`;
  writeFileSync(tmp, `${lines.join("\n")}\n`);
  renameSync(tmp, path);
}

// ── Salida por herramienta ───────────────────────────────────────────────────

export function formatOutput(tool, norm, { decision, reason }) {
  const blocked = decision === "deny" || decision === "stop";
  if (tool === "cursor") {
    if (norm.kind === "pre_tool") {
      return blocked ? { permission: "deny", user_message: reason, agent_message: reason } : { permission: "allow" };
    }
    if (norm.kind === "subagent_start") return { permission: "allow" };
    if (norm.kind === "user_prompt") return { continue: true };
    return {};
  }
  if (norm.kind !== "pre_tool" || !blocked) return {};
  const deny = { hookSpecificOutput: { hookEventName: "PreToolUse", permissionDecision: "deny", permissionDecisionReason: reason } };
  // Codex marca como fallido un PreToolUse con `continue` y deja pasar la llamada: ahí solo se rechaza.
  if (tool === "claude" && decision === "stop") return { ...deny, continue: false, stopReason: reason };
  return deny;
}

// ── Ejecución como hook ──────────────────────────────────────────────────────

function projectRoot(norm, env) {
  return env.CLAUDE_PROJECT_DIR || env.CURSOR_PROJECT_DIR || norm.cwd || process.cwd();
}

/** Si el rechazo es por subagente en marcha, nombra el pendiente más antiguo, su hora y la ruta del estado (RF-07). */
function withPendingDetail(result, pending, root, session) {
  const blocked = result.decision === "deny" || result.decision === "stop";
  const base = result.reason === MESSAGES.pending || result.reason === MESSAGES.pendingStop;
  if (!blocked || !base || pending.length === 0) return result;
  const oldest = pending[0];
  const detail = ` Subagente pendiente: ${oldest.id}, arrancó ${new Date(oldest.startedAt).toISOString()}. Estado: ${statePath(root, session)}.`;
  return { ...result, reason: `${result.reason}${detail}` };
}

/** Procesa un payload ya leído. Devuelve el objeto que va por stdout. */
export function runHook(payload, { tool, env = process.env, now = Date.now(), root: rootOverride } = {}) {
  // Cursor importa los hooks de `.claude/`: la copia de Claude calla dentro de Cursor.
  if (tool === "claude" && env.CURSOR_VERSION) return { output: {}, decision: "allow", skipped: "cursor" };
  const norm = normalize(tool, payload);
  const root = rootOverride ?? projectRoot(norm, env);
  const session = norm.session;
  const state = loadState(root, session);
  // Los pendientes vienen de su carpeta, no del estado compartido: así una copia antigua no los reintroduce.
  const pending = listPending(root, session, now);
  state.pending = pending;
  const isOrchestratorCall = norm.kind === "pre_tool" && callerOf(norm, state) === "orchestrator";
  const forClaude = tool === "claude" && isOrchestratorCall;
  const contextTokens = forClaude ? lastInputTokens(norm.transcriptPath) : null;
  const contextBaseline = forClaude ? (isPositive(state.contextBaseline) ? state.contextBaseline : firstInputTokens(norm.transcriptPath)) : null;
  const result = decide(norm, state, { now, contextTokens, contextLimit: contextLimitFrom(env), contextBaseline });
  if (norm.kind === "subagent_start") {
    const id = pendingIdOf(norm, now);
    writePending(root, session, id, now);
    recordSubagent(root, session, { event: norm.event, id, result: SUBAGENT_RESULT.created }, now);
  } else if (norm.kind === "subagent_stop") {
    const outcome = removePending(root, session, norm.agentKey, now);
    recordSubagent(root, session, { event: norm.event, id: norm.agentKey, result: outcome }, now);
  }
  const shared = { ...result.state };
  delete shared.pending;
  saveState(root, session, shared);
  const final = withPendingDetail(result, pending, root, session);
  return { output: formatOutput(tool, norm, final), decision: final.decision, reason: final.reason };
}

async function readStdin() {
  const chunks = [];
  for await (const chunk of process.stdin) chunks.push(chunk);
  return Buffer.concat(chunks).toString("utf8");
}

function fallbackOutput(tool) {
  return tool === "cursor" ? { permission: "allow" } : {};
}

export async function main({ argv = process.argv.slice(2), scriptPath = process.argv[1] ?? "", env = process.env } = {}) {
  const tool = detectTool({ argv, scriptPath });
  let output = fallbackOutput(tool);
  try {
    if (!tool) throw new Error("no se sabe la herramienta: pasa --tool");
    const raw = await readStdin();
    const payload = raw.trim() ? JSON.parse(raw) : {};
    output = runHook(payload, { tool, env }).output;
  } catch (e) {
    process.stderr.write(`[cycle-guard] fallo interno, la llamada pasa: ${e?.message ?? e}\n`);
  }
  process.stdout.write(`${JSON.stringify(output)}\n`);
}

function isMain() {
  if (!process.argv[1]) return false;
  try {
    return pathToFileURL(resolve(process.argv[1])).href === import.meta.url;
  } catch {
    return false;
  }
}

if (isMain()) {
  main({ scriptPath: fileURLToPath(import.meta.url) }).finally(() => process.exit(0));
}
