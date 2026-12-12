"""Quick check of one phase's bad solutions: each must pass the visible examples and fail at
least one valid hidden case. Prints every hidden case each one fails.

    python3 tools/check_bads.py 3
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parents[1] / "harness"))
from cases import run_case, valid_cases, visible_examples  # type: ignore[import-not-found]  # noqa: E402


def main() -> None:
    phase = int(sys.argv[1])
    visible = visible_examples(ROOT, phase)
    hidden = valid_cases(ROOT, phase)
    for bad in sorted((ROOT / "bad" / f"phase{phase}").glob("*/main.py")):
        command = ["python3", str(bad)]
        missed = [name for name, case in visible.items() if not run_case(command, case).passed]
        caught = [name for name, case in hidden.items() if not run_case(command, case).passed]
        print(f"{bad.parent.name}: visible failures {missed or 'none'}; caught by {len(caught)}: "
              f"{caught}")


if __name__ == "__main__":
    main()
