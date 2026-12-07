// Plugin OpenCode V2 de la guardia del ciclo (delivery-workflow).
// Usa las mismas reglas que el hook de Claude, Cursor y Codex: importa `decide` de guard.mjs.
// - Con un subagente (sesión hija) en marcha, rechaza las herramientas del orquestador; al segundo intento, interrumpe la sesión.
// - Rechaza las esperas vacías y una issue distinta de la de la sesión.
// - Al pasar el umbral de contexto de la sesión (max(mínimo, primer paso + 50.000)), rechaza la siguiente herramienta del orquestador
//   y pide la compactación de la sesión una vez por cruce; se rearma al bajar del umbral. Los pasos de sesiones hijas no cuentan.
// Un fallo interno deja pasar la llamada y escribe el motivo por stderr.
import { existsSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

export const id = "delivery-workflow.cycle-guard";

type JsonRecord = Record<string, unknown>;
type Decision = { decision: "allow" | "deny" | "stop"; reason: string | null; state: JsonRecord };
type GuardCore = {
  decide: (norm: JsonRecord, state: JsonRecord, opts?: JsonRecord) => Decision;
  emptyState: () => JsonRecord;
  CONTEXT_LIMIT: number;
  contextThreshold: (baseline: number | null, minimum?: number) => number;
  contextLimitFrom: (env: NodeJS.ProcessEnv) => number;
};

type PluginCtx = {
  location?: { directory?: string };
  event?: { subscribe: (opts: { types?: string[]; signal?: AbortSignal }) => AsyncIterable<{ type?: string; data?: JsonRecord; properties?: JsonRecord }> };
  permission?: { hook: (name: "evaluate", cb: (event: JsonRecord) => unknown) => Promise<{ dispose?: () => void }> | { dispose?: () => void } };
  session?: {
    interrupt?: (input: { sessionID: string; resume?: boolean }) => Promise<unknown>;
    compact?: (input: { sessionID: string }) => Promise<unknown>;
  };
};

const GUARD_PATHS = [".agents/skills/cycle-guard/scripts/guard.mjs", ".claude/skills/cycle-guard/scripts/guard.mjs"];

const parentOf = new Map<string, string | null>();
const stateOf = new Map<string, JsonRecord>();
const compacted = new Set<string>();
// Total de tokens del último paso con tokens de cada sesión raíz.
const lastTotalOf = new Map<string, number>();

function props(event: { data?: JsonRecord; properties?: JsonRecord } | JsonRecord): JsonRecord {
  const e = event as { data?: JsonRecord; properties?: JsonRecord };
  return (e.data && typeof e.data === "object" ? e.data : e.properties && typeof e.properties === "object" ? e.properties : (event as JsonRecord)) ?? {};
}

function sessionIdOf(p: JsonRecord): string {
  const session = p.session as JsonRecord | undefined;
  return String(p.sessionID ?? p.sessionId ?? p.session_id ?? session?.id ?? "");
}

function rootOf(sessionID: string): string {
  let current = sessionID;
  for (let i = 0; i < 20; i += 1) {
    const parent = parentOf.get(current);
    if (!parent) return current;
    current = parent;
  }
  return current;
}

function stateFor(core: GuardCore, root: string): JsonRecord {
  let state = stateOf.get(root);
  if (!state) {
    state = core.emptyState();
    stateOf.set(root, state);
  }
  return state;
}

function apply(core: GuardCore, root: string, norm: JsonRecord, contextTokens: number | null = null): Decision {
  const result = core.decide({ tool: "opencode", ...norm }, stateFor(core, root), {
    contextTokens,
    contextLimit: core.contextLimitFrom(process.env),
  });
  stateOf.set(root, result.state);
  return result;
}

async function loadCore(directory: string): Promise<GuardCore | null> {
  for (const rel of GUARD_PATHS) {
    const path = join(directory, rel);
    if (existsSync(path)) return (await import(pathToFileURL(path).href)) as GuardCore;
  }
  return null;
}

function toolInputOf(event: JsonRecord): JsonRecord {
  const input = event.input ?? event.args ?? event.metadata;
  return input && typeof input === "object" ? (input as JsonRecord) : {};
}

export async function setup(ctx: PluginCtx = {}) {
  const directory = ctx.location?.directory || process.cwd();
  let core: GuardCore | null = null;
  try {
    core = await loadCore(directory);
  } catch (e) {
    process.stderr.write(`[cycle-guard] no se pudo cargar guard.mjs: ${(e as Error)?.message ?? e}\n`);
  }
  if (!core) return () => {};
  const limit = core.contextLimitFrom(process.env);
  const disposers: Array<() => void> = [];

  // Árbol de sesiones, subagentes pendientes y contexto.
  if (ctx.event?.subscribe) {
    const controller = new AbortController();
    disposers.push(() => controller.abort());
    void (async () => {
      try {
        for await (const event of ctx.event!.subscribe({
          types: ["session.created", "session.execution.succeeded", "session.execution.failed", "session.execution.interrupted", "session.inbox.enqueued", "session.step.ended"],
          signal: controller.signal,
        })) {
          try {
            const p = props(event);
            const sessionID = sessionIdOf(p);
            if (!sessionID) continue;
            const type = String(event.type ?? "");
            if (type === "session.created") {
              const parent = p.parentID ? String(p.parentID) : null;
              parentOf.set(sessionID, parent);
              if (parent) apply(core!, rootOf(parent), { kind: "subagent_start", agentKey: sessionID, hasSubagentMark: true });
              continue;
            }
            const parent = parentOf.get(sessionID) ?? null;
            if (parent && type.startsWith("session.execution.")) {
              apply(core!, rootOf(parent), { kind: "subagent_stop", agentKey: sessionID, hasSubagentMark: true });
              continue;
            }
            if (!parent && type === "session.inbox.enqueued") {
              apply(core!, sessionID, { kind: "user_prompt" });
              continue;
            }
            if (!parent && type === "session.step.ended") {
              const tokens = p.tokens as { input?: number; cache?: { read?: number; write?: number } } | undefined;
              const total = Number(tokens?.input ?? 0) + Number(tokens?.cache?.read ?? 0) + Number(tokens?.cache?.write ?? 0);
              // Un paso sin tokens no cambia el último total, el punto de partida ni la compactación (CB-01).
              if (!(total > 0)) continue;
              lastTotalOf.set(sessionID, total);
              const state = stateFor(core!, sessionID);
              const baseline = state.contextBaseline;
              if (!(typeof baseline === "number" && baseline > 0)) state.contextBaseline = total;
              const threshold = core!.contextThreshold(state.contextBaseline as number | null, limit);
              if (total > threshold) {
                if (!compacted.has(sessionID) && ctx.session?.compact) {
                  compacted.add(sessionID);
                  await ctx.session.compact({ sessionID });
                }
              } else {
                compacted.delete(sessionID);
              }
            }
          } catch (e) {
            process.stderr.write(`[cycle-guard] fallo interno en un evento, la llamada pasa: ${(e as Error)?.message ?? e}\n`);
          }
        }
      } catch {
        /* abort */
      }
    })();
  }

  // Antes de cada herramienta: la decisión de la guardia.
  if (ctx.permission?.hook) {
    const registration = await ctx.permission.hook("evaluate", async (event: JsonRecord) => {
      try {
        const sessionID = sessionIdOf(event);
        if (!sessionID) return;
        const parent = parentOf.get(sessionID) ?? null;
        if (parent) return; // las herramientas de un subagente pasan
        const toolInput = toolInputOf(event);
        const toolName = String(event.tool ?? event.permission ?? event.type ?? "");
        const command = typeof toolInput.command === "string" ? toolInput.command : typeof event.pattern === "string" ? (event.pattern as string) : null;
        const prompt = typeof toolInput.prompt === "string" ? toolInput.prompt : null;
        const result = apply(
          core!,
          sessionID,
          {
            kind: "pre_tool",
            toolName,
            toolInput,
            command,
            prompt,
            callId: event.callID ? String(event.callID) : null,
          },
          lastTotalOf.get(sessionID) ?? null,
        );
        if (result.decision === "allow") return;
        event.effect = "deny";
        event.message = result.reason;
        if (result.decision === "stop" && ctx.session?.interrupt) await ctx.session.interrupt({ sessionID, resume: false });
      } catch (e) {
        process.stderr.write(`[cycle-guard] fallo interno, la llamada pasa: ${(e as Error)?.message ?? e}\n`);
      }
    });
    if (registration?.dispose) disposers.push(() => registration.dispose!());
  }

  return () => {
    for (const dispose of disposers) dispose();
  };
}

/** Forma compatible con Plugin.define({ id, setup }) de OpenCode V2. */
export default { id, setup };
