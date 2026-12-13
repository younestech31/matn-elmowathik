// Verify actual synthetic transactions with Office's pinned, local Ajv. No remote refs.
import { createRequire } from 'node:module';
import { readFileSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
import assert from 'node:assert/strict';
import { sha, printJson } from '../core/base.mjs';
const req = createRequire(resolve('package.json'));
const Ajv = req('ajv/dist/2020.js').default;
const ajv = new Ajv({ strict:false, validateFormats:false, allErrors:true });
const bytes = readFileSync(new URL('../docs/archive.openapi.json', import.meta.url));
const spec = JSON.parse(bytes), defs = spec.components.schemas, cases = JSON.parse(readFileSync(0));
const route = readFileSync('routes/api.php','utf8');
const pass = [];
for (const [path,dict] of Object.entries(spec.paths)) for (const [method,op] of Object.entries(dict)) {
 const needle = `['${method.toUpperCase()}','${path.slice(1)}','${op.operationId}']`;
 assert(route.includes(needle)); pass.push(`${method.toUpperCase()} ${path} → ${op.operationId}`);
}
assert.equal(pass.length,5);
const lib = {$id:'urn:matn:axr-v1', components:{schemas:defs}}; ajv.addSchema(lib);
const schema = k => ajv.getSchema(lib.$id+'#/components/schemas/'+k);
for (let k of Object.keys(defs)) assert(schema(k));
let neg=[];
for (let [k,v] of cases) {
 const f=schema(k);
 if(!f(v)) throw Error(k+': '+JSON.stringify(f.errors.slice(-6)));
 pass.push(k);
}
const intake=cases.find(x=>x[0]==='Intake')[1];
for (const [k,v] of [
 ['Query',{term:'test',phrase:true,office:'oran'}],['Query',{term:'test'}],
 ['Intake',{...intake,actor:'writer'}],['Intake',{...intake,from:'work'}],
 ['Intake',{...intake,settings:{...intake.settings,turn:91}}],
 ['Edit',{op:'read',data:{}}],['Edit',{op:'submit',data:{checked:true,pages:[]}}],
 ['Edit',{op:'approve',data:{checked:false}}],['Edit',{op:'return',data:{reason:'قصير'}}]
]) {assert(!schema(k)(v)); neg.push(k);}
writeFileSync(process.argv[2],printJson({suite:'contract',ok:pass,negatives:neg,schemas:Object.keys(defs).length,sha256:sha(bytes),count:pass.length+neg.length}),{flag:'wx',mode:0o600});
console.log('DONE contract',pass.length,neg.length);
