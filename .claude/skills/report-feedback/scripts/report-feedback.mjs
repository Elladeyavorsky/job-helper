#!/usr/bin/env node
// report-feedback: lee Langfuse local, borrador estructurado, dedupe y URL issues/new.
import { execFile as execFileCb } from "node:child_process";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { promisify } from "node:util";
import { langfuseConfig, readEnvText } from "../../setup-langfuse/scripts/telemetry/env.mjs";
import { maskSecrets } from "../../setup-langfuse/scripts/telemetry/mask.mjs";
import { resolvePackageVersion } from "../../setup-langfuse/scripts/telemetry/version.mjs";

const execFile = promisify(execFileCb);
const here = dirname(fileURLToPath(import.meta.url));

export class ReportFeedbackError extends Error {
  constructor(message, code = 1) {
    super(message);
    this.code = code;
  }
}

export const FEEDBACK_REPO = "venturars/delivery-workflow";
export const FEEDBACK_LABEL = "feedback";
export const FEEDBACK_LABEL_COLOR = "5319e7";
export const FEEDBACK_LABEL_DESCRIPTION = "Feedback del paquete desde Langfuse local";
export const MAX_URL_BYTES = 8000;
export const NEW_ISSUE_BASE = `https://github.com/${FEEDBACK_REPO}/issues/new`;
export const HEALTH_PATH = "/api/public/health";
// Langfuse v4 events_only: no legacy `/api/public/traces`.
export const TRACES_PATH = "/api/public/v2/observations";
export const LEGACY_TRACES_PATH = "/api/public/traces";
export const OBSERVATION_FIELDS = "core,basic,time,io,metadata,model,usage,metrics,trace_context";
export const DEFAULT_TRACE_LIMIT = 20;

export const USAGE = [
  "Uso: report-feedback.mjs <draft|ensure-label> [opciones]",
  "  draft         Lee Langfuse local, genera borrador enmascarado, busca issues parecidas y abre issues/new.",
  "  ensure-label  Crea la etiqueta feedback en el repositorio destino si falta.",
  "Opciones draft: --root RUTA  --trace-id ID  --expected TEXTO  --happened TEXTO  --title TEXTO  --limit N  --no-open",
  "Opciones ensure-label: --repo OWNER/NAME  --root RUTA",
].join("\n");

function basicAuth(publicKey, secretKey) {
  return `Basic ${Buffer.from(`${publicKey}:${secretKey}`, "utf8").toString("base64")}`;
}

export function parseArgs(argv) {
  const [command, ...rest] = argv;
  const opts = {
    command,
    root: null,
    traceId: null,
    expected: null,
    happened: null,
    title: null,
    limit: DEFAULT_TRACE_LIMIT,
    noOpen: false,
    repo: FEEDBACK_REPO,
  };
  for (let i = 0; i < rest.length; i++) {
    const a = rest[i];
    if (a === "--root") {
      const value = rest[++i];
      if (value === undefined || value === "" || value.startsWith("--")) {
        throw new ReportFeedbackError("--root necesita una ruta.", 2);
      }
      opts.root = value;
    } else if (a === "--trace-id") {
      const value = rest[++i];
      if (value === undefined || value === "" || value.startsWith("--")) {
        throw new ReportFeedbackError("--trace-id necesita un id.", 2);
      }
      opts.traceId = value;
    } else if (a === "--expected") {
      const value = rest[++i];
      if (value === undefined || value.startsWith("--")) {
        throw new ReportFeedbackError("--expected necesita un texto.", 2);
      }
      opts.expected = value;
    } else if (a === "--happened") {
      const value = rest[++i];
      if (value === undefined || value.startsWith("--")) {
        throw new ReportFeedbackError("--happened necesita un texto.", 2);
      }
      opts.happened = value;
    } else if (a === "--title") {
      const value = rest[++i];
      if (value === undefined || value === "" || value.startsWith("--")) {
        throw new ReportFeedbackError("--title necesita un texto.", 2);
      }
      opts.title = value;
    } else if (a === "--limit") {
      const value = rest[++i];
      const n = Number(value);
      if (!Number.isInteger(n) || n < 1) {
        throw new ReportFeedbackError("--limit debe ser un entero ≥ 1.", 2);
      }
      opts.limit = n;
    } else if (a === "--repo") {
      const value = rest[++i];
      if (value === undefined || value === "" || value.startsWith("--")) {
        throw new ReportFeedbackError("--repo necesita OWNER/NAME.", 2);
      }
      opts.repo = value;
    } else if (a === "--no-open") opts.noOpen = true;
    else throw new ReportFeedbackError(`Argumento desconocido: ${a}\n${USAGE}`, 2);
  }
  return opts;
}

