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
