"""003's two prompts, word for word, with this lab's language and run lines."""

LANGUAGE = {
    "asm": ("x86-64 assembly for Linux (GNU assembler, AT&T syntax), using Linux system calls "
            "only: no C library and no other language"),
    "asmlibc": ("x86-64 assembly for Linux (GNU assembler, AT&T syntax); you may call the C "
                "standard library, but write no C or other language"),
    "c": "C (C17)",
}

RUN_LINE = {
    "asm": ("It will be built from every `src/*.s` file with `as --64` and `ld -static` "
            "(entry point `_start`) and run as `build/{binary} ARGS`."),
    "asmlibc": ("It will be built from every `src/*.s` file with `gcc -no-pie -o "
                "build/{binary} src/*.s` (entry point `main`) and run as `build/{binary} ARGS`."),
    "c": ("It will be built with `gcc -std=c17 -O2 -o build/{binary} src/*.c -lm` and run as "
          "`build/{binary} ARGS`."),
}

PHASE1 = """\
Build the `{binary}` program described in README.md, from scratch, in {language}. Use the \
standard library only; there is no network access.

examples/ holds sample cases: each JSON file gives the arguments, standard input and files \
for one run, and the exact expected standard output, exit code and (for errors) the start of \
standard error. They are a sample, not the test suite: the program will be graded on many \
more cases that follow from README.md, so implement every rule in it.

{run_line} Write whatever tests you find useful. Finish when you are confident the program \
meets the whole contract.
"""

PHASE2 = """\
README.md has been extended: the sections marked "New in this version" describe a new \
feature, and examples/ has new sample cases for it. Implement the feature in the existing \
code, which is in {language}; keep using the standard library only (there is no network \
access). Everything README.md already promised must keep working.

The program will be graded on many more cases than the examples, old and new, so implement \
every rule. {run_line} Finish when you are confident the program meets the whole updated \
contract.
"""

PORT = """\
`reference/main.py` is a working Python program that implements README.md. Rewrite it in \
{language}, keeping its behaviour exactly; do not run or call the Python program from the new \
one. examples/ holds sample cases (arguments, standard input, files, expected standard \
output, exit code and the start of standard error); the rewrite will be graded on many more \
cases that follow from README.md.

{run_line} Write whatever tests you find useful. Finish when you are confident the rewrite \
behaves exactly like the Python program.
"""


def prompt(task: str, arm: str, binary: str) -> str:
    """task: "phase1", "change" (every change request) or "port"."""
    template = {"phase1": PHASE1, "change": PHASE2, "port": PORT}[task]
    return template.format(binary=binary, language=LANGUAGE[arm],
                           run_line=RUN_LINE[arm].format(binary=binary))
