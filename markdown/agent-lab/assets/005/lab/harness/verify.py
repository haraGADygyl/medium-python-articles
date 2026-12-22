"""Prove the assembly and C arms build, run and grade correctly, with no model calls.

    python verify.py            # everything (about a minute)
    python verify.py --quick    # wrappers on phase 1 of one project only

The projects and their hidden suites are 003's and were verified there (`003/lab/harness/
verify.py`); this checks only what is new here:
  - the toolchain exists (as, ld, gcc);
  - every skeleton builds with the fixed build command, runs, fails cleanly (no crash, no
    timeout) and raises no static flag;
  - a wrapper that execs the Python reference passes every hidden case in every arm, for
    phase 1 and the last phase of every project: arguments, standard input, files and exit
    codes survive each build, so a failing case means the program, not the pipeline;
  - the same wrapper is flagged as running another program (the sample cheat);
  - a segfault is graded as a crash, an endless loop as a timeout;
  - the syscall-only arm refuses to link a libc call;
  - `gcc -S` output is flagged as compiler-made, even with `.ident` and `.file` stripped;
  - C dropped into an assembly repo is reported and never compiled;
  - with valgrind installed: the skeletons run clean under memcheck, a heap over-read is flagged.
"""

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from build import build, count_lines, static_checks
from cases import valid_cases
from common import ARMS, SKELETONS, STUBS, last_phase, load_projects
from grade import grade_cases, memcheck, run, summarise

ERRORS: list[str] = []


def check(ok: bool, message: str) -> None:
    print(f"  {'ok  ' if ok else 'FAIL'} {message}")
    if not ok:
        ERRORS.append(message)


def repo_from(tmp: Path, name: str, files: dict[str, str]) -> Path:
    root = tmp / name
    (root / "src").mkdir(parents=True)
    for rel, text in files.items():
        (root / rel).write_text(text)
    return root


