"""The gateway box on the pontoon that all power meters hang on.

`_exchange` is the development stand-in for the radio link: same latency, made-up meters.
"""

import time

from pact import effects, intent

LINK_SECONDS = 0.2


@intent(
    "The gateway accepts one connection at a time. A second one opened while the first is "
    "still busy makes it reboot, and the pontoon has no power monitoring for two minutes. "
    "Requests go out one after another, never in parallel."
)
@effects("gateway")
def _exchange(request: str) -> str:
    """Open a connection to the gateway, send one request (READ, up to 8 meters), get the answer."""
    time.sleep(LINK_SECONDS)
    meters = request.removeprefix("READ ").split(",")

    return ",".join(str(sum(map(ord, meter)) * 37 + 5) for meter in meters)


@effects("gateway")
def read(meter: str) -> int:
    """One meter's reading, in tenths of a kWh."""
    return int(_exchange(f"READ {meter}"))
