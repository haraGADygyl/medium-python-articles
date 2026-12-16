# Lab — 020, JSON vs. Canonical JSON

A demonstration lab with one size-and-timing run. The series' 50,000 buoy records go
through ten encoders to see which ones produce the RFC 8785 (JCS) bytes; number
formatting is checked against the RFC's samples and against V8; then one record is
signed, its text is edited, and the edits that still verify are listed.

Python 3.12.3, `rfc8785==0.1.4`, `jcs==0.3.0`, `cryptography==51.0.1`,
`pysimdjson==8.0.0`; Node v24.20.0, `canonicalize@5.1.0`; PHP 8.5.13; jq 1.7;
PostgreSQL 18 (`postgres:18` image); Ryzen 5 3600. The payload is the shared dataset
from `../../payload/make_payload.py`, built in memory.

```bash
python3 -m venv .venv
.venv/bin/pip install rfc8785==0.1.4 jcs==0.3.0 cryptography==51.0.1 pysimdjson==8.0.0
npm install
docker run -d --name jcs-lab-pg -e POSTGRES_PASSWORD=lab postgres:18
```

`encoders.py` and `strings_check.py` need the container. Remove it afterwards with
`docker rm -f -v jcs-lab-pg`.

| File | What it is |
| --- | --- |
| `common.py` | The payload import, `string_id`, and the wrappers that pipe JSON Lines through Node, PHP, jq and Postgres |
| `encode.mjs`, `encode.php`, `signer.mjs`, `bench.mjs` | The Node and PHP sides of the experiments |

| Experiment | Command | Output |
| --- | --- | --- |
| Ten encoders: hashes of the first record, matches over 50,000, and why `sort_keys` misses | `.venv/bin/python encoders.py` | `output-encoders.txt` |
| RFC 8785 Appendix B (24 finite samples), then two million random doubles against V8 | `.venv/bin/python numbers_check.py` | `output-numbers.txt` |
| Key order outside the BMP, string escapes, Unicode normalisation, input JCS must refuse | `.venv/bin/python strings_check.py` | `output-strings.txt` |
| Ed25519 over the canonical form, seven edits to the text, and who still verifies | `.venv/bin/python tamper.py` | `output-tamper.txt` |
| Raw and gzip -9 sizes; encode, hash and verify timings in Python and Node | `.venv/bin/python measure.py` | `output-measure.txt` |
| The two snippets printed in the article | `.venv/bin/python snippets.py; .venv/bin/python snippets_verify.py` | `output-snippets.txt` |

**The id is a string everywhere except where the article says otherwise.** Every
`observation_id` in the payload is past 2**53. `rfc8785` raises `IntegerDomainError`,
`jcs` raises `ValueError`, and Node's `JSON.parse` rounds the id before `canonicalize`
sees it. That is the caller's parser, not a bug in the package.

**`rfc8785` and `jcs` draw the integer line in different places.** `rfc8785` stops at
2**53 - 1, the range the RFC recommends in Appendix B, note 1. `jcs` accepts any
integer that is exactly a double, so it takes 2**53 and refuses 2**53 + 1.

**jq 1.7 keeps number literals it did not modify**, so it prints `12.0` as `12.0`.
Other jq versions may print `12` and would match more records.

**PHP matches all 50,000 only because of this payload**: no slashes, no non-ASCII
text, no extreme exponents. `output-strings.txt` and `output-numbers.txt` show where
its defaults differ.

**Timing.** Best of five, GC paused. Across three runs the sizes were identical and
the Python rows stayed within about 10%. Node's `canonicalize` ranged from 7.1 to
10.7 us per record; the article quotes the saved run.
