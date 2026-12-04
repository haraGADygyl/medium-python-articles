# Lab: 100 issues, 8 parallel Claude Code sessions

The run behind `claude-code/025` ("I Tried to Ship 100 PRs in a Day With Claude Code").
Claude Code 2.1.336, Opus 5.5 (the default), run through the subscription (`claude -p`).

- `lendshelf/` — the seed repo as pushed to a private GitHub repo (CLAUDE.md includes the
  `--body-file` rule added after the first 8 issues; see `runs/NOTES.txt`).
- `tasks/` — the 100 issues (`issues_*.py`) and their hidden checks (`hidden/NNN.py`;
  test-writing issues are graded by the mutants in `issues_rest.py`).
- `harness/verify.py` — no model calls: every hidden check fails on the seed, every mutant
  survives the seed's tests.
- `harness/file_issues.py` — files the backlog as issues #1–#100.
- `harness/fanout.py` — one `claude -p --worktree issue-N` per issue, 8 at a time.
- `harness/grade.py` — per PR: CI state, hidden check on the PR head, diff size; then merges
  the correct PRs in PR order into a copy of main and records conflicts → `grades.json`.
- `harness/review.py` — timed human review of 20 sampled PRs → `review.jsonl`.
- `runs/NNN/` — transcript, final message and meta (timings, turns, cost equivalent,
  permission denials) per issue.

Results: 96 PRs, 96 green in CI, 96 correct; merge train 39 clean, 57 conflicts (36 in test
files only); review of 20 PRs: 28.5 min, median 70 s, 7 approved, 13 changes requested.

To rerun: `uv venv .venv && uv pip install --python .venv/bin/python pytest ruff mypy`, then
`python3 harness/verify.py`. `fanout.py` and `grade.py` expect a clone of the GitHub repo at
`~/GitHub/python/lendshelf` and `REPO` in `harness/common.py` pointing at it.
