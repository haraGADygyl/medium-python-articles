# Lab 006: does giving Claude Code a deadline work?

One prompt, five endings. Everything else is identical.

| condition | added to the prompt |
|---|---|
| `none` | nothing |
| `tight` | `Finish this in N minutes.`, N = half the normal time |
| `loose` | the same sentence, N = three times the normal time |
| `quick` | `Finish this as quickly as you can.` |
| `clock` | `tight`, plus a hook that reports elapsed time after every tool call |

N is frozen in `deadlines.json`, per model and project, from three untimed pilot runs. Pilot runs
(`runs/_pilot/`) are never counted in the results.

**Tasks:** the four projects of lab `003` (`ember`, `stash`, `tally`, `transit`), in their final
version, built from scratch in Python in one session. Hidden cases, references, grader and
benchmark are read from `../../003/lab/`. `specs/` holds 003's final READMEs without their "new in
this version" wording; `harness/make_specs.py --diff` lists every edit.

**Models:** Sonnet 5.6, Opus 5.6 and Fable 5.2, all with `--effort high`, through the Claude Code
subscription (`claude -p`). Dollar figures are Claude Code's own estimate, not a bill.

**Follow-up** (`runs/_followup/`, 24 runs, designed after the grid): `tight` plus one sentence that
states the input size, on `stash` and `transit`.

**Random cases:** `harness/fuzz/` holds one generator per project. `fuzz_check.py` compares every
finished program with 003's reference; `fuzz/disputed.json` lists the cases left out because the
README supports two answers.

**Results:** `report.txt`, `report-followup.txt` and the notes in `analysis.txt`.

## Run it

```bash
cd harness
python verify.py                                                 # no model calls, about a minute
python smoke.py                                                  # three tiny model calls
python run.py --pilot --conditions none --repeats 3 --limit 36
python deadlines.py
python run.py --pilot --conditions tight --repeats 1 --limit 12
python run.py --limit 240                                        # resumable
python benchmark.py                                              # one at a time, idle machine
python fuzz_check.py stash --cases 1000 --runs                   # also tally, ember; transit 3000
python replay.py
python run.py --conditions scale --projects stash transit --limit 24
python benchmark.py --followup --project stash transit
python followup.py --save
python analyze.py --save
```

## Files per run (`runs/<model>-<condition>-<project>-r<n>/`)

- `meta.json`: settings, time, tokens, timeline measures and the grade, case by case
- `transcript.jsonl.gz`: every event, with `_t` = seconds since the start
- `snapshots.json.gz`: the Python files each time they changed
- `replay.json`: hidden cases passed by each of those versions
- `fuzz.json`: random cases where it disagrees with the reference
- `bench.json`, `diff.patch`, `final.txt`, `repo.tar.gz`
