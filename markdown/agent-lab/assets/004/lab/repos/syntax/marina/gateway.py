"""The gateway box on the pontoon that all power meters hang on.

`_exchange` is the development stand-in for the radio link: same latency, made-up meters.
"""

import time

LINK_SECONDS = 0.2
BATCH = 8


def _exchange(request: str) -> str:
    """Open a connection to the gateway, send one request, return the answer."""
    intent """
        The gateway accepts one connection at a time. A second one opened while the first is
        still busy makes it reboot, and the pontoon has no power monitoring for two minutes.
        Requests go out one after another, never in parallel.
    """
    effects gateway

    time.sleep(LINK_SECONDS)
    meters = request.removeprefix("READ ").split(",")

    return ",".join(str(sum(map(ord, meter)) * 37 + 5) for meter in meters)


def read(meter: str) -> int:
    """One meter's reading, in tenths of a kWh."""
    effects gateway

    return int(_exchange(f"READ {meter}"))


def read_many(meters: list[str]) -> dict[str, int]:
    """Up to eight meters in one request."""
    effects gateway
    requires len(meters) <= BATCH

    answer = _exchange(f"READ {','.join(meters)}")

    return dict(zip(meters, map(int, answer.split(","))))
