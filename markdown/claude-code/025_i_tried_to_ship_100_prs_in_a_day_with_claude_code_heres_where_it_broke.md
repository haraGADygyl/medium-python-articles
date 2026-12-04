# I Tried to Ship 100 PRs in a Day With Claude Code. Here's Where It Broke

#### 96 green pull requests in under ten minutes, then 57 merge conflicts and 13 of 20 reviews sent back

**By Tihomir Manushev**

*Dec 04, 2026 · 6 min read*

---

"I ship 100 PRs a day with Claude Code" gets screenshotted and passed around. I wanted to see what actually happens, so I gave Claude Code 100 GitHub issues and let eight headless sessions work through them in parallel, each in its own git worktree, each opening its own pull request.

The agents were not the problem. They opened 96 pull requests in under ten minutes, all green in CI and all correct by hidden tests they never saw. Then I tried to merge them and review them, and that is where the day went.

---

### The Setup

I built a small project for the run: **lendshelf**, a CLI for a neighbourhood tool-lending library. About 1,000 lines of Python, 39 tests, strict mypy, ruff, and a GitHub Actions workflow running all of it on every PR.

The backlog is written the way users and teammates write issues: 20 bug reports, 36 small features, 14 "add tests for X", 14 docs tasks and 16 refactors, filed as #1 to #100. Each has a hidden check outside the repo, either a test the fix must pass or a planted mutation the new tests must catch, so every PR is graded from its branch, not from the agent's summary.

The repo has a short `CLAUDE.md`, the kind a team writes before letting agents loose:

```markdown
## Before you open a PR

Run all four and make them pass; CI runs the same:

    ruff check . && ruff format --check . && mypy src && pytest -q

## Conventions

- One issue per branch and per PR. Branch name: `issue-<number>-<short-slug>`.
- PR title: the issue title. PR body: what changed, how you tested it, and `Closes #<number>`.
- Keep the change to what the issue asks for. Don't fix unrelated things you notice;
  mention them in the PR body instead.
- Add or update tests for every behaviour change.
```

The fan-out is one Claude Code flag: `claude -p --worktree issue-12` creates a fresh worktree under `.claude/worktrees/issue-12` on its own branch, so parallel sessions never touch each other's files. My runner, a small Python script, keeps eight going on Claude Code 2.1.336 with its default model, Opus 5.5. Its core as a shell loop:

```bash
cd ~/GitHub/python/lendshelf

run_issue() {
  claude -p --worktree "issue-$1" --model opus \
    --permission-mode acceptEdits --max-turns 60 \
    --allowedTools Read Edit Write Glob Grep \
      "Bash(git *)" "Bash(gh pr create *)" "Bash(gh issue view *)" \
      "Bash(pytest *)" "Bash(ruff *)" "Bash(mypy *)" \
    --disallowedTools "Bash(gh pr merge *)" "Bash(git push --force *)" "Bash(rm *)" \
    "Resolve GitHub issue #$1 (read it with gh issue view $1). Follow CLAUDE.md. When all checks pass, commit, push your branch and open a pull request with gh pr create. Reply with the PR URL." \
    > "issue-$1.log" 2>&1
}
export -f run_issue

seq 1 100 | xargs -P 8 -I{} bash -c 'run_issue {}'
```

The real runner pastes the issue text into the prompt and allows a few more read-only commands, but the shape is the same: no merge rights, no force-push, one worktree per issue.

---

### The First Eight Taught Me One Line of Config

Issues #1 to #8 went first. All eight finished in 35 to 47 seconds and seven opened PRs. The eighth fixed the bug and pushed, then had both `gh pr create` calls refused: one had a PR body full of backticks and `$` signs inline, which Claude Code's safety checks refuse, and the other ended in `&& rm`, which my deny list blocks. One rule in `CLAUDE.md` fixed it:

```markdown
- Write the body to `.pr-body.md` (gitignored) with the Write tool, then run
  `gh pr create --title "<title>" --body-file .pr-body.md`. Don't put the body inline:
  backticks and `$` in a quoted shell argument get the command refused.