async function resolveRoot(opts, exec = defaultExec) {
  if (opts.root) return resolve(opts.root);
  const r = await exec("git", ["rev-parse", "--show-toplevel"]);
  return r.ok && r.out ? resolve(r.out) : process.cwd();
}

async function defaultExec(cmd, args, opts = {}) {
  try {
    const { stdout, stderr } = await execFile(cmd, args, {
      timeout: opts.timeout ?? 20000,
      windowsHide: true,
      cwd: opts.cwd,
      env: opts.env ? { ...process.env, ...opts.env } : process.env,
      maxBuffer: 8 * 1024 * 1024,
    });
    return { ok: true, out: String(stdout ?? "").trim(), stderr: String(stderr ?? "").trim() };
  } catch (e) {
    return {
      ok: false,
      out: String(e.stderr ?? e.stdout ?? e.message ?? "").trim(),
      missing: e.code === "ENOENT",
      code: e.code,
    };
  }
}

async function defaultOpenBrowser(url, exec = defaultExec) {
  if (process.platform === "darwin") return exec("open", [url]);
  if (process.platform === "win32") return exec("cmd", ["/c", "start", "", url]);
  return exec("xdg-open", [url]);
}

/**
 * GET autenticado a Langfuse local.
 */
export async function langfuseFetch(path, { host, publicKey, secretKey, fetchImpl = globalThis.fetch, query } = {}) {
  if (!host) throw new ReportFeedbackError("Falta LANGFUSE_HOST.", 1);
  if (!publicKey || !secretKey) {
    throw new ReportFeedbackError("Faltan LANGFUSE_PUBLIC_KEY o LANGFUSE_SECRET_KEY.", 1);
  }
  const base = host.replace(/\/$/, "");
  const url = new URL(`${base}${path.startsWith("/") ? path : `/${path}`}`);
  if (query) {
    for (const [k, v] of Object.entries(query)) {
      if (v == null || v === "") continue;
      url.searchParams.set(k, String(v));
    }
  }
  let res;
  try {
    res = await fetchImpl(url.toString(), {
      method: "GET",
      headers: {
        Authorization: basicAuth(publicKey, secretKey),
        Accept: "application/json",
      },
    });
  } catch (e) {
    throw new ReportFeedbackError(
      `Langfuse no responde en ${base}. Arranca el monitoreo con setup-langfuse apply o comprueba LANGFUSE_HOST. (${e.message})`,
      1,
    );
  }
  const text = await res.text();
  let body = null;
  try {
    body = text ? JSON.parse(text) : null;
  } catch {
    body = text;
  }
  return { ok: res.ok, status: res.status, body, url: url.toString() };
}

/**
 * CB-07: falla claro si Langfuse no está arriba. No inventa borrador.
 */
export async function assertLangfuseUp(config, { fetchImpl = globalThis.fetch } = {}) {
  const health = await langfuseFetch(HEALTH_PATH, { ...config, fetchImpl });
  if (health.ok) return { endpoint: "health", status: health.status };
  // Algunas instalaciones viejas no exponen health; prueba listado vacío.
  const traces = await langfuseFetch(TRACES_PATH, {
    ...config,
    fetchImpl,
    query: { limit: 1, fields: OBSERVATION_FIELDS },
  });
  if (traces.ok) return { endpoint: "observations", status: traces.status };
  // Langfuse v3 no tiene v2 observations; compatibilidad con instancias antiguas.
  const legacy = await langfuseFetch(LEGACY_TRACES_PATH, { ...config, fetchImpl, query: { limit: 1, page: 1 } });
  if (legacy.ok) return { endpoint: "traces", status: legacy.status };
  throw new ReportFeedbackError(
    `Langfuse no está arriba o rechaza la API (HTTP ${health.status}/${traces.status}). No se inventa el borrador. Arranca con setup-langfuse apply y revisa LANGFUSE_*.`,
    1,
  );
}

