// Emisión OTLP/HTTP JSON hacia Langfuse local ({HOST}/api/public/otel/v1/traces).
// Spans completos e inmutables. No se reenvían `raw`, `promptText` sin mapear ni secretos.

import { randomBytes } from "node:crypto";

import { maskSecrets } from "./mask.mjs";

export const DEFAULT_TIMEOUT_MS = 2000;
export const LANGFUSE_INGESTION_VERSION = "4";

function hexId(bytes) {
  return randomBytes(bytes).toString("hex");
}

function nowNano() {
  return BigInt(Date.now()) * 1_000_000n;
}

function finiteNumber(value) {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function nanoString(value) {
  if (value == null) return null;
  if (typeof value === "bigint") return value.toString();
  if (typeof value === "number" && Number.isFinite(value)) return BigInt(Math.trunc(value)).toString();
  if (typeof value === "string" && /^-?\d+$/.test(value)) return value;
  return null;
}

function nanoFromEpochMs(value) {
  const n = finiteNumber(value);
  return n == null ? null : (BigInt(Math.trunc(n)) * 1_000_000n).toString();
}

function nanoFromIso(value) {
  if (value == null) return null;
  if (typeof value === "number") return nanoFromEpochMs(value);
  const s = String(value);
  if (/^-?\d+$/.test(s)) return nanoFromEpochMs(Number(s));
  const ms = Date.parse(s);
  return Number.isFinite(ms) ? nanoFromEpochMs(ms) : null;
}

function pickNano(...values) {
  for (const v of values) {
    const direct = nanoString(v);
    if (direct != null) return direct;
    const iso = nanoFromIso(v);
    if (iso != null) return iso;
  }
  return null;
}

function scalarArray(values) {
  return values
    .filter((v) => typeof v === "string" || typeof v === "number" || typeof v === "boolean")
    .map((v) => (typeof v === "number" ? { doubleValue: v } : typeof v === "boolean" ? { boolValue: v } : { stringValue: v }));
}

function attr(key, value) {
  if (value == null) return null;
  if (typeof value === "number" && Number.isFinite(value)) {
    return Number.isInteger(value) ? { key, value: { intValue: String(value) } } : { key, value: { doubleValue: value } };
  }
  if (typeof value === "bigint") return { key, value: { intValue: value.toString() } };
  if (typeof value === "boolean") return { key, value: { boolValue: value } };
  if (Array.isArray(value)) {
    const values = scalarArray(value.map((v) => maskSecrets(v)));
    return values.length ? { key, value: { arrayValue: { values } } } : null;
  }
  return { key, value: { stringValue: String(maskSecrets(value)) } };
}

function attrs(map) {
  return Object.entries(map)
    .map(([k, v]) => attr(k, v))
    .filter(Boolean);
}

function jsonAttr(key, value) {
  if (value == null) return null;
  if (typeof value === "string") return { key, value: { stringValue: maskSecrets(value) } };
  try {
    return { key, value: { stringValue: JSON.stringify(maskSecrets(value)) } };
  } catch {
    return null;
  }
}

function normalizeObservationType(value) {
  const raw = String(value ?? "span").toLowerCase();
  const allowed = new Set(["span", "generation", "event", "embedding", "agent", "tool", "chain", "retriever", "guardrail", "evaluator"]);
  return allowed.has(raw) ? raw : "span";
}

function usageDetailsFor(event) {
  const usage = event.usageDetails && typeof event.usageDetails === "object" ? { ...event.usageDetails } : {};
  const input = event.inputTokens ?? usage.input ?? usage.input_tokens ?? usage.inputTokens ?? null;
  const output = event.outputTokens ?? usage.output ?? usage.output_tokens ?? usage.outputTokens ?? null;
  const reasoning = event.reasoningTokens ?? usage.reasoning ?? usage.reasoning_tokens ?? usage.reasoningTokens ?? null;
  const cacheRead = event.cacheReadTokens ?? usage.cache_read ?? usage.cache_read_tokens ?? usage.cacheReadTokens ?? usage.cache?.read ?? null;
  const cacheWrite = event.cacheWriteTokens ?? usage.cache_write ?? usage.cache_write_tokens ?? usage.cacheWriteTokens ?? usage.cache?.write ?? null;
  const total = event.totalTokens ?? usage.total ?? usage.total_tokens ?? usage.totalTokens ?? null;

  if (input != null && usage.input == null) usage.input = input;
  if (output != null && usage.output == null) usage.output = output;
  if (reasoning != null && usage.reasoning == null) usage.reasoning = reasoning;
  if (cacheRead != null && usage.cache_read == null) usage.cache_read = cacheRead;
  if (cacheWrite != null && usage.cache_write == null) usage.cache_write = cacheWrite;
  if (total != null && usage.total == null) usage.total = total;

  return usage;
}

function costDetailsFor(event) {
  const cost = event.costDetails && typeof event.costDetails === "object" ? { ...event.costDetails } : {};
  const total = event.cost ?? event.totalCost ?? cost.total ?? null;
  const input = event.inputCost ?? cost.input ?? null;
  const output = event.outputCost ?? cost.output ?? null;
  if (total != null && cost.total == null) cost.total = total;
  if (input != null && cost.input == null) cost.input = input;
  if (output != null && cost.output == null) cost.output = output;
  return cost;
}

function flatMetadata(prefix, metadata) {
  if (!metadata || typeof metadata !== "object") return {};
  const out = {};
  for (const [k, v] of Object.entries(metadata)) {
    if (v == null) continue;
    out[`${prefix}.${k}`] = typeof v === "object" ? JSON.stringify(maskSecrets(v)) : v;
  }
  return out;
}

/**
 * Construye ExportTraceServiceRequest OTLP JSON.
 * `traceId`, `spanId`, `parentSpanId`, `startTimeUnixNano`, `endTimeUnixNano` son estables si se pasan.
 */
export function buildOtlpExport(
  event,
  { traceId, spanId, parentSpanId, startTimeUnixNano, endTimeUnixNano } = {},
) {
  const safe = maskSecrets(event ?? {});
  const observationType = normalizeObservationType(safe.observationType ?? safe.type ?? "span");

  const tid = traceId ?? safe.traceId ?? hexId(16);
  const sid = spanId ?? safe.spanId ?? hexId(8);
  const pid = parentSpanId ?? safe.parentSpanId ?? null;

  const explicitStart = pickNano(
    startTimeUnixNano,
    safe.startTimeUnixNano,
    safe.startTimeUnixNanoString,
    safe.started,
    safe.startTimeMs,
    safe.startTime,
    safe.startedAt,
  );
  const durationMs = typeof safe.durationMs === "number" && Number.isFinite(safe.durationMs) && safe.durationMs >= 0 ? safe.durationMs : null;
  const end =
    pickNano(endTimeUnixNano, safe.endTimeUnixNano, safe.endTimeUnixNanoString, safe.endTimeMs, safe.endTime, safe.endedAt) ??
    (explicitStart && durationMs !== null ? (BigInt(explicitStart) + BigInt(Math.round(durationMs)) * 1_000_000n).toString() : null) ??
    pickNano(safe.eventCreated, safe.created) ??
    nowNano().toString();
  // Sin inicio explícito, la duración lo fija hacia atrás desde el final.
  const start =
    explicitStart ??
    (durationMs !== null ? (BigInt(end) - BigInt(Math.round(durationMs)) * 1_000_000n).toString() : null) ??
    pickNano(safe.eventCreated, safe.created) ??
    end;

  const nameParts = [safe.tool, safe.harnessEvent || safe.subagent || "event"].filter(Boolean);
  const spanName = safe.name ?? nameParts.join("/") ?? "event";
  const traceName = safe.traceName ?? safe.name ?? spanName;
  const sessionId = safe.sessionId ?? safe.sessionID ?? null;

  const usageDetails = usageDetailsFor(safe);
  const costDetails = costDetailsFor(safe);
  const hasUsage = Object.keys(usageDetails).length > 0;
  const hasCost = Object.keys(costDetails).length > 0;

  const model = safe.model ?? safe.modelName ?? null;
  const modelParameters = safe.modelParameters ?? null;
  const input = safe.input ?? safe.inputText ?? safe.promptText ?? null;
  const output = safe.output ?? safe.outputText ?? null;

  const metadata = {
    "langfuse.observation.metadata.tool": safe.tool ?? undefined,
    "langfuse.observation.metadata.issue": safe.issue ?? undefined,
    "langfuse.observation.metadata.huella": safe.huella ?? undefined,
    "langfuse.observation.metadata.roundOrClose": safe.roundOrClose ?? undefined,
    "langfuse.observation.metadata.task": safe.task ?? undefined,
    "langfuse.observation.metadata.subagent": safe.subagent ?? undefined,
    "langfuse.observation.metadata.agent": safe.agent ?? safe.subagent ?? undefined,
    "langfuse.observation.metadata.orchestrator": safe.orchestrator ?? undefined,
    "langfuse.observation.metadata.parentSpanKey": safe.parentSpanKey ?? undefined,
    "langfuse.observation.metadata.sessionParentId": safe.sessionParentId ?? undefined,
    "langfuse.observation.metadata.assistantMessageID": safe.assistantMessageID ?? undefined,
    "langfuse.observation.metadata.toolName": safe.toolName ?? undefined,
    "langfuse.observation.metadata.toolCallId": safe.toolCallId ?? undefined,
    "langfuse.observation.metadata.packageVersion": safe.packageVersion ?? undefined,
    "langfuse.observation.metadata.harnessEvent": safe.harnessEvent ?? undefined,
    "langfuse.observation.metadata.observationType": observationType,
    "langfuse.observation.metadata.durationMs": safe.durationMs ?? undefined,
    "langfuse.observation.metadata.duration_ms": safe.durationMs ?? undefined,
    "langfuse.observation.metadata.timeToFirstTokenMs": safe.timeToFirstTokenMs ?? undefined,
    ...flatMetadata("langfuse.observation.metadata", safe.metadata),

    "langfuse.trace.metadata.tool": safe.tool ?? undefined,
    "langfuse.trace.metadata.issue": safe.issue ?? undefined,
    "langfuse.trace.metadata.roundOrClose": safe.roundOrClose ?? undefined,
    "langfuse.trace.metadata.task": safe.task ?? undefined,
    "langfuse.trace.metadata.subagent": safe.subagent ?? undefined,
    "langfuse.trace.metadata.agent": safe.agent ?? safe.subagent ?? undefined,
    "langfuse.trace.metadata.orchestrator": safe.orchestrator ?? undefined,
    "langfuse.trace.metadata.packageVersion": safe.packageVersion ?? undefined,
    ...flatMetadata("langfuse.trace.metadata", safe.traceMetadata),

    "langfuse.observation.type": observationType,
    "langfuse.observation.input": typeof input === "string" ? input : jsonValue(input),
    "langfuse.observation.output": typeof output === "string" ? output : jsonValue(output),
    "langfuse.observation.usage_details": hasUsage ? JSON.stringify(usageDetails) : undefined,
    "langfuse.observation.cost_details": hasCost ? JSON.stringify(costDetails) : undefined,
    "langfuse.observation.model.name": model ?? undefined,
    "langfuse.observation.model.parameters": modelParameters ? (typeof modelParameters === "string" ? modelParameters : JSON.stringify(modelParameters)) : undefined,
    "langfuse.observation.completion_start_time": safe.completionStartTime ?? undefined,
    "langfuse.observation.status_message": safe.error ? String(safe.error) : undefined,
    "langfuse.observation.level": safe.error ? "ERROR" : undefined,

    "langfuse.trace.name": traceName ?? undefined,
    "langfuse.trace.tags": Array.isArray(safe.tags) ? safe.tags.filter((x) => typeof x === "string") : undefined,
    "langfuse.session.id": sessionId ?? safe.issue ?? undefined,
    "langfuse.user.id": safe.userId ?? undefined,
    "langfuse.version": safe.version ?? safe.packageVersion ?? undefined,
    "langfuse.release": safe.release ?? undefined,
    "langfuse.environment": safe.environment ?? undefined,

    "gen_ai.request.model": model ?? undefined,
    "gen_ai.response.model": safe.responseModel ?? undefined,
    "gen_ai.conversation.id": sessionId ?? undefined,
    "gen_ai.usage.input_tokens": finiteNumber(safe.inputTokens ?? usageDetails.input) ?? undefined,
    "gen_ai.usage.output_tokens": finiteNumber(safe.outputTokens ?? usageDetails.output) ?? undefined,
    "gen_ai.usage.cost": finiteNumber(costDetails.total) ?? undefined,
  };

  const attributes = attrs(metadata);
  const inputAttr = jsonAttr("langfuse.observation.input", input);
  const outputAttr = jsonAttr("langfuse.observation.output", output);
  const usageAttr = jsonAttr("langfuse.observation.usage_details", hasUsage ? usageDetails : null);
  const costAttr = jsonAttr("langfuse.observation.cost_details", hasCost ? costDetails : null);
  const modelParamsAttr = jsonAttr("langfuse.observation.model.parameters", modelParameters);

  // attrs() ya añade input/output si no son null; elimina duplicados por seguridad.
  const seen = new Set(attributes.map((a) => a.key));
  for (const extra of [inputAttr, outputAttr, usageAttr, costAttr, modelParamsAttr]) {
    if (!extra || seen.has(extra.key)) continue;
    attributes.push(extra);
    seen.add(extra.key);
  }

  const span = {
    traceId: tid,
    spanId: sid,
    name: spanName,
    kind: 1,
    startTimeUnixNano: String(start),
    endTimeUnixNano: String(end),
    attributes,
    status: { code: safe.error ? 2 : 1, message: safe.error ? String(safe.error) : undefined },
  };
  if (pid) span.parentSpanId = pid;

  return {
    resourceSpans: [
      {
        resource: {
          attributes: attrs({
            "service.name": safe.serviceName ?? "delivery-workflow-telemetry",
            "service.version": safe.packageVersion ?? "unknown",
          }),
        },
        scopeSpans: [
          {
            scope: { name: safe.scopeName ?? "delivery-workflow.setup-langfuse", version: safe.scopeVersion ?? "1" },
            spans: [span],
          },
        ],
      },
    ],
  };
}

function jsonValue(value) {
  if (value == null) return undefined;
  if (typeof value === "string") return maskSecrets(value);
  try {
    return JSON.stringify(maskSecrets(value));
  } catch {
    return undefined;
  }
}

export function otlpEndpoint(host) {
  const base = String(host).replace(/\/+$/, "");
  return `${base}/api/public/otel/v1/traces`;
}

export function basicAuthHeader(publicKey, secretKey) {
  const token = Buffer.from(`${publicKey}:${secretKey}`, "utf8").toString("base64");
  return `Basic ${token}`;
}

/** POST OTLP/HTTP JSON. `fetchImpl` inyectable para tests. */
export async function postOtlp({
  host,
  publicKey,
  secretKey,
  body,
  timeoutMs = DEFAULT_TIMEOUT_MS,
  fetchImpl = globalThis.fetch,
}) {
  if (typeof fetchImpl !== "function") return { ok: false, status: 0, error: "fetch no disponible" };
  const url = otlpEndpoint(host);
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const headers = {
      "Content-Type": "application/json",
      Authorization: basicAuthHeader(publicKey, secretKey),
      "x-langfuse-ingestion-version": LANGFUSE_INGESTION_VERSION,
    };
    const res = await fetchImpl(url, {
      method: "POST",
      headers,
      body: typeof body === "string" ? body : JSON.stringify(body),
      signal: controller.signal,
    });
    if (!res.ok) {
      const text = typeof res.text === "function" ? await res.text().catch(() => "") : "";
      return { ok: false, status: res.status, error: text || `HTTP ${res.status}` };
    }
    return { ok: true, status: res.status };
  } catch (e) {
    return { ok: false, status: 0, error: String(e?.message ?? e) };
  } finally {
    clearTimeout(timer);
  }
}
