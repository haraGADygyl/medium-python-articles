// JSON Lines in, one encoded document per line out.
//   node encode.mjs stringify | canonicalize
import { readFileSync } from 'node:fs';
import canonicalize from 'canonicalize';

const encode = process.argv[2] === 'canonicalize' ? canonicalize : JSON.stringify;
const lines = readFileSync(0, 'utf8').replace(/\n$/, '').split('\n');

process.stdout.write(lines.map((line) => {
  try {
    return encode(JSON.parse(line));
  } catch (error) {
    return `ERROR ${error.message}`;
  }
}).join('\n') + '\n');