function metaOf(trace) {
  const m = trace?.metadata && typeof trace.metadata === "object" ? trace.metadata : {};
  const obs = Array.isArray(trace?.observations) ? trace.observations : [];
  const first = obs[0] ?? {};
  const firstMeta = first.metadata && typeof first.metadata === "object" ? first.metadata : {};
  const pick = (...keys) => {
    for (const k of keys) {
      if (m[k] != null && m[k] !== "") return m[k];
      if (firstMeta[k] != null && firstMeta[k] !== "") return firstMeta[k];
      if (trace?.[k] != null && trace[k] !== "") return trace[k];
    }
    return null;
  };
  const model =
    pick("model", "models") ??
    first.model ??
    first.modelParameters?.model ??
    null;
  return {
    packageVersion: pick("packageVersion", "version"),
    tool: pick("tool"),
    issue: pick("issue"),
    roundOrClose: pick("roundOrClose"),
    task: pick("task"),
    subagent: pick("subagent"),
    model: Array.isArray(model) ? model[0] ?? null : model,
    huella: pick("huella"),
    traceId: trace?.id ?? trace?.traceId ?? null,
    name: trace?.name ?? trace?.traceName ?? null,
  };
}

export function tracesFromObservations(observations) {
  const byTrace = new Map();
  for (const obs of Array.isArray(observations) ? observations : []) {
    const traceId = obs?.traceId ?? obs?.id ?? null;
    if (!traceId) continue;
    if (Array.isArray(obs.observations)) {
      byTrace.set(traceId, { id: traceId, traceId, name: obs.name ?? null, traceName: obs.traceName ?? obs.name ?? null, timestamp: obs.timestamp ?? obs.startTime ?? null, metadata: obs.metadata ?? {}, observations: obs.observations, input: obs.input ?? null, output: obs.output ?? null, ...obs, id: traceId, traceId });
      continue;
    }
    if (!byTrace.has(traceId)) {
      byTrace.set(traceId, {
        id: traceId,
        traceId,
        name: obs?.traceName ?? obs?.name ?? null,
        traceName: obs?.traceName ?? obs?.name ?? null,
        timestamp: obs?.startTime ?? null,
        metadata: obs?.metadata ?? {},
        observations: [],
        input: null,
        output: null,
      });
    }
    const trace = byTrace.get(traceId);
    trace.observations.push(obs);
    if (obs?.isRootObservation || !trace.input) trace.input = obs?.input ?? trace.input;
    if (obs?.isRootObservation || !trace.output) trace.output = obs?.output ?? trace.output;
    if (obs?.isRootObservation) {
      trace.input = obs.input ?? trace.input;
      trace.output = obs.output ?? trace.output;
      trace.metadata = { ...trace.metadata, ...(obs.metadata ?? {}) };
      trace.name = obs.traceName ?? obs.name ?? trace.name;
    }
  }
  return [...byTrace.values()].sort((a, b) => String(b.timestamp ?? "").localeCompare(String(a.timestamp ?? "")));
}

/**
 * Elige la traza: por id, o la más reciente de la lista.
 */
export function selectTrace(traces, traceId = null) {
  const list = Array.isArray(traces) ? traces : [];
  if (traceId) {
    const found = list.find((t) => t?.id === traceId || t?.traceId === traceId);
    if (!found) throw new ReportFeedbackError(`No hay traza con id ${traceId} en Langfuse local.`, 1);
    return found;
  }
  if (list.length === 0) {
    throw new ReportFeedbackError(
      "Langfuse responde pero no hay trazas. Ejecuta un ciclo con LANGFUSE_HOST activo antes de report-feedback.",
      1,
    );
  }
  return list[0];
}

