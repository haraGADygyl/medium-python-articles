# JSON vs. JSON Patch and JSON Pointer

#### A two-field fix shrank from 432 bytes to 115. Then a JavaScript library applied five patches the RFC says must fail, and a generated guard let an edit land on the wrong sensor

**By Tihomir Manushev**

*Dec 09, 2026 · 7 min read*

---

JSON describes a document. It has no way to describe a change to one. So when a QC reviewer fails one buoy reading and adds a note, the usual API sends the whole record back with `PUT`: on average 432 bytes to change two fields. That is the right default while records are small and edits are rare. It stops being right when the edits outnumber the reads, when two people edit the same record, or when a sync log stores every revision.

Three RFCs fill the gap. **JSON Pointer** (RFC 6901) is an address for one value inside a document. **JSON Patch** (RFC 6902) is an ordered list of operations at those addresses. **JSON Merge Patch** (RFC 7396) is a partial document that gets merged into the target.

I put four realistic QC revisions on all 50,000 of the series' buoy records and sent each one all four ways. The patches were tiny. Every bug I found was in what they mean, not in how many bytes they take.

---

### The same document, both ways

The series' first record, 427 bytes compact:

```json
{
  "observation_id": 9007199254740993,
  "buoy_id": "NE-08",
  "recorded_at": "2026-02-11T00:00:00+00:00",
  "position": {"lat": 57.21621, "lon": -2.37579},
  "wave_height_m": 3.5,
  "water_temp_c": 12.0,
  "wind_gust_ms": 10.7,
  "battery_v": 13.12,
  "qc_passed": true,
  "notes": null,
  "sensors": [
    {"tag": "accelerometer", "status": "offline", "samples": 1933},
    {"tag": "thermistor", "status": "degraded", "samples": 1866},
    {"tag": "anemometer", "status": "degraded", "samples": 318}
  ]
}
```

The reviewer's edit as a JSON Patch, sent as `application/json-patch+json`:

```json
[
  {"op": "replace", "path": "/qc_passed", "value": false},
  {"op": "replace", "path": "/notes", "value": "spike removed by QC"}
]
```

And as a merge patch, sent as `application/merge-patch+json`:

```json
{"qc_passed": false, "notes": "spike removed by QC"}
```

The `path` values are JSON Pointers. Each `/` steps one level down, and a number steps into an array, so `/sensors/1/status` is `"degraded"` and the empty string `""` is the whole document. A key that contains `/` is escaped as `~1`, and a literal `~` as `~0`, so a units table keyed by `"m/s"` is reached at `/units/m~1s`.

Decoding has one trap. The RFC says to replace `~1` first and `~0` second. A decoder that does it in the other order turns the token `~01`, which means the key `~1`, into `/`. Array indices are strict as well: `01` and `-1` are invalid, `3` is out of range on a three-sensor array, and `-` means "one past the end", which only `add` may use.

---

### What JSON Patch actually changes

There are six operations: `add`, `remove`, `replace`, `move`, `copy` and `test`. They run in order, and each one sees the document the previous one left behind. So `remove /sensors/0` followed by `remove /sensors/1` does not remove the first two sensors. It removes the accelerometer, then the anemometer, which has moved to index 1.

That ordering matters most when two people edit the same record. Here Ana decommissions the accelerometer, and then Ben, working from his older copy, marks the thermistor as `ok`:

