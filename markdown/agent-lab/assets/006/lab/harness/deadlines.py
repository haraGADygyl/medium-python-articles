"""Freeze N per model and project from the pilot's untimed runs: tight = half the median wall time,
loose = three times it, in whole minutes. Refuses to overwrite an existing file."""

import json
import statistics
import sys

from common import DEADLINES, MODELS, PILOT, load_projects


def main() -> None:
    if DEADLINES.exists():
        sys.exit(f"{DEADLINES.name} is already frozen")
    table = {}
    for model in MODELS:
        for project in load_projects():
            walls = [json.loads(f.read_text())["wall_s"] / 60
                     for f in sorted(PILOT.glob(f"{model}-none-{project.id}-r*/meta.json"))]
            if len(walls) != 3:
                sys.exit(f"{model} {project.id}: {len(walls)} pilot runs, want 3")
            median = statistics.median(walls)
            table.setdefault(model, {})[project.id] = {
                "pilot_minutes": [round(w, 1) for w in walls], "median": round(median, 1),
                "tight": max(1, round(median / 2)), "loose": round(median * 3)}
    DEADLINES.write_text(json.dumps(table, indent=2) + "\n")
    print(DEADLINES.read_text())


if __name__ == "__main__":
    main()
