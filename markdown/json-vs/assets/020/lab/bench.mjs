// Parse, stringify and canonicalize timings in Node, best of five, ms.
//   node bench.mjs < records.jsonl
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import canonicalize from 'canonicalize';

const lines = readFileSync(0, 'utf8').trimEnd().split('\n');
const values = lines.map((line) => JSON.parse(line));
const sha256 = (data) => createHash('sha256').update(data).digest();

function best(work) {
  let fastest = Infinity;
  for (let run = 0; run < 5; run += 1) {
    const start = performance.now();
    work();
    fastest = Math.min(fastest, performance.now() - start);
  }
  return fastest;
}

process.stdout.write(JSON.stringify({
  'JSON.parse': best(() => lines.forEach((line) => JSON.parse(line))),
  'JSON.stringify': best(() => values.forEach((value) => JSON.stringify(value))),
  canonicalize: best(() => values.forEach((value) => canonicalize(value))),
  'sha256 of received text': best(() => lines.forEach(sha256)),
  'parse + canonicalize + sha256':
    best(() => lines.forEach((line) => sha256(canonicalize(JSON.parse(line))))),
}));
