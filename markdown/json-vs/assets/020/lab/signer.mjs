// Ed25519 over the canonical form, the way a Node service would do it.
//   stdin:  {"key": "<PEM private key>", "signed": "<json text>", "received": ["<json text>", ...]}
//   stdout: {"canonical": "...", "signature": "<base64>", "verified": [true, ...]}
import { readFileSync } from 'node:fs';
import { createPrivateKey, createPublicKey, sign, verify } from 'node:crypto';
import canonicalize from 'canonicalize';

const job = JSON.parse(readFileSync(0, 'utf8'));
const privateKey = createPrivateKey(job.key);
const publicKey = createPublicKey(privateKey);
const bytes = (text) => Buffer.from(canonicalize(JSON.parse(text)), 'utf8');
const signature = sign(null, bytes(job.signed), privateKey);

process.stdout.write(JSON.stringify({
  canonical: bytes(job.signed).toString('utf8'),
  signature: signature.toString('base64'),
  verified: job.received.map((text) => verify(null, bytes(text), publicKey, signature)),
}));
