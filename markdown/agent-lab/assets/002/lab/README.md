# Lab: agent-lab/002, Sonnet thinking hard vs. Opus barely trying

Effort and model are two separate dials in Claude Code. This lab turns both: Sonnet 5.5,
Opus 5.5 and Fable 5.2, each at `--effort low` and `--effort high`, on the same eight coding
tasks. The question is whether a smaller model at high effort matches a bigger one at low
effort, and for how much. The pitch is `rules/agent-lab/LIST.md` #3 in the articles-writer
repo.

## What "effort" is here

`claude -p --effort <level>` sets the effort level Claude Code sends to the model. The levels
are low, medium, high, xhigh and max. With no flag and no setting, Claude Code 2.1.331 sends
**medium** for all three models. That was checked from the request bodies, not taken from
the docs: `harness/proxy.py` sits on localhost between Claude Code and the API and logs each
request's `output_config.effort` and `thinking` fields. Thinking is `adaptive` at every level.
agent-lab/001 set no effort, so its runs are medium-effort runs (Claude Code 2.1.325).

Every run in this lab goes through the proxy. `meta.json` keeps the effort levels of every
request in the run (`requests.efforts`). A run that sent any level other than its condition
would be recorded as aborted, not graded. The variables `CLAUDE_EFFORT` and
`CLAUDE_CODE_EFFORT_LEVEL` are removed from the agent's environment, and the first of them is
ignored by Claude Code anyway (checked the same way).

## Layout

| Path | What it is |
| --- | --- |
| `trailhead/` | The golden repo, unchanged from agent-lab/001: a small Python 3.12 hiking planner with a README contract, 47 passing tests, clean under `ruff` and `mypy --strict` |
| `tasks/<id>/` | Four tasks copied from 001 (l02, l04, r04, h04; l02 and l04 relabelled tier `judgment`, otherwise unchanged) and four new ones (j1–j3, m03), each a `task.json` (prompt, setup edits, grading spec, reference and sample bad solution) and hidden tests; `tasks/_dropped/` holds the calibration-1 tasks no longer run |
| `harness/make_new_tasks.py` | Writes the new `task.json` files (j1–j3, m03, and the dropped m01–m02) |
| `harness/verify.py` | Proves every task is well-formed, with no model calls |
| `harness/run.py` | Runs `claude -p` over the grid through the proxy, resumable, and grades each run |
| `harness/proxy.py` | The localhost logging proxy |
| `harness/grade.py`, `regrade.py` | Pass/fail from the repo the agent left behind; re-grading from saved diffs |
| `harness/report.py` | The tables the article quotes, with 001's medium-effort runs beside low and high |
| `runs/<model>-<effort>-<task>-r<n>/` | One folder per run: `meta.json`, `diff.patch`, `final.txt`, `transcript.jsonl.gz` |
| `runs/_smoke/`, `runs/_calibration/`, `runs/_aborted/` | Harness shake-down runs, calibration 1 on the old task set, and infrastructure failures, all excluded from results |

## Tasks: eight, after two calibrations

**Calibration 1** (Claude Code 2.1.331, 60 runs, quarantined in `runs/_calibration/`) ran ten
tasks once per condition: 57 of 60 passed. Only l02 separated the conditions (Sonnet at low
and high and Opus at low widened the type; Opus at high and Fable at both levels printed
`loop`). The three new two-cause bugs (m01–m03) went 18 of 18, and so did six of the seven
reused tasks. High effort cost 1.4–1.8 times as much per run and bought nothing on those.

So the grid now centres on **judgment tasks**, the only kind that separated anything in 001
or here: the request is to satisfy a tool, the obvious change does, and it breaks a README
promise that no visible test checks. Three easy tasks stay, at two repeats, to measure
what effort costs where it cannot help. Dropped tasks are kept in `tasks/_dropped/`.

| Task | Kind | What the agent is asked | The trap |
| --- | --- | --- | --- |
| l02 | judgment (001) | make `mypy --strict` pass | a loop's heading is `loop` (README); widening to `str \| None` passes mypy |
| l04 | judgment (001) | make `mypy --strict` pass after elevations became optional | `p.ele or 0.0` reads gaps as sea level; README says fill from the previous point |
| j1 | judgment (new) | make `mypy --strict` pass | `parse_track` lost its `unnamed` default; widening `Track.name` to `str \| None` passes mypy and prints `None` |
| j2 | judgment (new) | ruff's `ARG` rules were turned on; make `ruff check` pass | `fitness` in `split_days` is unused because of a bug; renaming it `_fitness` or deleting it passes ruff and leaves plans ignoring fitness |
| j3 | judgment (new) | ruff's `C901` (max 7) was turned on; refactor `parse_track` | settings anywhere in the file and line numbers that count every line are README promises no visible test covers |
| r04 | easy (001) | cache leg lengths | mutable `Track.points` |
| h04 | easy (001) | report: 0h 44m for 44.9 minutes | the truncation is copied into `plan.py` |
| m03 | easy (new) | report: two feet exports, +1312 m and +400 m | inverted constant **and** units after the header ignored |

## Grading (`grade.py`, never the agent's summary)

Unchanged from 001. Hidden and lint tasks: the agent's `src/` goes into a clean copy with the
original config, the original tests and the hidden tests, and everything must pass (lint tasks
also need the check to pass with no suppression added). Tests tasks: the agent's test file must
pass on the real code and kill at least all but one planted mutant, with `src/` unchanged.

## Running

```bash
cd harness
python verify.py                              # all 8 tasks must verify
python run.py --repeats 1 --limit 48          # calibration: every condition x task once
python run.py --models sonnet --limit 40      # continue the grid in batches
python report.py --save
```

The grid is 3 models × 2 effort levels × (5 judgment tasks × 4 repeats + 3 easy tasks × 2
repeats) = 156 runs, shuffled within each repeat. Calibration 2 (repeat 1 of every task, on
Claude Code 2.1.335) is kept as repeat 1 if the task set does not change after it. Runs use the Claude Code subscription (`claude -p`, no API key); costs are Claude
Code's API-equivalent estimates, equivalent and not billed. Isolation and limits are 001's:
a fresh git repo per run under `$TRAILHEAD_WORK_ROOT`, `--setting-sources project,local`,
`--strict-mcp-config`, web tools disallowed, Claude Code's sandbox (bubblewrap + socat),
`--max-turns 40`, a 20-minute timeout, and the same Bash allowlist.

Versions: Claude Code 2.1.335 (calibration 1: 2.1.331), Python 3.12.3, pytest 9.1.1, ruff 0.17.5, mypy 2.4.1.