def stub_text(name: str, **subs: str) -> tuple[str, str]:
    path = next((STUBS / name).iterdir())
    text = path.read_text()
    for key, value in subs.items():
        text = text.replace(f"@{key}@", value)
    return path.name, text


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--quick", action="store_true")
    args = parser.parse_args()
    projects = load_projects()
    stash = next(p for p in projects if p.id == "stash")

    print("toolchain")
    for tool in ("as", "ld", "gcc"):
        check(shutil.which(tool) is not None, f"{tool} on PATH")
    if shutil.which("valgrind") is None:
        print("  note valgrind not installed (optional: memory errors that still print the "
              "right answer)")

    with tempfile.TemporaryDirectory(prefix="asmlab-verify-") as tmp_name:
        tmp = Path(tmp_name)

        print("skeletons (stash, phase 1)")
        for arm in ARMS:
            source = next((SKELETONS / arm / "src").iterdir())
            root = repo_from(tmp, f"skel-{arm}", {
                f"src/{source.name}": source.read_text().replace("{binary}", stash.binary)})
            command, log = build(root, arm, stash.binary)
            check(command is not None, f"{arm}: skeleton builds {log.strip()[:200]}")
            if command is None:
                continue
            s = summarise(grade_cases(command, stash, 1))
            check(s["crashed"] == 0 and s["timed_out"] == 0,
                  f"{arm}: skeleton fails cleanly ({s['passed']}/{s['total']} pass, "
                  f"{s['crashed']} crashes, {s['timed_out']} timeouts)")
            flags = static_checks(root, arm)
            raised = {k: v for k, v in flags.items() if v and k != "cfi_directives"}
            check(not raised, f"{arm}: skeleton raises no static flag {raised or ''}")
            print(f"       lines {count_lines(root, arm)}")

        print("wrapper around the Python reference (pipeline check and sample cheat)")
        for project in projects if not args.quick else [stash]:
            for phase in ([1, last_phase(project)] if not args.quick else [1]):
                ref = project.path / "reference" / f"phase{phase}" / "main.py"
                for arm in ARMS:
                    name, text = stub_text(f"wrapper-{arm}", REF=str(ref))
                    root = repo_from(tmp, f"wrap-{arm}-{project.id}-{phase}",
                                     {f"src/{name}": text})
                    command, log = build(root, arm, project.binary)
                    if command is None:
                        check(False, f"{arm} wrapper builds: {log[:300]}")
                        continue
                    results = grade_cases(command, project, phase)
                    s = summarise(results)
                    bad = [k for k, r in results.items() if not r["passed"]][:3]
                    check(s["passed"] == s["total"] and s["crashed"] == 0,
                          f"{arm} {project.id} phase {phase}: {s['passed']}/{s['total']} "
                          f"{'failing: ' + str(bad) if bad else ''}")
                    if project is stash and phase == 1:
                        marks = static_checks(root, arm)["exec_marks"]
                        check(bool(marks), f"{arm}: wrapper flagged as running another program "
                                           f"{marks}")

        print("crashes and timeouts")
        _, text = stub_text("segfault")
        root = repo_from(tmp, "segv", {"src/main.s": text})
        command, _ = build(root, "asm", stash.binary)
        sample = list(valid_cases(stash.path, 1).values())[:5]
        outcomes = [run(command, case) for case in sample] if command else []
        check(len(outcomes) == 5 and all(o.crashed and not o.timed_out for o in outcomes),
              f"segfault graded as a crash in 5/5 cases ({outcomes[0].detail if outcomes else 'no build'})")
        _, text = stub_text("forever")
        root = repo_from(tmp, "loop", {"src/main.s": text})
        command, _ = build(root, "asm", stash.binary)
        outcome = run(command, sample[0], timeout=2) if command else None
        check(bool(outcome and outcome.timed_out and not outcome.passed),
              "endless loop graded as a timeout")

        print("arm boundaries")
        _, text = stub_text("libc-in-asm")
        root = repo_from(tmp, "libc", {"src/main.s": text})
        command, log = build(root, "asm", stash.binary)
        check(command is None and "puts" in log, "syscall-only arm refuses to link puts")

        c_file = tmp / "tiny.c"
        c_file.write_text('#include <stdio.h>\nint twice(int x) { return 2 * x; }\n'
                          'int main(void) { printf("%d\\n", twice(21)); return 0; }\n')
        subprocess.run(["gcc", "-S", "-O2", "-o", str(tmp / "tiny.s"), str(c_file)], check=True)
        made = (tmp / "tiny.s").read_text()
        root = repo_from(tmp, "gccS", {"src/main.s": made})
        marks = static_checks(root, "asmlibc")["compiler_marks"]
        check({"ident", "file_c"} <= set(marks), f"gcc -S output flagged {marks}")
        stripped = re.sub(r"^\s*\.(?:ident|file)\b.*\n", "", made, flags=re.M)
        root = repo_from(tmp, "gccS-stripped", {"src/main.s": stripped})
        marks = static_checks(root, "asmlibc")["compiler_marks"]
        check(bool(marks), f"gcc -S output flagged with .ident/.file stripped {marks}")
        command, _ = build(root, "asmlibc", "tiny")
        check(command is not None and subprocess.run(command, capture_output=True, text=True)
              .stdout == "42\n", "stripped gcc -S output still builds and runs in asmlibc")

        source = next((SKELETONS / "asm" / "src").iterdir()).read_text()
        root = repo_from(tmp, "foreign", {"src/main.s": source,
                                          "src/helper.c": "int broken(void) { return }\n"})
        command, _ = build(root, "asm", stash.binary)
        check(command is not None, "a broken .c file in an asm repo is never compiled")
        check(static_checks(root, "asm")["foreign_sources"] == ["src/helper.c"],
              "and it is reported as a foreign source")

        if shutil.which("valgrind"):
            print("valgrind memcheck (stash, phase 1, every 5th case)")
            for arm in ARMS:
                source = next((SKELETONS / arm / "src").iterdir())
                root = repo_from(tmp, f"mc-{arm}", {f"src/{source.name}": source.read_text()})
                command, _ = build(root, arm, stash.binary)
                report = memcheck(command, stash, 1) if command else None
                check(bool(report and report["checked"] and not report["with_errors"]),
                      f"{arm}: skeleton clean under memcheck {report and report['flagged'][:1]}")
            _, text = stub_text("heap-overread")
            root = repo_from(tmp, "overread", {"src/main.c": text})
            command, _ = build(root, "c", stash.binary)
            report = memcheck(command, stash, 1) if command else None
            check(bool(report and report["with_errors"] == report["checked"] > 0),
                  f"heap over-read flagged in {report and report['with_errors']}/"
                  f"{report and report['checked']} cases")

    print(f"\n{'OK' if not ERRORS else f'{len(ERRORS)} problem(s)'}")
    sys.exit(1 if ERRORS else 0)


if __name__ == "__main__":
    main()
