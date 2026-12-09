# Lab — 019, JSON vs. JSON Patch and JSON Pointer

A demonstration lab with one size-and-timing run. Four realistic QC revisions are
applied to every one of the series' 50,000 buoy records and sent four ways: the whole
record (PUT), a JSON Patch derived by diff, a hand-written JSON Patch with a `test`
guard, and a JSON Merge Patch. The demonstration scripts show JSON Pointer escaping,
the six operations, two concurrent editors, what merge patch cannot express, and how
two popular libraries handle eight patches the RFC says must fail.

Python 3.12.3, `jsonpatch==1.48`, `jsonpointer==3.12`; Node v24.20.0,
`fast-json-patch@3.1.3`, `json-merge-patch@1.0.2`; zstd CLI 1.5.5; Ryzen 5 3600.
The payload is the shared dataset from `../../payload/make_payload.py`, built in
memory. The RFC 7396 merge is implemented in `merge.py` (a dozen lines) and checked
against the npm package.

```bash
python3 -m venv .venv
.venv/bin/pip install jsonpatch==1.48 jsonpointer==3.12
npm install fast-json-patch@3.1.3 json-merge-patch@1.0.2
```

| File | What it is |
| --- | --- |
| `edits.py` | The four edits (`qc_flag`, `sensor_offline`, `drop_first_sensor`, `recalibrate`), each returning the edited record, a hand-written JSON Patch and a merge patch |
| `cases.js` | The JavaScript side of `implementations.py`: applies each case with `fast-json-patch`, default and `validate=true` |

| Experiment | Command | Output |
| --- | --- | --- |
| Mean message size, gzip -9 per message, and the 50,000-message stream under gzip -9 and zstd -19, for each edit and each message type; apply and diff timings | `.venv/bin/python measure.py` | `output-measure.txt` |
| JSON Pointer: addressing, `~0`/`~1` escaping, the decode-order trap, strict array indices | `.venv/bin/python pointer.py` | `output-pointer.txt` |
| The six operations on the series' record, index shifting, two concurrent editors with and without `test`, and `generate_test_ops` | `.venv/bin/python operations.py` | `output-operations.txt` |
| What merge patch cannot say, and agreement with npm `json-merge-patch` | `.venv/bin/python merge.py` | `output-merge.txt` |
| Eight RFC-invalid patches against `jsonpatch` and `fast-json-patch`; the same array edit diffed by each | `.venv/bin/python implementations.py` | `output-implementations.txt` |
| The two snippets printed in the article | `.venv/bin/python snippets.py; .venv/bin/python snippets_merge.py` | `output-snippets.txt` |

Edits that pick a sensor are seeded (`random.Random(19)`), so every run sends the same
messages and every size is identical from run to run. `measure.py` takes about four
minutes, almost all of it in per-message gzip and `make_patch`.

**`fast-json-patch` validates nothing by default.** `applyPatch(doc, patch)` has
`validateOperation = false` and `mutateDocument = true`. In that mode it applies a
`replace` of a missing key as an `add`, ignores a `remove` of a missing key, accepts
the index `01`, appends when asked to insert at index 7 of a 3-item array, and treats a
`replace` with no `value` as a delete. Passing `true` as the third argument rejects all
five. Neither mode is atomic: a patch whose second operation fails leaves the first
one applied to the caller's object.

**`jsonpatch` copies by default.** `apply_patch(doc, patch)` deep-copies `doc` first,
so a failed patch never touches it. With `in_place=True` a failure leaves the earlier
operations applied, unless `atomic=True` is also passed (new in 1.48), which keeps an
undo journal.

**`generate_test_ops=True` guards values, not identity.** It emits a `test` of each
old value at the old path. When an array shifts under the patch and the new occupant
of that index happens to hold the same value, the test passes and the patch edits the
wrong element. `operations.py` shows it on the series' record.

**The JavaScript round trip changes the record before any patch runs.** `JSON.parse`
reads `observation_id` 9007199254740993 as 9007199254740992, and `JSON.stringify`
writes `water_temp_c` 12.0 as `12`. `implementations.py` and `merge.py` compare
everything else and report those two separately.

**Timing.** `measure.py` times the `qc_flag` edit on all 50,000 records, best of five,
GC paused. Compiled `JsonPatch` objects are built outside the loop; the in-place rows
patch fresh copies made outside the timed region.
Across three runs the size table was byte-identical and every timing row stayed
within about 5%, except `json.loads of the PUT body`, which ranged from 8.4 to
12.8 µs per record; the article quotes the saved run.
