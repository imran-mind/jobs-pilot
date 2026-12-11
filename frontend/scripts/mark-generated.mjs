// Prepends a "generated" header to schema.d.ts so nobody edits it by hand.
import { readFileSync, writeFileSync } from "node:fs";

const path = new URL("../src/lib/api/schema.d.ts", import.meta.url);
const header =
  "/**\n * GENERATED FILE. Do not edit by hand.\n * Source: backend OpenAPI schema. Regenerate with `make gen-types`.\n */\n\n";
const body = readFileSync(path, "utf8").replace(/^\/\*\*\n \* GENERATED FILE[\s\S]*?\*\/\n\n/, "");
writeFileSync(path, header + body);
