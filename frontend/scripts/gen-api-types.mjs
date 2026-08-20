// Generate TypeScript types from the committed OpenAPI schema.
// Deterministic: same input schema -> identical output file.
import { readFileSync, writeFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import openapiTS, { astToString } from 'openapi-typescript';

const here = dirname(fileURLToPath(import.meta.url));
const schemaPath = resolve(here, '../../contracts/openapi.json');
const outPath = resolve(here, '../src/api/schema.d.ts');

const schema = JSON.parse(readFileSync(schemaPath, 'utf8'));
const ast = await openapiTS(schema);
const header =
  '/**\n' +
  ' * AUTO-GENERATED from contracts/openapi.json by scripts/gen-api-types.mjs.\n' +
  ' * Do not edit by hand. Run `npm run gen:api` to regenerate.\n' +
  ' */\n\n';
const body = astToString(ast);

writeFileSync(outPath, header + body, 'utf8');
console.log(`Wrote ${outPath}`);