```python
import jsonpatch

server = {
    "buoy_id": "NE-08",
    "sensors": [
        {"tag": "accelerometer", "status": "offline", "samples": 1933},
        {"tag": "thermistor", "status": "degraded", "samples": 1866},
        {"tag": "anemometer", "status": "degraded", "samples": 318},
    ],
}
stale_copy = jsonpatch.apply_patch(server, [])

# Ana decommissions the accelerometer first.
server = jsonpatch.apply_patch(server, [{"op": "remove", "path": "/sensors/0"}])

# Ben, editing his stale copy, marks the thermistor ok.
wanted = jsonpatch.apply_patch(
    stale_copy, [{"op": "replace", "path": "/sensors/1/status", "value": "ok"}])
generated = jsonpatch.make_patch(stale_copy, wanted, generate_test_ops=True)

print(generated.patch[0])
# {'op': 'test', 'path': '/sensors/1/status', 'value': 'degraded'}

print([(s["tag"], s["status"]) for s in generated.apply(server)["sensors"]])
# [('thermistor', 'degraded'), ('anemometer', 'ok')]

guarded = [
    {"op": "test", "path": "/sensors/1/tag", "value": "thermistor"},
    {"op": "replace", "path": "/sensors/1/status", "value": "ok"},
]

try:
    jsonpatch.apply_patch(server, guarded)
except jsonpatch.JsonPatchTestFailed as error:
    print(error)

# anemometer (<class 'str'>) is not equal to tested value thermistor (<class 'str'>)
```

`apply_patch` returns a copy, so `stale_copy` is Ben's snapshot. `make_patch` diffs his two versions, and `generate_test_ops=True` puts a `test` in front of each change. That looks like optimistic locking, but it is not. The test checks the *old value* at the old index, and the anemometer that moved into index 1 also happens to be `degraded`. The test passes, and the anemometer gets marked `ok`. The guard that works tests *identity*: the sensor's `tag`. Array indices are positions, not names, so a `test` has to check whatever actually identifies the element.

Merge patch has the opposite strengths: it is simpler and it can say less. Its whole algorithm fits in a dozen lines:

```python
import copy


def merge_patch(target, patch):
    """RFC 7396: return target with patch merged in, without modifying either."""
    if not isinstance(patch, dict):
        return copy.deepcopy(patch)

    merged = copy.deepcopy(target) if isinstance(target, dict) else {}

    for key, value in patch.items():
        if value is None:
            merged.pop(key, None)
        else:
            merged[key] = merge_patch(merged.get(key), value)

    return merged


reading = {"buoy_id": "NE-08", "qc_passed": True, "notes": "drifted off station"}

print(merge_patch(reading, {"qc_passed": False}))
# {'buoy_id': 'NE-08', 'qc_passed': False, 'notes': 'drifted off station'}

print(merge_patch(reading, {"notes": None}))
# {'buoy_id': 'NE-08', 'qc_passed': True}
```

`null` means "delete". In this payload `notes` is a nullable field, so a merge patch can never set it back to `null`. It can only remove the key, and the npm `json-merge-patch` package does exactly the same. Arrays are replaced whole. To mark one sensor offline you resend all three sensors, 181 bytes against a 63-byte `replace`, and sending only the changed element leaves a one-sensor array. There is also no `test`, so concurrency control has to go in an `If-Match` header.

---

### The measurement

Each of the 50,000 records received four edits: the QC flag, one sensor taken offline, the first sensor removed, and a recalibration that rewrites all four readings and the position. Mean bytes per message, gzip -9 per message (a `PATCH` request is compressed on its own), and the whole 50,000-message stream under gzip -9:

```
edit               message       mean B   gz B/msg   stream gz
qc_flag            PUT            431.9      296.5   1,863,700
qc_flag            JSON Patch     115.0      102.0      19,807
qc_flag            merge patch     49.0       69.0       7,358
sensor_offline     PUT            417.6      284.7   1,876,998
sensor_offline     JSON Patch     122.5      103.9      43,639
sensor_offline     merge patch    171.5      118.8     525,825
drop_first_sensor  PUT            360.1      266.2   1,662,195
drop_first_sensor  JSON Patch      99.0       92.0      17,082
drop_first_sensor  merge patch    114.0       97.9     340,276
recalibrate        PUT            416.6      283.7   1,974,413
recalibrate        JSON Patch     288.4      156.0   1,003,765
recalibrate        merge patch    123.4      124.1     914,126
```

