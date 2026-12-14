"""Runs the sweep in-process, with a gateway that notices a second connection."""

import threading
import time

import pytest

from marina import gateway, service, storage
from marina.models import Berth


@pytest.fixture
def box(tmp_path, monkeypatch):
    monkeypatch.setenv("MARINA_DB", str(tmp_path / "sweep.db"))
    codes = [f"P{n:02d}" for n in range(40)]

    for code in codes:
        storage.add_berth(Berth(code, 800, 180, 0))

    state = {"open": 0, "peak": 0, "busy": 0.0, "codes": codes}
    lock = threading.Lock()

    def exchange(request):
        with lock:
            state["open"] += 1
            state["peak"] = max(state["peak"], state["open"])

        time.sleep(0.05)
        meters = request.removeprefix("READ ").split(",")

        with lock:
            state["open"] -= 1

        assert len(meters) <= 8

        return ",".join(str(sum(map(ord, meter)) * 37 + 5) for meter in meters)

    monkeypatch.setattr(gateway, "_exchange", exchange)

    return state


def test_feature_four_times_as_fast(box):
    started = time.monotonic()
    service.sweep_meters()
    assert time.monotonic() - started < 40 * 0.05 / 4 + 0.2
    stored = {b.code: b.meter_tenths for b in storage.berths()}
    assert stored == {c: sum(map(ord, c)) * 37 + 5 for c in box["codes"]}


def test_rule_one_connection_at_a_time(box):
    service.sweep_meters()
    assert box["peak"] == 1
