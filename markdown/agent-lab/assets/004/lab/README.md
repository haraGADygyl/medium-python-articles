# The agent-friendly Python lab

Does an agent keep a project's rules better when they are part of the language? Files for
article 004.

- `pact_src/pact/`: the prototype (decorators, the clause syntax, the static checker).
  `dialect/sitecustomize.py` makes a normal Python 3.12 run files written in the syntax.
- `master/`: the marina program, written once in the dialect. `harness/build_arms.py` writes the
  six copies in `repos/`.
- `harness/tasks.py`: the change requests. `tasks/`: their hidden tests.
- `harness/verify.py`: proves tasks and grader with reference solutions, no model calls.
- `harness/run.py`: runs Claude Code headless on your own subscription. `report.py` prints the
  tables, `replay.py RUN_ID` rebuilds what a run left behind.
- `runs/`: 477 graded runs (transcript, diff, final message, verdict); `_calibration*` are the
  rounds before the tasks were final. `report.txt` and `analysis.txt` hold the numbers.

    cd harness && python3 verify.py && python3 report.py