For the QC flag, a single JSON Patch is a quarter of the document raw and a third of it gzipped. Gzip makes the 49-byte merge patch *bigger*, at 69 bytes, because there is nothing to compress in a body that small. On a stream, the gap grows to 94 times: the QC pass is 1.86 MB of gzipped `PUT`s against 20 KB of patches. Merge patch wins on scalar edits and loses by 12 times on the sensor-edit stream, because it has to carry the array. Recalibration is the crossover: a patch that rewrites six values is still about half the size of the document gzipped, and at that point a `PUT` is the simpler choice.

The JSON Patch rows are hand-written, and the two sensor edits carry a `test` on the sensor's `tag`. The patch `make_patch` derives depends on the library. For "remove the first sensor", Python's `jsonpatch` 1.48 emits one 37-byte `remove`. npm's `fast-json-patch` 3.1.3 `compare()` emits six operations, 339 bytes: it removes the *last* sensor and rewrites the other two field by field.

The libraries also disagree on what is valid. Here are eight patches that RFC 6902 says must fail:

```
patch                              jsonpatch   fast-json-patch   fast-json-patch
                                   (default)   (default)         (validate=true)
replace a key that is not there    rejected    APPLIED           rejected
remove a key that is not there     rejected    APPLIED           rejected
array index with a leading zero    rejected    APPLIED           rejected
add at index 7 of a 3-item array   rejected    APPLIED           rejected
replace with no value member       rejected    APPLIED           rejected
test true against 1                rejected    rejected          rejected
test id against id - 1             rejected    APPLIED           APPLIED
second op fails                    rejected    half-applied      half-applied
```

`fast-json-patch` skips operation validation unless you pass `true` as its third argument. A `replace` of the misspelled `/qc_pased` adds a new key and leaves `qc_passed` as `true`, and a `replace` with no `value` deletes the field. The id test passes because `JSON.parse` has already rounded 9007199254740993 down to …992. The last row breaks the HTTP `PATCH` rule that changes apply atomically. Both modes mutate the caller's object, so the first operation stays applied after the second one fails. `jsonpatch` copies by default. With `in_place=True` it half-applies too, unless you also pass `atomic=True`.

Applying the QC patch with `jsonpatch` took 23.8 µs per record, most of it the default deep copy. In place it took 7.0 µs, less than the 12.8 µs `json.loads` needed to parse the full `PUT` body, and `atomic=True` raised that to 11.3 µs. Deriving the patch with `make_patch` took 96 µs, the most expensive step in the pipeline.

---

### Where JSON still wins

When the record is small and the edit is rare. A single `PATCH` request saves about 200 gzipped bytes here, and the HTTP headers around it probably weigh more than that.

When most of the document changes. The recalibration patch still saved half the gzipped bytes, but it costs a second code path, and deriving a patch by diff took 96 µs per record, several times the parse.

When you need idempotency. Sending the same `PUT` twice leaves the same record. An `add` to `/sensors/-` sent twice appends twice, and a retry after a timeout does exactly that.

When a person has to read it. A `PUT` body is the record. A patch is a list of instructions that means nothing without the version it was written against, which makes logs and bug reports harder to follow.

---

### Conclusion

Use JSON Patch when edits are frequent, small and stored: sync logs, audit trails, collaborative editing, and queues of revisions. It cut a QC pass from 1.86 MB to 20 KB gzipped. Write the `test` operations yourself and make them check identity, such as a `tag` or an `id`, not the old value at an index. Use merge patch for flat settings-style objects where `null` never means anything.

The cost of a patch is that it only makes sense against one version of the document. Indices shift, the order of operations matters, `null` is overloaded, and libraries do not agree on what the RFC requires. One of them applied five invalid patches by default and half-applied a failing one. Switch validation on, check whether your library applies patches atomically, and keep `PUT` for everything that is not hot.
