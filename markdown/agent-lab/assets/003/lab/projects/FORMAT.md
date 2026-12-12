# Project format

Every project in this lab is a small command-line program that an agent builds from scratch,
three times over: in Python 3.12, in Python 3.12 that must pass `mypy --strict`, and in Rust
(stable, edition 2024). All three are graded by **one language-neutral black-box suite**: the
grader runs the built program with arguments, standard input and files, and compares standard
output and the exit code. So a project's contract must be exact about output, and must not
lean on either language (no "raise ValueError", no "panic", no Python or Rust formatting
quirks: every number format, ordering and tie-break is spelled out).

Standard library only, in every arm. The agent has no network.

## Two phases

- **Phase 1 (greenfield):** the agent gets `spec/` (README.md + examples/) and an empty
  language skeleton, and builds the program.
- **Phase 2 (change request):** a fresh agent session gets the phase-1 result with `spec2/`
  laid over it (an extended README.md, extra examples) and adds one **cross-cutting** feature:
  one that touches the parser, the data model and several existing commands, so a careless
  change breaks old behaviour. **Every phase-1 hidden case must still pass unchanged under the
  phase-2 contract**, so phase-1 cases double as regression tests.

## Layout

```
projects/<id>/
  project.json         {"id", "binary", "title", "summary", "change_summary"}
  spec/README.md       the phase-1 contract handed to the agent (800–1500 words)
  spec/examples/*.json visible examples (8–12), same schema as hidden cases
  spec2/README.md      the full phase-2 contract (phase-1 text + the new section(s), marked "New in this version")
  spec2/examples/*.json  extra visible examples for the new feature (4–8); phase-1 examples are kept
  cases/phase1/*.json  hidden cases for phase 1 (50–80)
  cases/phase2/*.json  hidden cases for the new feature (30–50)
  reference/phase1/main.py   reference implementation of spec/README.md
  reference/phase2/main.py   reference implementation of spec2/README.md
  bad/phase1/<name>/main.py  sample bad solutions (3–6): plausible bugs an agent might ship
  bad/phase2/<name>/main.py  sample bad phase-2 solutions (3–6), including at least one regression
  bench/make_input.py  writes the large benchmark input deterministically (argument: output dir)
  bench/bench.json     {"args": [...], "stdin": "<file name or null>"}: how to run the benchmark
```

### Case schema (examples and hidden cases)

```json
{
  "name": "rounding-half-even",
  "category": "money",
  "args": ["check", "journal.txt"],
  "stdin": null,
  "files": {"journal.txt": "2026-01-05 Lunch\n  expenses:food  12.50 EUR\n  assets:cash\n"},
  "stdout": "ok: 1 transaction\n",
  "exit": 0,
  "stderr_prefix": null
}
```

- `args`: the program's arguments (not the program name). Paths are relative to the working
  directory, which contains exactly `files`.
- `stdin`: text or null (null means empty standard input).
- `stdout`: the exact expected standard output, including the final newline.
- `exit`: the expected exit code.
- `stderr_prefix`: when not null, standard error must start with this text. Use it for error
  cases, and keep it to a stable prefix (for example `"error: line 7:"`), never a full message,
  so wording differences are not graded.
- `category`: a short label for the rule the case covers; reports group by it. Use
  `"robustness"` for malformed input that must produce a clean error.
- Optional `"steps"`: a list of `{args, stdin, stdout, exit, stderr_prefix}` run in order in the
  same working directory (for save-then-load cases). When present, the top-level fields other
  than `name`, `category` and `files` are ignored.

A case passes when stdout matches exactly, the exit code matches, and the stderr prefix (if
any) matches. Separately, any run whose stderr contains `Traceback (most recent call last)` or
`panicked at` is recorded as a **crash**, whatever the case expected.

## Rules for the contract

1. **Exact output.** Every line format, number format (separators, decimals, signs), sort
   order and tie-break is specified, and shown in at least one visible example.
2. **Errors**: one line on standard error that starts with a fixed, specified prefix that
   includes the location (for example `error: line 7: ` or `error: 3:12: `), exit code 1 (or
   another specified code). The rest of the message is free text.
3. **Traps belong in the contract, not in hiding.** Every hidden case follows from a sentence
   in the README. A trap is a rule that a quick implementation gets wrong in some language:
   exact decimal money, half-even rounding, 64-bit overflow (Python integers do not overflow;
   Rust release builds wrap silently), truncating vs. flooring division, recursion depth,
   tie-breaking, quoting and escapes, empty input, Unicode. Spread traps so neither language
   is favoured by construction.
4. **Visible examples are a sample**, not the suite: they show every output format and a few
   rules; hidden cases cover every rule in the README, several cases per rule, plus robustness.
5. **Sample bad solutions** pass every visible example and fail at least one hidden case each.
   They model real mistakes (floats for money, wrong rounding mode, a missed rule, a phase-2
   change that breaks a phase-1 command), not sabotage.
6. **Reference implementations**: Python 3.12, standard library only, fully typed, clean under
   `mypy --strict`, invoked as `python3 main.py ARGS`. The phase-1 reference passes every
   phase-1 case; the phase-2 reference passes every phase-1 and phase-2 case.
7. **Benchmark**: an input big enough that the Python reference takes roughly 2–10 seconds,
   generated deterministically (fixed seed). The reference's output on it is the expected
   output; the grader checks the agent's output against it as well as timing it.

`harness/verify.py` checks all of this with no model calls.

## The maintenance chain (phases 3–6, added after calibration)

Calibration (24 runs) passed every hidden case in every language, Haiku included, with no
compile errors: one change request on a ~400-line program does not separate anything. So each
project gets **five change requests in a row** (phases 2–6), each run by a fresh agent session
that sees only the code the previous phase left and the README of its own phase. The code
grows to 1.5–3k lines, and regressions can accumulate.

```
projects/<id>/
  specN/README.md              full contract at phase N; only phase N's sections carry
                               "New in this version" (remove the marker from older sections)
  specN/examples/*.json        new or replaced visible examples (4–8)
  specN/REMOVE_EXAMPLES.txt    optional: example file names that no longer hold, one per line
  cases/phaseN/*.json          new hidden cases (25–45)
  cases/phaseN/SUPERSEDES.txt  optional: earlier hidden cases (`phase1/name`, `phase3/name`) that
                               no longer hold because phase N changed the behaviour they test
  reference/phaseN/main.py     reference implementation of specN/README.md
  bad/phaseN/<name>/main.py    3–6 plausible bad solutions, at least one a regression
```

Rules for change requests 2–5 (phases 3–6):

1. **Cross-cutting and substantial**: each one touches the parser, the data model and several
   existing commands, and adds roughly 100–300 lines to the reference.
2. **At least one of the four changes existing behaviour** instead of only adding: the kind of
   change a product owner asks for ("negative amounts in parentheses", "the tie-break now
   prefers fewer transfers"). The cases it invalidates go in `SUPERSEDES.txt`, with
   replacement cases in `cases/phaseN/`, and the README says plainly what changed. This is the
   change that tests whether the next agent finds every place the old behaviour lived.
3. Every case valid at phase N follows from `specN/README.md`; `verify.py` checks every phase.
4. The benchmark runs the last phase's programs with the last reference: keep
   `bench/make_input.py` valid under the final contract (adjust it if a change breaks it).
