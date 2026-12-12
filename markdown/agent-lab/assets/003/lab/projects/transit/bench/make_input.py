"""Write the transit benchmark input deterministically: python3 make_input.py OUT_DIR.

A 250 x 400 grid city (100,000 stops) under the final (phase 6) contract. Every row and every
column is a two-way line, so there are about 400,000 directed line links, plus 20,000 diagonal
walking links, 5,000 express links parallel to the rows, 300 closures, up to 500 interchange
times and five stops with no links. Minutes are in the tens of millions, so long routes total
well over 2^31. The queries are mostly local trips, some with their own start time (one as a
clock time), plus long ones and a few with no route.

The network has no timetables and no closures in time on purpose: with waiting possible, the
exact transfers-first tie-break keeps many partial routes per stop, and a 100,000-stop search
would take minutes in Python. Those rules are covered by the hidden cases instead.
"""

import random
import sys
from pathlib import Path

ROWS, COLS = 250, 400
SEED = 20261212


def stop(row: int, col: int) -> str:
    return f"s{row:03d}-{col:03d}"


def main() -> None:
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(SEED)
    lines: list[str] = []
    for row in range(ROWS):
        for col in range(COLS):
            name = f" Block {row} {col}" if rng.random() < 0.3 else ""
            lines.append(f"stop {stop(row, col)}{name}")
    for row in range(ROWS):
        for col in range(COLS - 1):
            lines.append(f"both {stop(row, col)} {stop(row, col + 1)} "
                         f"{rng.randint(12_000_000, 54_000_000)} R{row}")
    for col in range(COLS):
        for row in range(ROWS - 1):
            lines.append(f"both {stop(row, col)} {stop(row + 1, col)} "
                         f"{rng.randint(12_000_000, 54_000_000)} C{col}")
    for _ in range(20_000):
        row, col = rng.randrange(ROWS - 1), rng.randrange(COLS - 1)
        lines.append(f"link {stop(row, col)} {stop(row + 1, col + 1)} {rng.randint(36_000_000, 84_000_000)}")
    for _ in range(5_000):
        row, col = rng.randrange(ROWS), rng.randrange(COLS - 1)
        lines.append(f"link {stop(row, col)} {stop(row, col + 1)} {rng.randint(3_000_000, 20_000_000)} "
                     f"X{row % 7}")
    for _ in range(300):
        row, col = rng.randrange(ROWS - 1), rng.randrange(COLS)
        lines.append(f"close {stop(row, col)} {stop(row + 1, col)}")
    seen: set[str] = set()  # one interchange line per stop
    for _ in range(500):
        stop_id = stop(rng.randrange(ROWS), rng.randrange(COLS))
        minutes = rng.randint(0, 40_000_000)
        if stop_id not in seen:
            seen.add(stop_id)
            lines.append(f"interchange {stop_id} {minutes}")
    isolated = [f"lonely{i}" for i in range(5)]
    lines += [f"stop {name} Nowhere {i}" for i, name in enumerate(isolated)]
    lines.append("transfer 18000000")
    rng.shuffle(lines)
    (out / "network.txt").write_text("# benchmark city\n" + "\n".join(lines) + "\n")

    queries: list[str] = []
    for _ in range(150):
        row, col = rng.randrange(ROWS), rng.randrange(COLS)
        row2 = min(ROWS - 1, max(0, row + rng.randint(-12, 12)))
        col2 = min(COLS - 1, max(0, col + rng.randint(-12, 12)))
        when = f" {rng.randrange(1_000_000_000)}" if rng.random() < 0.3 else ""
        queries.append(f"{stop(row, col)} {stop(row2, col2)}{when}")
    for _ in range(4):
        queries.append(f"{stop(rng.randrange(ROWS), rng.randrange(COLS))} "
                       f"{stop(rng.randrange(ROWS), rng.randrange(COLS))}")
    queries.append(f"{isolated[0]} {stop(0, 0)}")
    queries.append(f"{stop(10, 10)} {isolated[1]}")
    queries.append(f"{isolated[2]} {isolated[2]} 12:00")
    rng.shuffle(queries)
    (out / "queries.txt").write_text("\n".join(queries) + "\n")


if __name__ == "__main__":
    main()