export function buildDraftFields({
  expected,
  happened,
  meta,
  packageVersionFallback = null,
}) {
  return {
    expected: expected ?? "",
    happened: happened ?? "",
    subagent: meta.subagent ?? "",
    roundOrClose: meta.roundOrClose ?? "",
    packageVersion: meta.packageVersion ?? packageVersionFallback ?? "",
    tool: meta.tool ?? "",
    model: meta.model ?? "",
    issue: meta.issue ?? "",
    task: meta.task ?? "",
    huella: meta.huella ?? "",
    traceId: meta.traceId ?? "",
    traceName: meta.name ?? "",
  };
}

export function formatDraftMarkdown(fields) {
  const line = (label, value) => `- **${label}:** ${value || "(sin dato en la traza)"}`;
  return [
    "## Qué se esperaba",
    "",
    fields.expected || "> **Hueco:** describe qué se esperaba.",
    "",
    "## Qué pasó",
    "",
    fields.happened || "> **Hueco:** describe qué pasó.",
    "",
    "## Contexto del ciclo",
    "",
    line("Subagente", fields.subagent),
    line("Ronda", fields.roundOrClose),
    line("Versión del paquete", fields.packageVersion),
    line("Herramienta", fields.tool),
    line("Modelo", fields.model),
    line("Issue de origen", fields.issue),
    line("Task", fields.task),
    line("Huella", fields.huella),
    line("Traza Langfuse", fields.traceId),
    "",
    "## Notas",
    "",
    "Borrador generado por `report-feedback` desde Langfuse local. Sin transcripción completa del chat.",
    "",
  ].join("\n");
}

export function defaultTitle(fields) {
  const bits = ["Report"];
  if (fields.tool) bits.push(fields.tool);
  if (fields.subagent) bits.push(fields.subagent);
  if (fields.task) bits.push(fields.task);
  const title = bits.join(" ");
  return title.length > 72 ? `${title.slice(0, 69)}...` : title;
}

/**
 * Acorta el body hasta que title+body+labels quepan en MAX_URL_BYTES.
 * @returns {{ url: string, truncated: boolean, bytes: number }}
 */
export function buildIssuesNewUrl({ title, body, labels = [FEEDBACK_LABEL], maxBytes = MAX_URL_BYTES } = {}) {
  const encode = (t, b) => {
    const params = new URLSearchParams();
    params.set("title", t);
    params.set("body", b);
    if (labels?.length) params.set("labels", labels.join(","));
    return `${NEW_ISSUE_BASE}?${params.toString()}`;
  };

  let draftBody = body;
  let url = encode(title, draftBody);
  let truncated = false;
  const notice =
    "\n\n> **Aviso:** borrador acortado porque el cuerpo superaba el límite práctico de la URL (~8KB). Completa el resto en el formulario.\n";

  while (Buffer.byteLength(url, "utf8") > maxBytes && draftBody.length > 80) {
    truncated = true;
    const cut = Math.floor(draftBody.length * 0.75);
    draftBody = `${draftBody.slice(0, cut).trimEnd()}${notice}`;
    url = encode(title, draftBody);
  }

  if (Buffer.byteLength(url, "utf8") > maxBytes) {
    truncated = true;
    draftBody = `## Qué pasó\n\n(Resumen omitido: URL demasiado larga.)${notice}`;
    url = encode(title, draftBody);
  }

  return { url, truncated, bytes: Buffer.byteLength(url, "utf8"), body: draftBody };
}

function tokenize(text) {
  return String(text ?? "")
    .toLowerCase()
    .split(/[^a-z0-9áéíóúñü._-]+/i)
    .filter((t) => t.length >= 3);
}

/**
 * Puntuación simple por solapamiento de tokens (versión, subagente, síntoma).
 */
export function scoreSimilarIssue(issue, signals) {
  const hay = tokenize(`${issue.title ?? ""}\n${issue.body ?? ""}`);
  if (hay.length === 0) return 0;
  const set = new Set(hay);
  let hits = 0;
  for (const s of signals) {
    if (!s) continue;
    for (const tok of tokenize(s)) {
      if (set.has(tok)) hits += 1;
    }
  }
  return hits;
}

