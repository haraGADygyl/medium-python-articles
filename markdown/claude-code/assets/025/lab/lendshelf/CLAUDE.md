# lendshelf

A command-line tool for running a neighbourhood tool-lending library. Python 3.12, no
runtime dependencies. Source in `src/lendshelf/`, tests in `tests/`.

## Before you open a PR

Run all four and make them pass; CI runs the same:

```bash
ruff check . && ruff format --check . && mypy src && pytest -q
```

## Conventions

- One issue per branch and per PR. Branch name: `issue-<number>-<short-slug>`.
- PR title: the issue title. PR body: what changed, how you tested it, and `Closes #<number>`.
  Write the body to `.pr-body.md` (gitignored) with the Write tool, then run
  `gh pr create --title "<title>" --body-file .pr-body.md`. Don't put the body inline:
  backticks and `$` in a quoted shell argument get the command refused.
- Keep the change to what the issue asks for. Don't fix unrelated things you notice;
  mention them in the PR body instead.
- Add or update tests for every behaviour change.
- Money is integer cents everywhere; format only at the edges with `formatting.money`.
