// Fails when src/api/schema.ts no longer matches the backend's committed API contract
// (backend/tests/contract/openapi.json). Fix: npm run api:types
import { readFileSync } from 'node:fs'
import openapiTS, { astToString } from 'openapi-typescript'

const contract = new URL('../../backend/tests/contract/openapi.json', import.meta.url)
const expected = astToString(await openapiTS(JSON.parse(readFileSync(contract, 'utf8'))))
const committed = readFileSync(new URL('../src/api/schema.ts', import.meta.url), 'utf8')
const normalise = (text) => text.replace(/\r\n/g, '\n').replace(/^\/\*\*[\s\S]*?\*\/\n*/, '').trim()
if (normalise(expected) !== normalise(committed)) {
  console.error('src/api/schema.ts is out of date with the API contract: run npm run api:types')
  process.exit(1)
}
console.log('API types match the contract')