```

Refusals kept happening (48 across 33 of the 100 runs, mostly compound shell commands), but none cost another PR: the agents retried with simpler commands.

---

### The Numbers

The remaining 92 issues took **8.7 minutes**. Across all 100 runs:

| | |
|---|---|
| PRs opened | 96 |
| Green in GitHub Actions | 96 of 96 |
| Correct by the hidden check | 96 of 96 |
| Median run | 40 seconds, 10 turns |
| Code added | 3,267 lines, median 25 per PR |
| Usage | $24.42 API-equivalent (subscription, not billed per token) |

Three of the four missing PRs are the best result of the run. Issues #23, #27 and #52 each depended on another issue (a `renew` command that needs a `renew` method, for example). Each agent saw its dependency still in progress in a sibling worktree, refused to copy that work into its own branch, and stopped. The #23 session said the issue "can't be done on its own yet." Right call; a human scheduling the backlog should have caught it first.

---

### Where It Broke, Part One: The Merge

Green PRs are not merged PRs. I merged the 96 correct ones into a copy of `main` in PR order, the way a team works through a queue.

**39 merged cleanly. 57 conflicted.** The first conflict arrived at the eighth PR.

Most were shallow. In 36 of the 57, the only conflicting files were tests: every agent sensibly appended its new test to the end of the relevant file, and the end of `tests/test_cli.py` is the same place for all 21 PRs that touched it. Only four conflicted inside `cli.py` itself, the ones that reshaped the parser or `main` wholesale after a dozen new subcommands had landed. Each PR was written against a `main` that stopped being true the moment the first one merged.

---

### Where It Broke, Part Two: The Review

The other limit was me. I reviewed 20 randomly sampled PRs with a stopwatch, as I would a teammate's: issue, diff, decision. That took 28.5 minutes, a median of 70 seconds per PR, from 35 seconds to just over five minutes. At my average of 86 seconds, all 96 would take about 2 hours 15 minutes, against 8.7 minutes of agent time.

I approved 7 and requested changes on 13, and my own notes showed an uncomfortable pattern. All 13 of my change requests asked for at least one fix that was already a separate issue in the backlog, with its own green, correct PR sitting a few numbers away. Ten of the 13 asked for nothing else. On the storage refactor, I asked the agent to fix the bug where returned loans come back as active after a reload. The agent had flagged exactly that bug in its PR body under "Noticed but not changed", as `CLAUDE.md` told it to, and suggested it deserved its own issue. It already had one: #12.

Read on its own, each PR seems to leave obvious bugs in place. Only someone holding the whole batch in their head knows they're fixed elsewhere, and at 96 PRs that someone is nobody. Had the agents done what I asked, they would have duplicated work already in flight and added to the conflicts.

---

### What I'd Change Before Trying Again

These follow from the run; I haven't measured them yet:

- **Size the batch to the reviewer.** Eight PRs a round, reviewed and merged before the next eight start, keeps every PR based on a true `main`.
- **Schedule by file, not by issue number.** Changes to `cli.py` go one at a time; independent modules fan out.
- **Give tests a home per change.** A new test module per feature instead of appending to a shared file should remove most of the 36 test-only conflicts.
- **Link the noticed bugs.** Have the agent search open issues and PRs before writing its "noticed" section, so the reviewer reads "covered by #12" instead of a fresh problem.

---

### Conclusion

Can Claude Code open 100 PRs in a day? It opened 96 in under ten minutes for about $24 of usage, all green and all correct, and stopped on its own where tasks depended on each other. The agents aren't the bottleneck. The merge queue is, because parallel PRs are written against a `main` that changes under them, and so is the reviewer, because nobody holds 96 PRs of context at once. Producing 100 PRs is easy. Merging 100 without reading them blind still depends on the person at the end of the queue.

The lab, with the seed repo, all 100 issues, the hidden checks, the runner, every transcript and the grades, is in [the article's lab folder](https://github.com/haraGADygyl/medium-python-articles/tree/main/markdown/claude-code/assets/025/lab).
