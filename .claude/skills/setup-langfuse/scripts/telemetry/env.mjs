// Lectura de LANGFUSE_* desde el .env del proyecto (Claude no reenvía OTEL_* a hooks).

import { readFileSync } from "node:fs";
import { join } from "node:path";

export function parseEnvFile(text) {
  const out = {};
  if (!text) return out;
  for (const raw of text.split(/\r?\n/)) {
    const line = raw.trim();
    if (!line || line.startsWith("#")) continue;
    const m = /^(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$/.exec(line);
    if (!m) continue;
    let value = m[2].trim().replace(/\s+#.*$/, "").trim();
    value = value.replace(/^(["'])(.*)\1$/, "$2");
    out[m[1]] = value;
  }
  return out;
}

export function readProjectEnv(cwd = process.cwd()) {
  try {
    return parseEnvFile(readFileSync(join(cwd, ".env"), "utf8"));
  } catch {
    return {};
  }
}

export function readEnvText(cwd = process.cwd()) {
  try {
    return readFileSync(join(cwd, ".env"), "utf8");
  } catch {
    return null;
  }
}

/**
 * Interruptor de envío: sin LANGFUSE_HOST (o vacío) → no enviar.
 */
export function langfuseConfig(cwd = process.cwd()) {
  const file = readProjectEnv(cwd);
  const host = (file.LANGFUSE_HOST || process.env.LANGFUSE_HOST || "").trim() || null;
  const publicKey = (file.LANGFUSE_PUBLIC_KEY || process.env.LANGFUSE_PUBLIC_KEY || "").trim() || null;
  const secretKey = (file.LANGFUSE_SECRET_KEY || process.env.LANGFUSE_SECRET_KEY || "").trim() || null;
  return { host, publicKey, secretKey, enabled: Boolean(host) };
}
