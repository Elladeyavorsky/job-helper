#!/usr/bin/env node
/**
 * Hook para lifecycle de APM: ejecuta configure-models apply tras install/update.
 * Vive junto a configure-models.mjs en la carpeta desplegada por apm.
 */
import { existsSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const configureModels = join(here, "configure-models.mjs");

if (!existsSync(configureModels)) {
  console.error("No se encuentra configure-models.mjs junto a post-apm-apply.mjs.");
  process.exit(3);
}

const { run } = await import(pathToFileURL(configureModels).href);

try {
  const out = await run(["apply"]);
  console.log(out);
} catch (e) {
  console.error(e.message);
  process.exit(typeof e.code === "number" ? e.code : 1);
}