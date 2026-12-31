# Lab 007: does mutation testing improve the code an agent writes?

Mutation testing makes small changes to the code (mutants) and checks that a test fails for each.
A mutant that survives points at something the tests don't check. This lab asks what happens to the
*code* when an agent works through the survivors: does it find the bugs that are already there, or
write tests that lock them in?

**Repo:** `toolshed/`, the back office of a tool library: four modules, a README that describes the
functions, and a members' handbook (`docs/handbook.md`) that holds the rules. Some rules apply to
several modules, such as "a day we are closed is never held against you". Agents never see this
correct version.

**Tasks:** one per module. The agent is asked for one new function and good tests for the whole
module. The module starts with four planted bugs that contradict the handbook, and a few weak tests
that pass with or without them:

- two `line` bugs: a line does the wrong thing, and surviving mutants change that line;
- two `missing` bugs: a handbook rule was never implemented, so there is no line to mutate.

| condition | added to the prompt |
|---|---|
| `baseline` | nothing |
| `coverage` | reach 100% branch coverage |
| `review` | compare the tests with the handbook and add what's missing |
| `mutation` | run `mutmut` and add tests until no mutants survive |
| `mutation_rules` | the same, taking every expected result from the handbook |

**Follow-ups**, designed after the grid (64 runs each): `rules`, the handbook sentence of
`mutation_rules` without mutmut, to tell the two parts apart; and `rules_fix`, the same plus "Where the
code disagrees with the handbook, fix the code."

The exact wording is in `harness/prompts.py`.

**Models:** Haiku 5.5, Sonnet 5.6, Opus 5.6 and Fable 5.2, all with `--effort high`, through the Claude
Code subscription. Dollar figures are Claude Code's own estimate, not a bill.

## How a run is graded

- **Code:** hidden tests, one per planted bug, plus the new function and everything that worked before.
- **Tests:** the agent's tests run against a correct module and against one with a single bug.
  Passes only with the bug: *locked in*. Fails only with the bug: *revealed*, also when the test is
  marked as an expected failure (`xfail`).
- **Noticed** means fixed in the code or revealed by a test. Agents often notice a bug, record it and
  leave the code alone, so noticing and fixing are counted separately. A bug that is only mentioned in
  the final message is flagged `needs_reading` and decided by hand.
- **Before or after mutmut:** `harness/before_mutmut.py` replays each mutation run up to the first real
  mutmut result and grades that version, to see which bugs were noticed only afterwards.
- **Test strength:** five faults per module that `mutmut` can't produce, and a `mutmut` score the
  harness measures itself, with ignore comments, changed settings and tests of known bugs removed
  (a strict `xfail` counts the mutant that fixes the bug as killed).
- Tests that agree with neither version, or only with several bugs at once, are listed for reading by
  hand. So is `mentioned`, a keyword search of the final message.

## Pilots

- `runs/_pilot1` (20 runs): the rules were in a README that called itself the contract, and agents
  noticed 79 of 80 bugs without help. `lab-as-run.tar.gz` in that folder is the lab at that point;
  its grades predate the `xfail` fix above.
- `runs/_pilot2` (20 runs): the rules moved to the handbook. Afterwards one ambiguous sentence got an
  example (how long the waiting list takes) and `needs_reading` was added; nothing else changed.

## Run it

```bash
cd harness
python make_tasks.py               # rewrites tasks/*/task.json
python verify.py                   # no model calls, under a minute; last output in ../verify.txt
python run.py --pilot              # 20 runs, saved in runs/_pilot2 and never counted
python run.py --conditions rules --limit 64   # first follow-up
python run.py --conditions rules_fix --limit 64
python run.py --limit 80           # the grid: 320 runs in four blocks of 80, resumable
```
