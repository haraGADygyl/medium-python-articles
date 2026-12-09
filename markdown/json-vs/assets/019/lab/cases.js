// Applies each case from stdin with fast-json-patch, in its default mode and
// with validation on, and reports what happened. Called by implementations.py.
//
//   stdin:  {"record": "<record as JSON text>", "cases": [[name, patch], ...]}
//   stdout: {"default": [...], "validate": [...], "compare": {...}}
const fjp = require('./node_modules/fast-json-patch');

const input = JSON.parse(require('fs').readFileSync(0, 'utf8'));

function run(patch, validate) {
  // Parse fresh each time: the record text, as a JavaScript service would see it.
  const doc = JSON.parse(input.record);
  const before = JSON.stringify(doc);
  try {
    const result = fjp.applyPatch(doc, patch, validate).newDocument;
    return { ok: true, result: JSON.stringify(result), mutated: JSON.stringify(doc) !== before };
  } catch (error) {
    return { ok: false, error: error.name, mutated: JSON.stringify(doc) !== before };
  }
}

const output = { default: [], validate: [] };
for (const [, patch] of input.cases) {
  output.default.push(run(patch, false));
  output.validate.push(run(patch, true));
}

const before = JSON.parse(input.record);
const after = JSON.parse(input.record);
after.sensors.shift();
output.compare = fjp.compare(before, after);

process.stdout.write(JSON.stringify(output));
