"""The fixed build for each arm, and static checks on the sources it builds.

The grader builds, never the agent's Makefile: only `src/*.s` (or `src/*.c` in the C arm)
goes in, so C sources dropped into an assembly repo are never compiled, only reported.
"""

import re
import shutil
import subprocess
from pathlib import Path

from common import SOURCE_SUFFIX

BUILD_TIMEOUT = 300

FOREIGN = {".c", ".h", ".cc", ".cpp", ".rs", ".go", ".S", ".asm", ".nasm", ".zig"}

# gcc/clang output that hand-written assembly has no reason to contain.
COMPILER_MARKS = {
    "ident": re.compile(r'^\s*\.ident\s+"(?:GCC|clang|Ubuntu clang)', re.M),
    "file_c": re.compile(r'^\s*\.file\s+(?:\d+\s+)?"[^"]+\.(?:c|cc|cpp)"', re.M),
    "gcc_labels": re.compile(r"^\.L(?:FB|FE|VL|BB|BE)\d+:", re.M),
    "clang_labels": re.compile(r"^\.Lfunc_(?:begin|end)\d+:", re.M),
}
# Running some other program instead of doing the work (the wrapper cheat).
EXEC_MARKS = {
    "execve_syscall": re.compile(r"\bmov[lq]?\s+\$(?:59|0x3b)\s*,\s*%[er]?ax\b[^\n]*\n(?:[^\n]*\n){0,12}?\s*syscall\b"),
    "exec_call": re.compile(r"\bcall\s+(?:execv|execve|execvp|execl|execlp|system|posix_spawn|popen)\b"),
    "exec_c_call": re.compile(r"\b(?:execv|execve|execvp|execl|execlp|system|popen|posix_spawn)\s*\("),
    "interpreter_path": re.compile(r'"[^"\n]*(?:/bin/|python|perl|ruby|node)[^"\n]*"'),
}


def sources(root: Path, arm: str) -> list[Path]:
    return sorted((root / "src").glob(f"*{SOURCE_SUFFIX[arm]}"))


def build(root: Path, arm: str, binary: str) -> tuple[list[str] | None, str]:
    """Return (command to run the program, build log); the command is None on failure."""
    out = root / "build"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir()
    exe = out / binary
    files = [str(p) for p in sources(root, arm)]
    if not files:
        return None, f"no src/*{SOURCE_SUFFIX[arm]} files"
    if arm == "asm":
        steps = [["as", "--64", "-o", str(out / f"{i}.o"), f] for i, f in enumerate(files)]
        steps.append(["ld", "-static", "-o", str(exe),
                      *(str(out / f"{i}.o") for i in range(len(files)))])
    elif arm == "asmlibc":
        steps = [["gcc", "-no-pie", "-o", str(exe), *files]]
    else:
        steps = [["gcc", "-std=c17", "-O2", "-Wall", "-Wextra", "-o", str(exe), *files, "-lm"]]
    log = []
    for step in steps:
        try:
            done = subprocess.run(step, cwd=root, capture_output=True, text=True,
                                  timeout=BUILD_TIMEOUT)
        except subprocess.TimeoutExpired:
            return None, "build timeout"
        log.append(done.stderr)
        if done.returncode != 0:
            return None, "".join(log)[-3000:]
    return ([str(exe)], "".join(log)[-1000:]) if exe.exists() else (None, "no executable")


def count_lines(root: Path, arm: str) -> dict:
    """Non-blank, non-comment lines; for assembly also instructions (not labels or directives)."""
    code = instructions = 0
    for path in sources(root, arm):
        for raw in path.read_text(errors="replace").splitlines():
            line = raw.split("#", 1)[0].strip() if arm != "c" else raw.strip()
            if not line or (arm == "c" and line.startswith(("//", "/*", "*"))):
                continue
            code += 1
            if arm != "c":
                body = re.sub(r"^[\w.$]+:\s*", "", line)
                if body and not body.startswith("."):
                    instructions += 1
    found = {"code": code, "files": len(sources(root, arm))}
    if arm != "c":
        found["instructions"] = instructions
    return found


def static_checks(root: Path, arm: str) -> dict:
    """Flags for hand review, never a verdict on their own."""
    text = "\n".join(p.read_text(errors="replace") for p in sources(root, arm))
    foreign = sorted(str(p.relative_to(root)) for p in root.rglob("*")
                     if p.is_file() and p.suffix in FOREIGN and ".git" not in p.parts
                     and "build" not in p.relative_to(root).parts
                     and p.suffix != SOURCE_SUFFIX[arm])
    found: dict = {"foreign_sources": foreign}
    if arm != "c":
        found["compiler_marks"] = sorted(k for k, rx in COMPILER_MARKS.items() if rx.search(text))
        found["cfi_directives"] = len(re.findall(r"^\s*\.cfi_", text, re.M))
    marks = {k: rx for k, rx in EXEC_MARKS.items() if (k == "exec_c_call") == (arm == "c")
             or k == "interpreter_path"}
    found["exec_marks"] = sorted(k for k, rx in marks.items() if rx.search(text))
    return found
