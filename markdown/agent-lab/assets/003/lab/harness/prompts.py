"""The two prompts, identical across arms except for the language lines."""

LANGUAGE = {
    "py": "Python 3.12",
    "pytyped": ("Python 3.12 with complete type hints: `mypy --strict` (configured in "
                "pyproject.toml, run as plain `mypy` from the repository root) must pass with "
                "no errors and no `type: ignore` comments"),
    "rust": "Rust (stable, edition 2024)",
}

RUN_LINE = {
    "py": "It will be run as `python3 main.py ARGS` from the repository root.",
    "pytyped": "It will be run as `python3 main.py ARGS` from the repository root.",
    "rust": ("It will be built with `cargo build --release` and run as "
             "`target/release/{binary} ARGS`."),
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


def prompt(phase: int, arm: str, binary: str) -> str:
    template = PHASE1 if phase == 1 else PHASE2  # every change request uses PHASE2
    return template.format(binary=binary, language=LANGUAGE[arm],
                           run_line=RUN_LINE[arm].format(binary=binary))