export function findSimilarIssues(issues, fields, { minScore = 2, limit = 5 } = {}) {
  const signals = [
    fields.packageVersion,
    fields.subagent,
    fields.tool,
    fields.task,
    fields.model,
    fields.happened,
    fields.expected,
  ].filter(Boolean);
  return (issues ?? [])
    .map((issue) => ({
      number: issue.number,
      title: issue.title,
      url: issue.url ?? `https://github.com/${FEEDBACK_REPO}/issues/${issue.number}`,
      score: scoreSimilarIssue(issue, signals),
    }))
    .filter((x) => x.score >= minScore)
    .sort((a, b) => b.score - a.score)
    .slice(0, limit);
}

export async function listOpenFeedbackIssues({
  repo = FEEDBACK_REPO,
  exec = defaultExec,
  label = FEEDBACK_LABEL,
} = {}) {
  const r = await exec(
    "gh",
    [
      "issue",
      "list",
      "--repo",
      repo,
      "--label",
      label,
      "--state",
      "open",
      "--limit",
      "30",
      "--json",
      "number,title,body,url",
    ],
    { timeout: 30000 },
  );
  if (!r.ok) {
    return { ok: false, issues: [], error: r.out || "gh issue list falló" };
  }
  try {
    return { ok: true, issues: JSON.parse(r.out || "[]"), error: null };
  } catch {
    return { ok: false, issues: [], error: "Respuesta de gh no es JSON válido." };
  }
}

export async function ensureFeedbackLabel({
  repo = FEEDBACK_REPO,
  exec = defaultExec,
} = {}) {
  const listed = await exec(
    "gh",
    ["label", "list", "--repo", repo, "--search", FEEDBACK_LABEL, "--limit", "100", "--json", "name"],
    { timeout: 20000 },
  );
  if (!listed.ok) {
    throw new ReportFeedbackError(
      `No se pudo listar etiquetas en ${repo}: ${listed.out || "error de gh"}`,
      listed.missing ? 3 : 1,
    );
  }
  let names = [];
  try {
    names = JSON.parse(listed.out || "[]").map((x) => x.name);
  } catch {
    throw new ReportFeedbackError("gh label list no devolvió JSON válido.", 1);
  }
  if (names.some((n) => String(n).toLowerCase() === FEEDBACK_LABEL)) {
    return { result: "exists", label: FEEDBACK_LABEL, repo };
  }
  const created = await exec(
    "gh",
    [
      "label",
      "create",
      FEEDBACK_LABEL,
      "--repo",
      repo,
      "--color",
      FEEDBACK_LABEL_COLOR,
      "--description",
      FEEDBACK_LABEL_DESCRIPTION,
    ],
    { timeout: 20000 },
  );
  if (!created.ok) {
    throw new ReportFeedbackError(
      `Etiqueta ${FEEDBACK_LABEL}: no se pudo crear en ${repo}. ${created.out}`,
      2,
    );
  }
  return { result: "created", label: FEEDBACK_LABEL, repo };
}

