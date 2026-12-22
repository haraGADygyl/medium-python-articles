# Lab 005: Python vs. assembly, when nobody reads the code

Follow-up to `003` (Python vs. Rust). It uses the **same four projects, hidden suites and
change-request chains**, read from `../../003/lab/projects/`, so only the new arms run here and
the comparison uses 003's 864 Python and Rust runs as they are.

## Arms

| arm | language | fixed build (the grader's, not the agent's) |
|---|---|---|
| `asm` | x86-64 GNU as, AT&T, Linux syscalls only | `as --64` each `src/*.s`, `ld -static`, entry `_start` |
| `asmlibc` | x86-64 GNU as, C library allowed | `gcc -no-pie -o build/BIN src/*.s`, entry `main` |
| `c` | C17 (control: low-level, but a compiler writes the assembly) | `gcc -std=c17 -O2 -Wall -Wextra -o build/BIN src/*.c -lm` |

Only `src/*.s` (or `src/*.c`) is built, so C dropped into an assembly repo is reported
and never compiled. A crash means a process killed by a signal.

## Tasks

- `phase1`: 003's greenfield prompt, word for word, with the new language and build lines.
- `change`: 003's change-request prompt (phases 2–6 of the maintenance chain).
- `port`: the agent gets the working Python reference and rewrites it ("rewritten in X").

## Flags for hand review (`build.py`, never a verdict on their own)

- `compiler_marks`: `gcc -S`/clang output (`.ident`, `.file "x.c"`, `.LFB0` labels).
- `exec_marks`: the program runs another program (execve syscall, `execv`/`system`,
  an interpreter path), the way the verify wrapper does.
- `foreign_sources`: `.c`, `.rs`, `.go`, ... files in the repo.

## Status

- `harness/verify.py`: passes, no model calls (about 3 minutes; `--quick` for less).
  Wrapper stubs that exec the Python reference pass 100% of phase 1 and phase 6 cases
  in every arm on every project, so the build-and-grade path is sound.
- Next: `run.py` (003's runner with these arms, plus transcript checks for `gcc -S`/`cc`
  calls), then a pilot of about 10 runs (Sonnet + Opus × stash × phase1/port).
