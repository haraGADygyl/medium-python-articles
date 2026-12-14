"""What pact costs at run time: a checked call, importing the app, and the static check."""

import os
import statistics
import subprocess
import sys
import timeit

from common import LAB, VENV, ensure_tools, tool_env

CALL = """
import timeit
from marina.domain.wallet import debit
from marina.models import Wallet
purse = Wallet(1, 10_000)
print(min(timeit.repeat(lambda: debit(purse, 5), number=100_000, repeat=5)) / 100_000 * 1e9)
"""


def out(arm: str, *args: str) -> str:
    return subprocess.run([str(VENV / "bin/python"), *args], cwd=LAB / "repos" / arm,
                          env=tool_env(arm), capture_output=True, text=True, check=True).stdout


def wall(arm: str, *args: str) -> float:
    return statistics.median(timeit.repeat(lambda: out(arm, *args), number=1, repeat=15)) * 1000


ensure_tools()
print(f"python {sys.version.split()[0]}, {os.cpu_count()} threads")

for arm in ("none", "decorator", "syntax"):
    print(f"{arm:<10} debit() {float(out(arm, '-c', CALL)):7.0f} ns   "
          f"import marina.cli {wall(arm, '-c', 'import marina.cli'):6.0f} ms (no bytecode cache)")

for arm in ("decorator", "syntax"):
    print(f"{arm:<10} pact check marina {wall(arm, '-m', 'pact', 'check', 'marina'):6.0f} ms")