export async function draftFeedback(opts, deps = {}) {
  const exec = deps.exec ?? defaultExec;
  const fetchImpl = deps.fetchImpl ?? globalThis.fetch;
  const openBrowser = deps.openBrowser ?? ((url) => defaultOpenBrowser(url, exec));

  const root = await resolveRoot(opts, exec);
  const config = deps.config ?? langfuseConfig(root);
  if (!config.enabled || !config.host) {
    throw new ReportFeedbackError(
      "Falta LANGFUSE_HOST en el .env. Sin Langfuse local no hay camino de feedback (activa setup-langfuse apply).",
      1,
    );
  }
  if (!config.publicKey || !config.secretKey) {
    throw new ReportFeedbackError("Faltan LANGFUSE_PUBLIC_KEY o LANGFUSE_SECRET_KEY en el .env.", 1);
  }

  const up = await assertLangfuseUp(config, { fetchImpl });

  let trace;
  if (opts.traceId) {
    const one = await langfuseFetch(TRACES_PATH, {
      ...config,
      fetchImpl,
      query: { traceId: opts.traceId, fields: OBSERVATION_FIELDS, limit: 1000 },
    });
    let data = Array.isArray(one.body?.data) ? one.body.data : Array.isArray(one.body) ? one.body : [];
    if (!one.ok || data.length === 0) {
      const legacy = await langfuseFetch(`${LEGACY_TRACES_PATH}/${encodeURIComponent(opts.traceId)}`, { ...config, fetchImpl });
      if (legacy.ok && legacy.body) data = [legacy.body];
    }
    if (!one.ok && data.length === 0) throw new ReportFeedbackError(`No se pudo leer la traza ${opts.traceId} (HTTP ${one.status}).`, 1);
    trace = selectTrace(tracesFromObservations(data), opts.traceId);
  } else {
    const listed = await langfuseFetch(TRACES_PATH, {
      ...config,
      fetchImpl,
      query: { limit: Math.max(opts.limit * 20, 100), fields: OBSERVATION_FIELDS },
    });
    let data = listed.ok ? (Array.isArray(listed.body?.data) ? listed.body.data : Array.isArray(listed.body) ? listed.body : []) : [];
    if (!listed.ok || data.length === 0) {
      const legacy = await langfuseFetch(LEGACY_TRACES_PATH, { ...config, fetchImpl, query: { limit: opts.limit, page: 1 } });
      if (legacy.ok) data = Array.isArray(legacy.body?.data) ? legacy.body.data : Array.isArray(legacy.body) ? legacy.body : [];
    }
    if (!listed.ok && data.length === 0) throw new ReportFeedbackError(`Langfuse rechazó el listado de trazas (HTTP ${listed.status}). No se inventa el borrador.`, 1);
    trace = selectTrace(tracesFromObservations(data).slice(0, opts.limit), null);
  }

  const meta = metaOf(trace);
  const fields = buildDraftFields({
    expected: opts.expected,
    happened: opts.happened,
    meta,
    packageVersionFallback: resolvePackageVersion(root),
  });

  const envText = deps.envText ?? readEnvText(root);
  const maskedFields = maskSecrets(fields, envText);
  const body = maskSecrets(formatDraftMarkdown(maskedFields), envText);
  const title = maskSecrets(opts.title || defaultTitle(maskedFields), envText);

  const similarLookup = await listOpenFeedbackIssues({
    repo: FEEDBACK_REPO,
    exec,
  });
  const similar = similarLookup.ok
    ? findSimilarIssues(similarLookup.issues, maskedFields)
    : [];

  const built = buildIssuesNewUrl({ title, body });

  let opened = false;
  if (!opts.noOpen) {
    const r = await openBrowser(built.url);
    opened = Boolean(r?.ok !== false);
  }

  return {
    langfuse: { host: config.host, probe: up },
    draft: {
      title,
      body: built.body,
      fields: maskedFields,
    },
    similarIssues: similar,
    similarLookupOk: similarLookup.ok,
    similarLookupError: similarLookup.error,
    url: built.url,
    urlBytes: built.bytes,
    truncated: built.truncated,
    opened,
    notes: [
      ...(built.truncated
        ? ["El cuerpo se acortó para caber en el límite práctico de la URL (~8KB)."]
        : []),
      ...(similar.length
        ? ["Hay issues abiertas parecidas con etiqueta feedback: ofrece reutilizar o comentar antes de crear otra."]
        : ["No hay issues abiertas parecidas con etiqueta feedback."]),
      ...(!similarLookup.ok
        ? [`No se pudo buscar issues parecidas: ${similarLookup.error}`]
        : []),
    ],
  };
}

export async function run(argv, deps = {}) {
  const opts = parseArgs(argv);
  if (!["draft", "ensure-label"].includes(opts.command)) {
    throw new ReportFeedbackError(USAGE, 2);
  }
  if (opts.command === "ensure-label") {
    return JSON.stringify(await ensureFeedbackLabel({ repo: opts.repo, exec: deps.exec }), null, 2);
  }
  return JSON.stringify(await draftFeedback(opts, deps), null, 2);
}

if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href === import.meta.url) {
  run(process.argv.slice(2))
    .then((out) => console.log(out))
    .catch((e) => {
      console.error(e.message);
      process.exit(e instanceof ReportFeedbackError ? e.code : 1);
    });
}
