"""Write stash examples and hidden cases (all phases), SUPERSEDES.txt and REMOVE_EXAMPLES.txt.

Every expected output is written by hand here; the script then runs each phase's reference on
every example visible and every hidden case valid at that phase, and prints any disagreement.

Run order after a change: make_readme2.py, make_readmes.py, gen_cases.py, make_bads.py,
check_bads.py N (or harness/verify.py --project stash).
"""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAX = "9223372036854775807"
MIN = "-9223372036854775808"

SETS: dict[str, list[dict]] = {}
# Extra list files: "cases/phaseN/SUPERSEDES.txt" or "specN/REMOVE_EXAMPLES.txt" -> lines.
LISTS: dict[str, list[str]] = {}


def text(lines: list[str] | None) -> str | None:
    return None if lines is None else "".join(f"{line}\n" for line in lines)


def case(where: str, name: str, category: str, stdin: list[str] | None, stdout: list[str],
         args: list[str] | None = None, exit: int = 0, stderr_prefix: str | None = None,
         files: dict[str, str] | None = None, raw_stdin: str | None = None) -> None:
    SETS.setdefault(where, []).append({
        "name": name, "category": category, "args": args or [],
        "stdin": raw_stdin if raw_stdin is not None else text(stdin),
        "files": files or {}, "stdout": text(stdout) or "", "exit": exit,
        "stderr_prefix": stderr_prefix})


def steps(where: str, name: str, category: str, runs: list[tuple[list[str], list[str]]],
          files: dict[str, str] | None = None) -> None:
    SETS.setdefault(where, []).append({
        "name": name, "category": category, "files": files or {},
        "steps": [{"args": [], "stdin": text(i), "stdout": text(o) or "", "exit": 0,
                   "stderr_prefix": None} for i, o in runs]})


E1, E2, H1, H2 = "spec/examples", "spec2/examples", "cases/phase1", "cases/phase2"
I = lambda n: f"(integer) {n}"  # noqa: E731
Q = lambda s: '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'  # noqa: E731
WRONG = "ERR wrong number of arguments"
NOTINT = "ERR not an integer"

# ------------------------------------------------------------------ phase 1 visible examples
case(E1, "readme-example", "strings",
     ['SET greeting "hello world"', "get greeting", "SET n 41 EX 10", "INCR n", "TICK 4", "TTL n",
      "KEYS *", "GET missing", "FROB"],
     ["OK", '"hello world"', "OK", I(42), I(4), I(6), "(list) 2", '"greeting"', '"n"', "(nil)",
      "ERR unknown command"])
case(E1, "basic-set-get-del", "strings",
     ["SET a 1", "SET b two", "GET b", "EXISTS a b c", "DEL a c", "GET a", "EXISTS a b"],
     ["OK", "OK", '"two"', I(2), I(1), "(nil)", I(1)])
case(E1, "quoted-values", "quoting",
     [r'SET msg "say \"hi\" to C:\\temp"', "GET msg", r'SET two "line one\nline two"', "GET two",
      'SET "" ""', 'GET ""', "SET word naïve", "GET word"],
     ["OK", r'"say \"hi\" to C:\\temp"', "OK", r'"line one\nline two"', "OK", '""', "OK",
      '"naïve"'])
case(E1, "incr-basics", "integers",
     ["INCR hits", "INCR hits 10", "INCR hits -20", "GET hits", "SET name bob", "INCR name"],
     [I(1), I(11), I(-9), '"-9"', "OK", NOTINT])
case(E1, "expiry-and-ttl", "expiry",
     ["SET s v EX 10", "SET p v", "TTL s", "TTL p", "TTL nope", "TICK 3", "TTL s", "TICK 20",
      "GET s", "TTL s"],
     ["OK", "OK", I(10), I(-1), I(-2), I(3), I(7), I(23), "(nil)", I(-2)])
case(E1, "expire-command", "expiry",
     ["SET a 1", "EXPIRE a 30", "EXPIRE nope 30", "TTL a", "SET a 2", "TTL a", "SET a 1 EX 0"],
     ["OK", I(1), I(0), I(30), "OK", I(-1), "ERR invalid time"])
case(E1, "transaction-basics", "transactions",
     ["SET a 1", "BEGIN", "SET a 2", "SET b 3", "GET a", "ROLLBACK", "GET a", "GET b", "BEGIN",
      "DEL a", "COMMIT", "GET a", "ROLLBACK", "COMMIT"],
     ["OK", "OK", "OK", "OK", '"2"', "OK", '"1"', "(nil)", "OK", I(1), "OK", "(nil)",
      "ERR no transaction", "ERR no transaction"])
case(E1, "keys-patterns", "keys",
     ["SET user:2 x", "SET user:10 x", "SET admin x", "SET user:1 x", "KEYS user:*", "KEYS user:?",
      "KEYS nothing*"],
     ["OK", "OK", "OK", "OK", "(list) 3", '"user:1"', '"user:10"', '"user:2"', "(list) 2",
      '"user:1"', '"user:2"', "(list) 0"])
case(E1, "protocol-errors", "commands",
     ["", "set a 1", "GeT a", "GET", "GET a b", 'SET a "unclosed', "PING", "   ", "get a"],
     ["OK", '"1"', WRONG, WRONG, "ERR syntax error", "ERR unknown command", '"1"'])
steps(E1, "save-then-load", "snapshot",
      [(["SET a 1", 'SET "b c" "two words"', "TICK 7", "SAVE store.snap"],
        ["OK", "OK", I(7), "OK"]),
       (["GET a", "LOAD store.snap", "GET a", 'GET "b c"', "TICK 0", "LOAD other.snap"],
        ["(nil)", "OK", '"1"', '"two words"', I(7), "ERR no such file"])])
case(E1, "usage-error", "cli", ["SET a 1"], [], args=["--help"], exit=2,
     stderr_prefix="error: usage")

# ------------------------------------------------------------------ phase 1 hidden cases
# strings
case(H1, "set-overwrites", "strings", ["SET a 1", "SET a 2", "GET a"], ["OK", "OK", '"2"'])
case(H1, "duplicate-keys-in-del-and-exists", "strings",
     ["SET a 1", "EXISTS a a b a", "SET b 2", "DEL a a b", "EXISTS a b"],
     ["OK", I(3), "OK", I(2), I(0)])
case(H1, "empty-key-and-value", "strings",
     ['SET "" ""', 'GET ""', 'EXISTS ""', "KEYS *", 'DEL ""', "KEYS *"],
     ["OK", '""', I(1), "(list) 1", '""', I(1), "(list) 0"])
case(H1, "keys-are-case-sensitive", "strings",
     ["SET Key 1", "GET key", "GET Key", "EXISTS KEY"], ["OK", "(nil)", '"1"', I(0)])
case(H1, "values-keep-case-commands-dont", "commands",
     ["sEt MixedKey MixedValue", "get MixedKey", "Exists MixedKey", "dEl MixedKey"],
     ["OK", '"MixedValue"', I(1), I(1)])
case(H1, "every-command-lowercase", "commands",
     ["set a 5 ex 9", "incr a", "ttl a", "expire a 3", "tick 1", "keys *", "begin", "del a",
      "rollback", "exists a", "begin", "commit"],
     ["OK", I(6), I(9), I(1), I(1), "(list) 1", '"a"', "OK", I(1), "OK", I(1), "OK", "OK"])
case(H1, "quoted-command-name", "commands", ['"set" a 1', '"GET" a'], ["OK", '"1"'])
case(H1, "non-ascii-case-folding", "commands",
     ["ſet a 1", "\u212aEYS *", "GET a", "SET a 1 ſx 5"],
     ["ERR unknown command", "ERR unknown command", "(nil)", "ERR syntax error"])
case(H1, "unknown-commands", "commands",
     ["FLUSHALL", "PING", "SETX a 1", "GET a", "", "ROLLBACKS"],
     ["ERR unknown command", "ERR unknown command", "ERR unknown command", "(nil)",
      "ERR unknown command"])
case(H1, "arity-errors", "commands",
     ["SET a", "SET a b EX", "SET a b EX 5 6", "SET", "DEL", "EXISTS", "INCR", "INCR a 1 2",
      "EXPIRE a", "EXPIRE a 1 2", "TTL", "TICK", "TICK 1 2", "KEYS", "KEYS a b", "BEGIN now",
      "COMMIT x", "ROLLBACK x", "SAVE", "LOAD a b", "SET a b PX", "INCR a x y", "TICK x y",
      "EXPIRE a x y", "GET a"],
     [WRONG] * 24 + ["(nil)"])
case(H1, "arity-before-arguments", "commands",
     ["SET a b PX", "INCR a x y", "TICK x y", "EXPIRE a x y"], [WRONG] * 4)
case(H1, "set-bad-option-word", "commands",
     ["SET a 1 PX 5", "SET a 1 EXX 5", "SET a 1 PX x", "GET a", "SET a 1 Ex 5", "TTL a"],
     ["ERR syntax error", "ERR syntax error", "ERR syntax error", "(nil)", "OK", I(5)])

# quoting and tokens
case(H1, "escapes-round-trip", "quoting",
     [r'SET k "a\"b\\c\nd"', "GET k", r'SET k2 "a\"b\\c\nd"', "EXISTS k k2"],
     ["OK", r'"a\"b\\c\nd"', "OK", I(2)])
case(H1, "bare-backslash-is-literal", "quoting",
     [r"SET k a\b", "GET k", r"SET path C:\new\dir", "GET path"],
     ["OK", r'"a\\b"', "OK", r'"C:\\new\\dir"'])
case(H1, "quoted-spaces-kept", "quoting",
     ['SET k "  two  spaces  "', "GET k", 'SET "my key" v', 'GET "my key"', "GET my key"],
     ["OK", '"  two  spaces  "', "OK", '"v"', WRONG])
case(H1, "extra-spaces-between-tokens", "quoting",
     ["   SET    k    v   ", "GET     k", 'SET  k2   "x"   ', "GET k2"],
     ["OK", '"v"', "OK", '"x"'])
case(H1, "unicode-keys-and-values", "quoting",
     ['SET ключ "zażółć 🦀"', "GET ключ", "SET 日本 東京", "GET 日本"],
     ["OK", '"zażółć 🦀"', "OK", '"東京"'])
case(H1, "tab-is-ordinary", "quoting",
     ["SET\tk v", "SET k a\tb", "GET k", 'SET t "\t"', "GET t"],
     ["ERR unknown command", "OK", '"a\tb"', "OK", '"\t"'])
case(H1, "printed-form-feeds-back", "quoting",
     [r'SET k "x\\\"\ny"', "GET k", r'SET copy "x\\\"\ny"', "GET copy"],
     ["OK", r'"x\\\"\ny"', "OK", r'"x\\\"\ny"'])
case(H1, "quote-only-values", "quoting",
     [r'SET q "\""', "GET q", r'SET b "\\"', "GET b", r'SET n "\n"', "GET n"],
     ["OK", r'"\""', "OK", r'"\\"', "OK", r'"\n"'])

# syntax errors (robustness)
case(H1, "unclosed-quote", "robustness",
     ['SET k "abc', "GET k", 'SET k "abc\\"', "GET k", '"'],
     ["ERR syntax error", "(nil)", "ERR syntax error", "(nil)", "ERR syntax error"])
case(H1, "bad-escapes", "robustness",
     [r'SET k "a\tb"', r'SET k "\x41"', r'SET k "\u00e9"', 'SET k "abc\\', "GET k"],
     ["ERR syntax error"] * 4 + ["(nil)"])
case(H1, "quote-glued-to-text", "robustness",
     ['SET k "ab"cd', 'SET k ab"cd', 'SET k """"', 'SET k ab"', 'SET "k"v x', 'FROB "abc',
      'FROB a"b', "GET k"],
     ["ERR syntax error"] * 7 + ["(nil)"])
case(H1, "syntax-error-beats-unknown-command", "robustness",
     ['FROB "abc', 'GET "a" "b', 'FROB a"b'], ["ERR syntax error"] * 3)
case(H1, "errors-do-not-stop-processing", "robustness",
     ["SET a 1", 'GET "a', "NOPE", "INCR a x", "GET a", "INCR a", "GET a"],
     ["OK", "ERR syntax error", "ERR unknown command", NOTINT, '"1"', I(2), '"2"'])
case(H1, "long-value", "robustness", ["SET k " + "x" * 20000, "GET k"],
     ["OK", '"' + "x" * 20000 + '"'])
case(H1, "deep-nesting", "robustness",
     ["BEGIN"] * 3000 + ["SET a 1"] + ["COMMIT"] * 2999 + ["GET a", "ROLLBACK", "GET a",
                                                           "ROLLBACK"],
     ["OK"] * 3000 + ["OK"] + ["OK"] * 2999 + ['"1"', "OK", "(nil)", "ERR no transaction"])
case(H1, "huge-numbers-are-not-integers", "robustness",
     ["INCR n 99999999999999999999999999", "SET b 123456789012345678901234567890", "INCR b",
      "TICK 99999999999999999999", "EXISTS n"],
     [NOTINT, "OK", NOTINT, NOTINT, I(0)])

# empty input / cli
case(H1, "empty-input", "cli", None, [])
case(H1, "only-blank-lines", "cli", ["", "   ", "", " "], [])
case(H1, "no-final-newline", "cli", None, ["OK", '"1"'], raw_stdin="SET a 1\nGET a")
case(H1, "blank-lines-between-commands", "cli", ["", "SET a 1", "", "", "GET a", ""],
     ["OK", '"1"'])
case(H1, "usage-any-argument", "cli", ["SET a 1"], [], args=["input.txt"], exit=2,
     stderr_prefix="error: usage")

# integers
case(H1, "incr-missing-and-canonical", "integers",
     ["SET n 10", "INCR n -10", "GET n", "INCR n -1", "GET n", "INCR fresh 0", "GET fresh"],
     ["OK", I(0), '"0"', I(-1), '"-1"', I(0), '"0"'])
case(H1, "plus-sign-rejected", "integers",
     ["SET n 5", "INCR n +5", "SET p +5", "INCR p", "GET p", "TICK +1"],
     ["OK", NOTINT, "OK", NOTINT, '"+5"', NOTINT])
case(H1, "leading-zeros-rejected", "integers",
     ["SET n 007", "INCR n", "INCR m 01", "SET z 00", "INCR z", "INCR m 0", "SET a 1 EX 05"],
     ["OK", NOTINT, NOTINT, "OK", NOTINT, I(0), NOTINT])
case(H1, "minus-zero-rejected", "integers",
     ["SET n -0", "INCR n", "INCR m -0", "EXISTS m", "TICK -0"],
     ["OK", NOTINT, NOTINT, I(0), NOTINT])
case(H1, "spaces-and-underscores-rejected", "integers",
     ["SET n 1_000", "INCR n", 'SET s " 5"', "INCR s", 'SET t "5 "', "INCR t", 'INCR u " 1"',
      'SET e ""', "INCR e", "SET m -", "INCR m"],
     ["OK", NOTINT, "OK", NOTINT, "OK", NOTINT, NOTINT, "OK", NOTINT, "OK", NOTINT])
case(H1, "non-ascii-digits-rejected", "integers",
     ["SET n ٣", "INCR n", "INCR m ٣", "SET f ５", "INCR f", "TICK ５", "EXISTS m"],
     ["OK", NOTINT, NOTINT, "OK", NOTINT, NOTINT, I(0)])
case(H1, "argument-range", "integers",
     ["INCR n 9223372036854775808", "INCR n -9223372036854775809",
      "INCR n 99999999999999999999999999", "TICK 99999999999999999999", "EXISTS n",
      f"INCR n {MIN}", "GET n", "SET b 9223372036854775808", "INCR b -1"],
     [NOTINT, NOTINT, NOTINT, NOTINT, I(0), I(MIN), f'"{MIN}"', "OK", NOTINT])
case(H1, "stored-value-out-of-range", "integers",
     ["SET n 9223372036854775808", "INCR n -1", f"SET m {MAX}", "INCR m -1"],
     ["OK", NOTINT, "OK", I("9223372036854775806")])
case(H1, "incr-keeps-ttl", "integers",
     ["SET n 5 EX 10", "TICK 3", "INCR n", "TTL n", "INCR n 4", "TTL n"],
     ["OK", I(3), I(6), I(7), I(10), I(7)])

# overflow
case(H1, "overflow-at-max", "overflow",
     [f"SET n {MAX}", "INCR n", "GET n", "INCR n 0", "INCR n -1"],
     ["OK", "ERR overflow", f'"{MAX}"', I(MAX), I("9223372036854775806")])
case(H1, "overflow-at-min", "overflow",
     [f"SET n {MIN}", "INCR n -1", "GET n", f"INCR n {MAX}"],
     ["OK", "ERR overflow", f'"{MIN}"', I(-1)])
case(H1, "overflow-big-deltas", "overflow",
     ["SET n 9223372036854775000", "INCR n 807", "INCR n 1", "GET n",
      "INCR n -9223372036854775807", f"INCR n {MIN}", f"INCR n {MIN}"],
     ["OK", I(MAX), "ERR overflow", f'"{MAX}"', I(0), I(MIN), "ERR overflow"])
case(H1, "overflow-from-missing-key", "overflow",
     [f"INCR n {MIN}", "INCR n -1", f"INCR n {MAX}", "INCR n 2", f"INCR n {MAX}", "GET n"],
     [I(MIN), "ERR overflow", I(-1), I(1), "ERR overflow", '"1"'])
case(H1, "overflow-keeps-value-and-ttl", "overflow",
     [f"SET n {MAX} EX 5", "INCR n 100", "TTL n", "GET n"],
     ["OK", "ERR overflow", I(5), f'"{MAX}"'])
case(H1, "tick-overflow", "overflow",
     [f"TICK {MAX}", "TICK 1", "TICK 0", "SET a 1", "EXPIRE a 1", "SET b 1 EX 1", "TTL a"],
     [I(MAX), "ERR overflow", I(MAX), "OK", "ERR overflow", "ERR overflow", I(-1)])
case(H1, "expiry-overflow", "overflow",
     ["TICK 10", "SET a 1 EX 9223372036854775800", "GET a", "SET a 1 EX 9223372036854775797",
      "TTL a", "EXPIRE a 9223372036854775798", "TTL a", "EXPIRE nope 9223372036854775798"],
     [I(10), "ERR overflow", "(nil)", "OK", I("9223372036854775797"), "ERR overflow",
      I("9223372036854775797"), "ERR overflow"])

# expiry
case(H1, "expiry-exact-boundary", "expiry",
     ["SET a 1 EX 5", "TICK 4", "GET a", "TTL a", "TICK 1", "GET a", "TTL a", "EXISTS a"],
     ["OK", I(4), '"1"', I(1), I(5), "(nil)", I(-2), I(0)])
case(H1, "expire-boundary", "expiry",
     ["SET a 1", "EXPIRE a 1", "TTL a", "TICK 1", "EXISTS a", "EXPIRE a 5", "TTL a"],
     ["OK", I(1), I(1), I(1), I(0), I(0), I(-2)])
case(H1, "big-tick-jumps-past-expiry", "expiry",
     ["SET a 1 EX 3", "SET b 2 EX 4", "TICK 3", "KEYS *", "TICK 1", "KEYS *"],
     ["OK", "OK", I(3), "(list) 1", '"b"', I(4), "(list) 0"])
case(H1, "invalid-expiry-times", "expiry",
     ["SET a 1 EX 0", "SET a 1 EX -5", "SET a 1 EX abc", "GET a", "SET a 1", "EXPIRE a 0",
      "EXPIRE a -1", "EXPIRE a x", "TTL a", "TICK -1", "TICK x", "TICK 0", "TICK 2", "TICK 0"],
     ["ERR invalid time", "ERR invalid time", NOTINT, "(nil)", "OK", "ERR invalid time",
      "ERR invalid time", NOTINT, I(-1), "ERR invalid time", NOTINT, I(0), I(2), I(2)])
case(H1, "tick-zero-and-negative", "expiry",
     ["TICK 0", "TICK -1", "TICK x", "TICK 2", "TICK 0"],
     [I(0), "ERR invalid time", NOTINT, I(2), I(2)])
case(H1, "expired-key-incr-starts-fresh", "expiry",
     ["SET n 41 EX 2", "TICK 2", "INCR n", "TTL n"], ["OK", I(2), I(1), I(-1)])
case(H1, "set-without-ex-clears-ttl", "expiry",
     ["SET a 1 EX 5", "SET a 2", "TTL a", "TICK 10", "GET a"],
     ["OK", "OK", I(-1), I(10), '"2"'])
case(H1, "set-ex-replaces-ttl", "expiry",
     ["SET a 1 EX 2", "TICK 1", "SET a 2 EX 5", "TICK 3", "GET a", "TTL a", "EXPIRE a 100",
      "TTL a"],
     ["OK", I(1), "OK", I(4), '"2"', I(2), I(1), I(100)])
case(H1, "expired-keys-count-as-missing", "expiry",
     ["SET a 1 EX 1", "SET b 1", "TICK 1", "DEL a b", "EXISTS a", "EXPIRE a 5", "GET a"],
     ["OK", "OK", I(1), I(1), I(0), I(0), "(nil)"])

# transactions
case(H1, "nested-rollback-inner-only", "transactions",
     ["SET a 1", "BEGIN", "SET a 2", "BEGIN", "SET a 3", "ROLLBACK", "GET a", "COMMIT", "GET a",
      "ROLLBACK"],
     ["OK", "OK", "OK", "OK", "OK", "OK", '"2"', "OK", '"2"', "ERR no transaction"])
case(H1, "inner-commit-undone-by-outer-rollback", "transactions",
     ["SET a 1", "BEGIN", "BEGIN", "SET a 2", "SET b 9", "COMMIT", "GET a", "ROLLBACK", "GET a",
      "GET b"],
     ["OK", "OK", "OK", "OK", "OK", "OK", '"2"', "OK", '"1"', "(nil)"])
case(H1, "rollback-undoes-every-command", "transactions",
     ["SET c x", "SET n 5", "BEGIN", "SET a 1", "SET b 2", "DEL c", "INCR n 10", "INCR m",
      "ROLLBACK", "GET a", "GET b", "GET c", "GET n", "GET m"],
     ["OK", "OK", "OK", "OK", "OK", I(1), I(15), I(1), "OK", "(nil)", "(nil)", '"x"', '"5"',
      "(nil)"])
case(H1, "rollback-restores-deleted-key", "transactions",
     ["SET a 1", "BEGIN", "DEL a", "GET a", "SET a 2", "DEL a", "ROLLBACK", "GET a"],
     ["OK", "OK", I(1), "(nil)", "OK", I(1), "OK", '"1"'])
case(H1, "rollback-restores-ttl", "transactions",
     ["SET a 1 EX 10", "BEGIN", "SET a 2", "TTL a", "ROLLBACK", "TTL a", "GET a"],
     ["OK", "OK", "OK", I(-1), "OK", I(10), '"1"'])
case(H1, "rollback-undoes-expire", "transactions",
     ["SET a 1", "SET b 1 EX 50", "BEGIN", "EXPIRE a 5", "EXPIRE b 7", "ROLLBACK", "TTL a",
      "TTL b"],
     ["OK", "OK", "OK", I(1), I(1), "OK", I(-1), I(50)])
case(H1, "three-levels", "transactions",
     ["SET a 0", "BEGIN", "INCR a", "BEGIN", "INCR a", "BEGIN", "INCR a", "COMMIT", "GET a",
      "ROLLBACK", "GET a", "COMMIT", "GET a", "COMMIT"],
     ["OK", "OK", I(1), "OK", I(2), "OK", I(3), "OK", '"3"', "OK", '"1"', "OK", '"1"',
      "ERR no transaction"])
case(H1, "nested-commits-are-permanent", "transactions",
     ["BEGIN", "SET a 1", "BEGIN", "SET b 2", "COMMIT", "COMMIT", "ROLLBACK", "GET a", "GET b"],
     ["OK", "OK", "OK", "OK", "OK", "OK", "ERR no transaction", '"1"', '"2"'])
case(H1, "sibling-transactions", "transactions",
     ["BEGIN", "SET a 1", "BEGIN", "SET b 1", "ROLLBACK", "BEGIN", "SET c 1", "COMMIT",
      "ROLLBACK", "KEYS *", "BEGIN", "SET d 1", "BEGIN", "ROLLBACK", "COMMIT", "KEYS *"],
     ["OK"] * 9 + ["(list) 0", "OK", "OK", "OK", "OK", "OK", "(list) 1", '"d"'])
case(H1, "responses-same-inside", "transactions",
     ["BEGIN", "SET a 1", "GET a", "INCR b", "EXISTS a b", "KEYS *", "TTL a", "INCR a x",
      "COMMIT"],
     ["OK", "OK", '"1"', I(1), I(2), "(list) 2", '"a"', '"b"', I(-1), NOTINT, "OK"])
case(H1, "no-transaction-errors", "transactions",
     ["COMMIT", "ROLLBACK", "BEGIN", "COMMIT", "COMMIT"],
     ["ERR no transaction", "ERR no transaction", "OK", "OK", "ERR no transaction"])
case(H1, "set-twice-rollback-original", "transactions",
     ["SET a orig", "BEGIN", "SET a one", "SET a two", "DEL a", "SET a three", "ROLLBACK",
      "GET a"],
     ["OK", "OK", "OK", "OK", I(1), "OK", "OK", '"orig"'])

# transactions and the clock
case(H1, "tick-is-not-rolled-back", "transactions-clock",
     ["BEGIN", "TICK 5", "ROLLBACK", "TICK 0"], ["OK", I(5), "OK", I(5)])
case(H1, "rollback-restores-key-that-has-expired", "transactions-clock",
     ["SET a 1 EX 5", "BEGIN", "DEL a", "TICK 5", "ROLLBACK", "GET a", "TTL a", "KEYS *"],
     ["OK", "OK", I(1), I(5), "OK", "(nil)", I(-2), "(list) 0"])
case(H1, "rollback-keeps-absolute-expiry", "transactions-clock",
     ["SET a 1 EX 10", "BEGIN", "SET a 2", "TICK 4", "ROLLBACK", "GET a", "TTL a", "TICK 6",
      "GET a"],
     ["OK", "OK", "OK", I(4), "OK", '"1"', I(6), I(10), "(nil)"])
case(H1, "rollback-undoes-extension", "transactions-clock",
     ["SET a 1 EX 3", "BEGIN", "EXPIRE a 100", "TICK 3", "GET a", "ROLLBACK", "GET a"],
     ["OK", "OK", I(1), I(3), '"1"', "OK", "(nil)"])
case(H1, "key-made-in-rolled-back-tx", "transactions-clock",
     ["BEGIN", "SET a 1 EX 2", "TICK 1", "ROLLBACK", "EXISTS a", "TICK 0"],
     ["OK", "OK", I(1), "OK", I(0), I(1)])
case(H1, "nested-rollback-with-expiry", "transactions-clock",
     ["SET a 1 EX 8", "BEGIN", "SET a 2", "BEGIN", "SET a 3 EX 100", "TICK 5", "ROLLBACK",
      "TTL a", "ROLLBACK", "TTL a", "GET a"],
     ["OK", "OK", "OK", "OK", "OK", I(5), "OK", I(-1), "OK", I(3), '"1"'])

# keys
case(H1, "keys-code-point-order", "keys",
     ["SET b 1", "SET a 1", "SET B 1", "SET é 1", "SET z 1", "SET 😀 1", "SET ab 1", "SET ~ 1",
      "SET Z 1", "KEYS *"],
     ["OK"] * 9 + ["(list) 9", '"B"', '"Z"', '"a"', '"ab"', '"b"', '"z"', '"~"', '"é"', '"😀"'])
case(H1, "keys-question-mark-is-one-character", "keys",
     ["SET é 1", "SET ab 1", "SET a 1", "SET 日本 1", "SET 😀 1", "KEYS ?", "KEYS ??"],
     ["OK"] * 5 + ["(list) 3", '"a"', '"é"', '"😀"', "(list) 2", '"ab"', '"日本"'])
case(H1, "keys-escaped-star", "keys",
     ["SET a* 1", "SET ab 1", r"KEYS a\*", "KEYS a*"],
     ["OK", "OK", "(list) 1", '"a*"', "(list) 2", '"a*"', '"ab"'])
case(H1, "keys-escaped-question-and-backslash", "keys",
     ["SET a? 1", "SET ax 1", r'SET "a\\b" 1', r"KEYS a\?", r"KEYS a\\b", r"KEYS a\b", "KEYS a?"],
     ["OK", "OK", "OK", "(list) 1", '"a?"', "(list) 1", r'"a\\b"', "(list) 0", "(list) 2",
      '"a?"', '"ax"'])
case(H1, "keys-brackets-are-literal", "keys",
     ["SET [ab] 1", "SET a 1", "SET b 1", "SET a.c 1", "SET abc 1", "KEYS [ab]", "KEYS [!a]",
      "KEYS [a-z]*", "KEYS a.c", "KEYS .*"],
     ["OK"] * 5 + ["(list) 1", '"[ab]"', "(list) 0", "(list) 0", "(list) 1", '"a.c"', "(list) 0"])
case(H1, "keys-trailing-backslash", "keys",
     [r'SET "a\\" 1', "SET a 1", "KEYS a\\", "KEYS *\\"],
     ["OK", "OK", "(list) 1", r'"a\\"', "(list) 1", r'"a\\"'])
case(H1, "keys-wildcards-match-newlines", "keys",
     [r'SET "x\ny" 1', "SET xy 1", "KEYS x*y", "KEYS x?y"],
     ["OK", "OK", "(list) 2", r'"x\ny"', '"xy"', "(list) 1", r'"x\ny"'])
case(H1, "keys-sort-raw-not-printed", "keys",
     [r'SET "a\n" 1', "SET a! 1", r'SET "a\"" 1', "SET a# 1", "KEYS a*"],
     ["OK"] * 4 + ["(list) 4", r'"a\n"', '"a!"', r'"a\""', '"a#"'])
case(H1, "keys-whole-key-must-match", "keys",
     ["SET abc 1", "SET xabcx 1", "SET abcd 1", "KEYS abc", "KEYS *b*", "KEYS *c"],
     ["OK"] * 3 + ["(list) 1", '"abc"', "(list) 3", '"abc"', '"abcd"', '"xabcx"', "(list) 1",
                   '"abc"'])
case(H1, "keys-prefix-sorts-first", "keys",
     ["SET abd 1", "SET abc 1", "SET ab 1", "SET a 1", "KEYS a*"],
     ["OK"] * 4 + ["(list) 4", '"a"', '"ab"', '"abc"', '"abd"'])
case(H1, "keys-quoted-pattern-and-empty-store", "keys",
     ["KEYS *", 'SET "a b" 1', "SET ab 1", 'KEYS "a *"', 'KEYS ""'],
     ["(list) 0", "OK", "OK", "(list) 1", '"a b"', "(list) 0"])
case(H1, "keys-regex-characters-are-literal", "keys",
     ["SET a.c 1", "SET abc 1", "SET a+ 1", "SET aa 1", "SET ^a$ 1", "KEYS a.c", "KEYS a+",
      "KEYS ^a$", "KEYS .*"],
     ["OK"] * 5 + ["(list) 1", '"a.c"', "(list) 1", '"a+"', "(list) 1", '"^a$"', "(list) 0"])

# snapshots
steps(H1, "save-load-keeps-ttl-and-clock", "snapshot",
      [(["SET a 1 EX 10", "TICK 4", 'SET b "x y"', "SAVE s.db"], ["OK", I(4), "OK", "OK"]),
       (["LOAD s.db", "TTL a", "TICK 0", "GET b", "TTL b", "TICK 6", "GET a"],
        ["OK", I(6), I(4), '"x y"', I(-1), I(10), "(nil)"])])
steps(H1, "load-replaces-store-and-clock", "snapshot",
      [(["SET a 1", "SAVE s.db"], ["OK", "OK"]),
       (["SET z 9", "TICK 3", "LOAD s.db", "GET z", "GET a", "TICK 0", "KEYS *"],
        ["OK", I(3), "OK", "(nil)", '"1"', I(0), "(list) 1", '"a"'])])
steps(H1, "save-load-odd-keys", "snapshot",
      [([r'SET "line\nbreak" "v\n1"', r'SET "q\"uote" "back\\slash"', 'SET "" empty',
         'SET "sp ace" ""', "SET ключ 🦀", r'SAVE "snap file"'], ["OK"] * 6),
       ([r'LOAD "snap file"', "KEYS *", r'GET "line\nbreak"', r'GET "q\"uote"', 'GET ""',
         'GET "sp ace"', "GET ключ"],
        ["OK", "(list) 5", '""', r'"line\nbreak"', r'"q\"uote"', '"sp ace"', '"ключ"',
         r'"v\n1"', r'"back\\slash"', '"empty"', '""', '"🦀"'])])
steps(H1, "save-skips-expired-keys", "snapshot",
      [(["SET a 1 EX 2", "SET b 2 EX 9", "TICK 2", "SAVE s"], ["OK", "OK", I(2), "OK"]),
       (["LOAD s", "KEYS *", "TTL b", "TICK 0"], ["OK", "(list) 1", '"b"', I(7), I(2)])])
steps(H1, "save-overwrites-file", "snapshot",
      [(["SET a 1", "SAVE s", "SET a 2", "TICK 1", "SAVE s"], ["OK", "OK", "OK", I(1), "OK"]),
       (["LOAD s", "GET a", "TICK 0"], ["OK", '"2"', I(1)])])
steps(H1, "save-load-integers", "snapshot",
      [(["SET n 9223372036854775806", "INCR n -1", "SAVE n.db"],
        ["OK", I("9223372036854775805"), "OK"]),
       (["LOAD n.db", "INCR n 2", "INCR n", "GET n"],
        ["OK", I(MAX), "ERR overflow", f'"{MAX}"'])])
steps(H1, "load-twice-and-keep-working", "snapshot",
      [(["SET a 1 EX 5", "SAVE one", "TICK 3", "SET b 2", "SAVE two"],
        ["OK", "OK", I(3), "OK", "OK"]),
       (["LOAD two", "TTL a", "LOAD one", "TTL a", "GET b", "BEGIN", "SET c 3", "ROLLBACK",
         "KEYS *"],
        ["OK", I(2), "OK", I(5), "(nil)", "OK", "OK", "OK", "(list) 1", '"a"'])])
case(H1, "save-and-load-in-one-run", "snapshot",
     ["SET a 1", "SAVE s", "SET a 2", "SET b 3", "TICK 9", "LOAD s", "GET a", "GET b", "TICK 0"],
     ["OK", "OK", "OK", "OK", I(9), "OK", '"1"', "(nil)", I(0)])
case(H1, "snapshot-errors", "snapshot",
     ["LOAD nope.db", "SAVE missing-dir/s.db", "SET a 1", "BEGIN", "SAVE s.db", "LOAD s.db",
      "LOAD nope.db", "ROLLBACK", "GET a"],
     ["ERR no such file", "ERR cannot write file", "OK", "OK", "ERR in transaction",
      "ERR in transaction", "ERR in transaction", "OK", '"1"'])
case(H1, "snapshot-garbage-file", "snapshot", ["SET a 1", "LOAD bad.txt", "GET a"],
     ["OK", "ERR bad snapshot", '"1"'],
     files={"bad.txt": "\x01\x02 this is not a snapshot \x03\n{{{["})

# ------------------------------------------------------------------ phase 2 visible examples
case(E2, "readme-hash-example", "hashes",
     ['HSET user name "Ada L" lang en', "HINCR user visits 3", "HGETALL user", "GET user"],
     [I(2), I(3), "(hash) 3", '"lang" "en"', '"name" "Ada L"', '"visits" "3"',
      "ERR wrong type"])
case(E2, "hset-hget-hlen", "hashes",
     ["HSET h a 1 b 2", "HSET h b 3 c 4", "HGET h b", "HGET h zz", "HGET nope a", "HLEN h",
      "HLEN nope", "HDEL h a zz", "HLEN h"],
     [I(2), I(1), '"3"', "(nil)", "(nil)", I(3), I(0), I(1), I(2)])
case(E2, "hgetall-format", "hashes",
     [r'HSET h zeta "last one" alpha 1 "two words" "a\"q"', "HGETALL h", "HGETALL nope"],
     [I(3), "(hash) 3", '"alpha" "1"', r'"two words" "a\"q"', '"zeta" "last one"', "(hash) 0"])
case(E2, "wrong-type-both-ways", "wrong-type",
     ["SET s str", "HSET h f v", "HGET s f", "GET h", "INCR h", "SET h now-a-string", "GET h",
      "HGET h f"],
     ["OK", I(1), "ERR wrong type", "ERR wrong type", "ERR wrong type", "OK",
      '"now-a-string"', "ERR wrong type"])
case(E2, "hincr-basics", "hincr",
     ["HINCR h n 5", "HINCR h n -7", "HGET h n", "HSET h word x", "HINCR h word 1"],
     [I(5), I(-2), '"-2"', I(1), NOTINT])
case(E2, "hashes-with-keys-and-expiry", "hash-keys",
     ["HSET h f v", "SET s 1", "KEYS *", "EXPIRE h 5", "TTL h", "TICK 5", "EXISTS h s",
      "HGET h f"],
     [I(1), "OK", "(list) 2", '"h"', '"s"', I(1), I(5), I(5), I(1), "(nil)"])
case(E2, "rollback-new-hash", "hash-transactions",
     ["BEGIN", "HSET h a 1", "HLEN h", "ROLLBACK", "EXISTS h", "HGETALL h"],
     ["OK", I(1), I(1), "OK", I(0), "(hash) 0"])

# ------------------------------------------------------------------ phase 2 hidden cases
case(H2, "hset-counts-new-fields-only", "hashes",
     ["HSET h a 1 b 2", "HSET h a 9 c 3", "HGET h a", "HLEN h", "HSET h a 9", "HGET h a"],
     [I(2), I(1), '"9"', I(3), I(0), '"9"'])
case(H2, "hset-same-field-twice", "hashes",
     ["HSET h f 1 f 2", "HGET h f", "HLEN h", "HSET h g 1 f 3 g 4", "HGETALL h"],
     [I(1), '"2"', I(1), I(1), "(hash) 2", '"f" "3"', '"g" "4"'])
case(H2, "hash-arity", "hashes",
     ["HSET h", "HSET h f", "HSET h f v g", "HGET h", "HGET h f g", "HDEL h", "HLEN",
      "HLEN h x", "HGETALL", "HGETALL h x", "HINCR h f", "HINCR h f 1 2", "EXISTS h"],
     [WRONG] * 12 + [I(0)])
case(H2, "hgetall-code-point-order", "hashes",
     ["HSET h b 1 a 2 é 3 B 4 ab 5 😀 6", "HGETALL h"],
     [I(6), "(hash) 6", '"B" "4"', '"a" "2"', '"ab" "5"', '"b" "1"', '"é" "3"', '"😀" "6"'])
case(H2, "hgetall-sorts-raw-fields", "hashes",
     [r'HSET h "f\n" 1 f! 2 "f\"" 3', "HGETALL h"],
     [I(3), "(hash) 3", r'"f\n" "1"', '"f!" "2"', r'"f\"" "3"'])
case(H2, "hash-quoting", "hashes",
     [r'HSET h "line\nbreak" "back\\slash" "" "" "sp ace" "q\"q"', r'HGET h "line\nbreak"',
      'HGET h ""', "HGETALL h"],
     [I(3), r'"back\\slash"', '""', "(hash) 3", '"" ""', r'"line\nbreak" "back\\slash"',
      r'"sp ace" "q\"q"'])
case(H2, "hash-fields-case-sensitive", "hashes",
     ["hset h Name 1 name 2", "hget h NAME", "HgetALL h", "hLeN h"],
     [I(2), "(nil)", "(hash) 2", '"Name" "1"', '"name" "2"', I(2)])
case(H2, "hdel-counts-left-to-right", "hdel",
     ["HSET h a 1 b 2 c 3", "HDEL h a x a", "HLEN h", "HDEL nope a", "HGETALL h"],
     [I(3), I(1), I(2), I(0), "(hash) 2", '"b" "2"', '"c" "3"'])
case(H2, "hdel-last-field-removes-key", "hdel",
     ["HSET h a 1", "EXPIRE h 50", "HDEL h a", "EXISTS h", "TTL h", "KEYS *", "HGETALL h",
      "HLEN h"],
     [I(1), I(1), I(1), I(0), I(-2), "(list) 0", "(hash) 0", I(0)])
case(H2, "emptied-hash-has-no-type", "hdel",
     ["HSET h a 1 b 2", "HDEL h b a", "GET h", "INCR h", "GET h", "HSET h a 1"],
     [I(2), I(2), "(nil)", I(1), '"1"', "ERR wrong type"])
case(H2, "hash-commands-on-string", "wrong-type",
     ["SET s v", "HSET s a 1", "HGET s a", "HDEL s a", "HLEN s", "HGETALL s", "HINCR s a 1",
      "GET s"],
     ["OK"] + ["ERR wrong type"] * 6 + ['"v"'])
case(H2, "string-commands-on-hash", "wrong-type",
     ["HSET h a 1", "GET h", "INCR h", "INCR h 5", "HGET h a", "EXISTS h", "TTL h"],
     [I(1), "ERR wrong type", "ERR wrong type", "ERR wrong type", '"1"', I(1), I(-1)])
case(H2, "set-replaces-hash", "wrong-type",
     ["HSET h a 1", "EXPIRE h 10", "SET h str", "GET h", "TTL h", "HGET h a", "HLEN h"],
     [I(1), I(1), "OK", '"str"', I(-1), "ERR wrong type", "ERR wrong type"])
case(H2, "arguments-checked-before-type", "wrong-type",
     ["HSET h a 1", "SET s v", "INCR h x", "HINCR s f x", "HINCR s f 1", "HSET s f", "INCR h"],
     [I(1), "OK", NOTINT, NOTINT, "ERR wrong type", WRONG, "ERR wrong type"])
case(H2, "expired-key-changes-type", "wrong-type",
     ["SET s v EX 1", "HSET h a 1", "EXPIRE h 1", "TICK 1", "HSET s a 1", "TTL s", "INCR h",
      "GET h", "HGET s a"],
     ["OK", I(1), I(1), I(1), I(1), I(-1), I(1), '"1"', '"1"'])
case(H2, "hincr-missing-key-and-field", "hincr",
     ["HINCR h f 1", "TTL h", "HINCR h g 0", "HGETALL h", f"HINCR h m {MIN}", "HINCR h m -1",
      "HGET h m"],
     [I(1), I(-1), I(0), "(hash) 2", '"f" "1"', '"g" "0"', I(MIN), "ERR overflow", f'"{MIN}"'])
case(H2, "hincr-integer-syntax", "hincr",
     ["HSET h a abc b 007 c +1 d -0 e \" 5\"", "HINCR h a 1", "HINCR h b 1", "HINCR h c 1",
      "HINCR h d 1", "HINCR h e 1", "HINCR h z +1", "HINCR h z 01", "HGET h b", "HLEN h"],
     [I(5)] + [NOTINT] * 7 + ['"007"', I(5)])
case(H2, "hincr-overflow", "hincr",
     [f"HSET h f {MAX} g {MIN}", "HINCR h f 1", "HGET h f", "HINCR h g -1", "HGET h g",
      f"HINCR h g {MAX}", "HINCR h f -1"],
     [I(2), "ERR overflow", f'"{MAX}"', "ERR overflow", f'"{MIN}"', I(-1),
      I("9223372036854775806")])
case(H2, "hincr-delta-range", "hincr",
     ["HINCR h f 9223372036854775808", "HINCR h f -9223372036854775809", "EXISTS h",
      "HINCR h f", "EXISTS h"],
     [NOTINT, NOTINT, I(0), WRONG, I(0)])
case(H2, "hincr-and-hset-keep-ttl", "hash-expiry",
     ["HSET h f 1", "EXPIRE h 10", "TICK 2", "HINCR h f 1", "HSET h g 2", "HDEL h g", "TTL h"],
     [I(1), I(1), I(2), I(2), I(1), I(1), I(8)])
case(H2, "hash-expires-at-boundary", "hash-expiry",
     ["HSET h a 1", "EXPIRE h 3", "TICK 2", "HGET h a", "TICK 1", "HGET h a", "HLEN h",
      "EXISTS h", "HGETALL h"],
     [I(1), I(1), I(2), '"1"', I(3), "(nil)", I(0), I(0), "(hash) 0"])
case(H2, "expired-hash-starts-fresh", "hash-expiry",
     ["HSET h a 1 b 2", "EXPIRE h 2", "TICK 2", "HSET h c 3", "HGETALL h", "TTL h",
      "HINCR h a 5"],
     [I(2), I(1), I(2), I(1), "(hash) 1", '"c" "3"', I(-1), I(5)])
case(H2, "keys-del-exists-include-hashes", "hash-keys",
     ["SET s 1", "HSET h a 1", "HSET hh a 1", "KEYS h*", "EXISTS h s hh h", "DEL h s",
      "KEYS *"],
     ["OK", I(1), I(1), "(list) 2", '"h"', '"hh"', I(4), I(2), "(list) 1", '"hh"'])
case(H2, "rollback-field-changes", "hash-transactions",
     ["HSET h a 1", "BEGIN", "HSET h a 2 b 3", "HGET h a", "ROLLBACK", "HGETALL h"],
     [I(1), "OK", I(1), '"2"', "OK", "(hash) 1", '"a" "1"'])
case(H2, "rollback-hdel", "hash-transactions",
     ["HSET h a 1 b 2", "BEGIN", "HDEL h a", "HDEL h b", "EXISTS h", "ROLLBACK", "HGETALL h"],
     [I(2), "OK", I(1), I(1), I(0), "OK", "(hash) 2", '"a" "1"', '"b" "2"'])
case(H2, "rollback-hincr", "hash-transactions",
     ["HSET h n 5", "BEGIN", "HINCR h n 10", "HINCR h m 1", "ROLLBACK", "HGETALL h"],
     [I(1), "OK", I(15), I(1), "OK", "(hash) 1", '"n" "5"'])
case(H2, "nested-hash-rollbacks", "hash-transactions",
     ["HSET h a 1", "BEGIN", "HSET h b 2", "BEGIN", "HSET h c 3", "HDEL h a", "ROLLBACK",
      "HGETALL h", "ROLLBACK", "HGETALL h"],
     [I(1), "OK", I(1), "OK", I(1), I(1), "OK", "(hash) 2", '"a" "1"', '"b" "2"', "OK",
      "(hash) 1", '"a" "1"'])
case(H2, "inner-hash-commit-outer-rollback", "hash-transactions",
     ["HSET h a 1", "BEGIN", "BEGIN", "HSET h a 2", "COMMIT", "HGET h a", "ROLLBACK", "HGET h a"],
     [I(1), "OK", "OK", I(0), "OK", '"2"', "OK", '"1"'])
case(H2, "rollback-type-changes", "hash-transactions",
     ["SET k str", "HSET j f v", "BEGIN", "DEL k", "HSET k f v", "SET j now", "ROLLBACK",
      "GET k", "HGET j f", "GET j"],
     ["OK", I(1), "OK", I(1), I(1), "OK", "OK", '"str"', '"v"', "ERR wrong type"])
case(H2, "rollback-hash-expired-meanwhile", "hash-transactions",
     ["HSET h a 1", "EXPIRE h 5", "BEGIN", "HSET h b 2", "TICK 5", "ROLLBACK", "EXISTS h",
      "HGETALL h"],
     [I(1), I(1), "OK", I(1), I(5), "OK", I(0), "(hash) 0"])
case(H2, "rollback-hash-expiry", "hash-transactions",
     ["HSET h a 1", "BEGIN", "EXPIRE h 4", "HSET h a 2", "ROLLBACK", "TTL h", "HGET h a"],
     [I(1), "OK", I(1), I(0), "OK", I(-1), '"1"'])
case(H2, "commit-hash-changes", "hash-transactions",
     ["BEGIN", "HSET h a 1", "BEGIN", "HINCR h a 4", "COMMIT", "COMMIT", "ROLLBACK", "HGET h a"],
     ["OK", I(1), "OK", I(5), "OK", "OK", "ERR no transaction", '"5"'])
case(H2, "hash-strings-mixed-rollback", "hash-transactions",
     ["SET s 1", "HSET h f 1", "BEGIN", "INCR s", "HINCR h f 1", "SET t x", "ROLLBACK", "GET s",
      "HGET h f", "GET t"],
     ["OK", I(1), "OK", I(2), I(2), "OK", "OK", '"1"', '"1"', "(nil)"])
steps(H2, "save-load-hash-with-ttl", "hash-snapshot",
      [([r'HSET h a 1 "b c" "x\ny"', "EXPIRE h 10", "TICK 2", "SET s v", "SAVE snap"],
        [I(2), I(1), I(2), "OK", "OK"]),
       (["LOAD snap", "HGETALL h", "TTL h", "GET s", "GET h", "TICK 8", "EXISTS h"],
        ["OK", "(hash) 2", '"a" "1"', r'"b c" "x\ny"', I(8), '"v"', "ERR wrong type", I(10),
         I(0)])])
steps(H2, "load-replaces-hashes", "hash-snapshot",
      [(["SET h str", "HSET g f v", "SAVE snap"], ["OK", I(1), "OK"]),
       (["HSET h a 1", "SET g x", "HSET z a 1", "LOAD snap", "GET h", "HGET g f", "KEYS *"],
        [I(1), "OK", I(1), "OK", '"str"', '"v"', "(list) 2", '"g"', '"h"'])])
steps(H2, "save-load-hash-then-modify", "hash-snapshot",
      [(["HSET h n 41 m x", "SAVE snap"], [I(2), "OK"]),
       (["LOAD snap", "HINCR h n 1", "HINCR h m 1", "HDEL h m", "HGETALL h", "LOAD snap",
         "HLEN h"],
        ["OK", I(42), NOTINT, I(1), "(hash) 1", '"n" "42"', "OK", I(2)])])
case(H2, "hash-in-transaction-snapshot-errors", "hash-snapshot",
     ["HSET h a 1", "BEGIN", "SAVE s", "HSET h b 2", "COMMIT", "SAVE s", "HDEL h a b",
      "LOAD s", "HLEN h"],
     [I(1), "OK", "ERR in transaction", I(1), "OK", "OK", I(2), "OK", I(2)])
case(H2, "hash-syntax-errors", "robustness",
     ['HSET h "a b', 'HSET h a"b c', r'HGET h "\q"', "HLEN h"],
     ["ERR syntax error"] * 3 + [I(0)])
case(H2, "big-hash", "robustness",
     ["HSET big " + " ".join(f"f{i:04d} {i}" for i in range(1500)), "HLEN big",
      "HGET big f0999", "HDEL big " + " ".join(f"f{i:04d}" for i in range(0, 1500, 2)),
      "HLEN big"],
     [I(1500), I(1500), '"999"', I(750), I(750)])


# PHASE3-START
# ------------------------------------------------------------------ phase 3: lists
E3, H3 = "spec3/examples", "cases/phase3"
L = lambda n: f"(list) {n}"  # noqa: E731
WT = "ERR wrong type"

case(E3, "readme-list-example", "lists",
     ["RPUSH queue a b c", "LPUSH queue start", "LRANGE queue 0 -1", "RPOP queue 2",
      "LINDEX queue -1", "LLEN queue"],
     [I(3), I(4), L(4), '"start"', '"a"', '"b"', '"c"', L(2), '"c"', '"b"', '"a"', I(2)])
case(E3, "pop-forms", "list-pop",
     ["RPUSH l a b c d", "LPOP l", "LPOP l 2", "RPOP l", "LPOP nope", "LPOP nope 2", "LLEN l"],
     [I(4), '"a"', L(2), '"b"', '"c"', '"d"', "(nil)", L(0), I(0)])
case(E3, "lrange-indexes", "list-range",
     ["RPUSH l a b c d", "LRANGE l -2 -1", "LRANGE l 1 1", "LRANGE l 2 100", "LRANGE l 3 1",
      "LRANGE nope 0 -1"],
     [I(4), L(2), '"c"', '"d"', L(1), '"b"', L(2), '"c"', '"d"', L(0), L(0)])
case(E3, "list-wrong-type", "list-wrong-type",
     ["SET s v", "RPUSH l x", "LPUSH s a", "GET l", "HGET l f", "LLEN s"],
     ["OK", I(1), WT, WT, WT, WT])
case(E3, "lset-and-errors", "lists",
     ["RPUSH l a b", "LSET l 1 B", "LSET l 2 c", "LSET nope 0 c", "LPOP l -1", "LRANGE l 0 -1"],
     [I(2), "OK", "ERR index out of range", "ERR no such key", "ERR invalid count", L(2), '"a"',
      '"B"'])
case(E3, "list-expiry-and-keys", "list-expiry",
     ["RPUSH l a", "SET s 1", "EXPIRE l 5", "TTL l", "KEYS *", "TICK 5", "LLEN l", "KEYS *"],
     [I(1), "OK", I(1), I(5), L(2), '"l"', '"s"', I(5), I(0), L(1), '"s"'])

case(H3, "lpush-one-at-a-time", "lists",
     ["LPUSH l a b c", "LRANGE l 0 -1", "LPUSH l x y", "LRANGE l 0 1"],
     [I(3), L(3), '"c"', '"b"', '"a"', I(5), L(2), '"y"', '"x"'])
case(H3, "rpush-order-and-repeats", "lists",
     ["RPUSH l a b a", "RPUSH l a", "LRANGE l 0 -1", "LLEN l"],
     [I(3), I(4), L(4), '"a"', '"b"', '"a"', '"a"', I(4)])
case(H3, "list-arity", "lists",
     ["LPUSH l", "RPUSH", "LPOP", "LPOP l 1 2", "RPOP l 1 2", "LLEN", "LLEN l x", "LINDEX l",
      "LINDEX l 0 1", "LRANGE l 0", "LRANGE l 0 1 2", "LSET l 0", "EXISTS l"],
     [WRONG] * 12 + [I(0)])
case(H3, "list-element-quoting", "lists",
     [r'RPUSH l "a b" "" "q\"x" "n\nl" back\slash', "LRANGE l 0 -1", "LINDEX l 1", "LPOP l"],
     [I(5), L(5), '"a b"', '""', r'"q\"x"', r'"n\nl"', r'"back\\slash"', '""', '"a b"'])
case(H3, "list-commands-case-insensitive", "lists",
     ["rpush L a", "lrange L 0 -1", "LlEn L", "lindex L 0", "lpop L", "rPoP L"],
     [I(1), L(1), '"a"', I(1), '"a"', '"a"', "(nil)"])
case(H3, "lrange-negative-indexes", "list-range",
     ["RPUSH l a b c d e", "LRANGE l -2 -1", "LRANGE l -3 2", "LRANGE l 1 -2", "LRANGE l -1 -2",
      "LRANGE l -6 0"],
     [I(5), L(2), '"d"', '"e"', L(1), '"c"', L(3), '"b"', '"c"', '"d"', L(0), L(1), '"a"'])
case(H3, "lrange-clamping", "list-range",
     ["RPUSH l a b c", "LRANGE l -100 1", "LRANGE l 1 100", "LRANGE l -100 -100", "LRANGE l 3 5",
      "LRANGE l 2 1", "LRANGE l -100 100", "LRANGE l -4 1", "LRANGE l -5 -2"],
     [I(3), L(2), '"a"', '"b"', L(2), '"b"', '"c"', L(0), L(0), L(0), L(3), '"a"', '"b"', '"c"',
      L(2), '"a"', '"b"', L(2), '"a"', '"b"'])
case(H3, "lrange-64-bit-extremes", "list-range",
     ["RPUSH l a b c", f"LRANGE l 0 {MAX}", f"LRANGE l {MIN} {MAX}", f"LRANGE l {MIN} {MIN}",
      f"LRANGE l {MAX} {MAX}", f"LRANGE l {MIN} -1", "LRANGE l 0 9223372036854775808"],
     [I(3), L(3), '"a"', '"b"', '"c"', L(3), '"a"', '"b"', '"c"', L(0), L(0), L(3), '"a"', '"b"',
      '"c"', NOTINT])
case(H3, "lindex-positions", "list-range",
     ["RPUSH l a b c", "LINDEX l 0", "LINDEX l -1", "LINDEX l -3", "LINDEX l -4", "LINDEX l 3",
      f"LINDEX l {MIN}", f"LINDEX l {MAX}", "LINDEX nope 0", "LINDEX l x", "LINDEX l 01"],
     [I(3), '"a"', '"c"', '"a"', "(nil)", "(nil)", "(nil)", "(nil)", "(nil)", NOTINT, NOTINT])
case(H3, "missing-list-reads", "list-range",
     ["LRANGE nope 0 -1", "LRANGE nope x 1", "LLEN nope", "RPOP nope", "RPOP nope 0", "EXISTS nope"],
     [L(0), NOTINT, I(0), "(nil)", L(0), I(0)])
case(H3, "pop-count-order", "list-pop",
     ["RPUSH l a b c d e", "LPOP l 2", "RPOP l 2", "LRANGE l 0 -1"],
     [I(5), L(2), '"a"', '"b"', L(2), '"e"', '"d"', L(1), '"c"'])
case(H3, "pop-count-past-the-end", "list-pop",
     ["RPUSH l a b", "RPOP l 10", "EXISTS l", "LPOP l 3", "LPOP l"],
     [I(2), L(2), '"b"', '"a"', I(0), L(0), "(nil)"])
case(H3, "pop-count-zero-and-negative", "list-pop",
     ["RPUSH l a", "LPOP l 0", "LLEN l", "LPOP l -1", "RPOP l x", "LPOP nope -1", "RPOP l -0",
      "LLEN l"],
     [I(1), L(0), I(1), "ERR invalid count", NOTINT, "ERR invalid count", NOTINT, I(1)])
case(H3, "pop-last-element-removes-key", "list-pop",
     ["RPUSH l a", "EXPIRE l 9", "LPOP l", "EXISTS l", "TTL l", "KEYS *", "LLEN l", "RPUSH l b",
      "TTL l"],
     [I(1), I(1), '"a"', I(0), I(-2), L(0), I(0), I(1), I(-1)])
case(H3, "lset-positions-and-errors", "lists",
     ["RPUSH l a b c", "LSET l 0 x", "LSET l -1 z", "LSET l 3 q", "LSET l -4 q", "LRANGE l 0 -1",
      "LSET nope 0 v", "LSET l x v", "LSET nope x v"],
     [I(3), "OK", "OK", "ERR index out of range", "ERR index out of range", L(3), '"x"', '"b"',
      '"z"', "ERR no such key", NOTINT, NOTINT])
case(H3, "list-commands-on-string", "list-wrong-type",
     ["SET s v", "LPUSH s a", "RPUSH s a", "LPOP s", "RPOP s 2", "LLEN s", "LINDEX s 0",
      "LRANGE s 0 -1", "LSET s 0 x", "GET s"],
     ["OK"] + [WT] * 8 + ['"v"'])
case(H3, "list-commands-on-hash", "list-wrong-type",
     ["HSET h f v", "LPUSH h a", "LLEN h", "LRANGE h 0 1", "LPOP h", "HGET h f"],
     [I(1), WT, WT, WT, WT, '"v"'])
case(H3, "string-and-hash-commands-on-list", "list-wrong-type",
     ["RPUSH l a", "GET l", "INCR l", "HGET l f", "HSET l f v", "HLEN l", "HGETALL l",
      "HINCR l f 1", "HDEL l f", "LLEN l"],
     [I(1)] + [WT] * 8 + [I(1)])
case(H3, "list-arguments-before-type", "list-wrong-type",
     ["SET s v", "LPOP s -1", "LINDEX s x", "LRANGE s 0 x", "LSET s x v", "LSET s 0 v",
      "INCR l x", "RPUSH l a", "INCR l x"],
     ["OK", "ERR invalid count", NOTINT, NOTINT, NOTINT, WT, NOTINT, I(1), NOTINT])
case(H3, "set-replaces-list", "list-wrong-type",
     ["RPUSH l a b", "SET l str", "GET l", "LLEN l", "TTL l", "DEL l", "RPUSH l c", "LLEN l"],
     [I(2), "OK", '"str"', WT, I(-1), I(1), I(1), I(1)])
case(H3, "emptied-list-has-no-type", "list-wrong-type",
     ["RPUSH l a", "RPOP l", "HSET l f v", "LPUSH l x", "HDEL l f", "LPUSH l x"],
     [I(1), '"a"', I(1), WT, I(1), I(1)])
case(H3, "list-expires-at-boundary", "list-expiry",
     ["RPUSH l a b", "EXPIRE l 3", "TICK 2", "LLEN l", "TICK 1", "LLEN l", "LRANGE l 0 -1",
      "EXISTS l", "LPOP l"],
     [I(2), I(1), I(2), I(2), I(3), I(0), L(0), I(0), "(nil)"])
case(H3, "list-writes-keep-ttl", "list-expiry",
     ["RPUSH l a", "EXPIRE l 10", "TICK 4", "LPUSH l b", "RPUSH l c", "LSET l 0 z", "LPOP l",
      "TTL l"],
     [I(1), I(1), I(4), I(2), I(3), "OK", '"z"', I(6)])
case(H3, "expired-list-starts-fresh", "list-expiry",
     ["RPUSH l a b", "EXPIRE l 2", "TICK 2", "RPUSH l c", "LRANGE l 0 -1", "TTL l", "RPUSH m a",
      "EXPIRE m 1", "TICK 1", "SET m v", "TTL m", "GET m"],
     [I(2), I(1), I(2), I(1), L(1), '"c"', I(-1), I(1), I(1), I(3), "OK", I(-1), '"v"'])
case(H3, "keys-del-exists-with-lists", "list-expiry",
     ["RPUSH l a", "SET s 1", "HSET h f v", "KEYS *", "EXISTS l l s", "DEL l h", "KEYS *"],
     [I(1), "OK", I(1), L(3), '"h"', '"l"', '"s"', I(3), I(2), L(1), '"s"'])
case(H3, "rollback-push-and-pop", "list-transactions",
     ["RPUSH l a b", "BEGIN", "RPUSH l c", "LPOP l", "LRANGE l 0 -1", "ROLLBACK",
      "LRANGE l 0 -1"],
     [I(2), "OK", I(3), '"a"', L(2), '"b"', '"c"', "OK", L(2), '"a"', '"b"'])
case(H3, "rollback-emptied-list", "list-transactions",
     ["RPUSH l a", "BEGIN", "LPOP l", "EXISTS l", "ROLLBACK", "LRANGE l 0 -1"],
     [I(1), "OK", '"a"', I(0), "OK", L(1), '"a"'])
case(H3, "rollback-lset", "list-transactions",
     ["RPUSH l a b", "BEGIN", "LSET l 0 x", "LSET l 1 y", "RPOP l 0", "ROLLBACK", "LRANGE l 0 -1"],
     [I(2), "OK", "OK", "OK", L(0), "OK", L(2), '"a"', '"b"'])
case(H3, "nested-list-rollback", "list-transactions",
     ["RPUSH l a", "BEGIN", "RPUSH l b", "BEGIN", "RPUSH l c", "ROLLBACK", "LRANGE l 0 -1",
      "COMMIT", "LRANGE l 0 -1"],
     [I(1), "OK", I(2), "OK", I(3), "OK", L(2), '"a"', '"b"', "OK", L(2), '"a"', '"b"'])
case(H3, "inner-list-commit-outer-rollback", "list-transactions",
     ["RPUSH l a", "BEGIN", "BEGIN", "LPUSH l z", "COMMIT", "LINDEX l 0", "ROLLBACK",
      "LRANGE l 0 -1"],
     [I(1), "OK", "OK", I(2), "OK", '"z"', "OK", L(1), '"a"'])
case(H3, "rollback-list-type-change", "list-transactions",
     ["RPUSH l a", "BEGIN", "DEL l", "SET l s", "ROLLBACK", "LRANGE l 0 -1", "GET l"],
     [I(1), "OK", I(1), "OK", "OK", L(1), '"a"', WT])
case(H3, "rollback-list-expired-meanwhile", "list-transactions",
     ["RPUSH l a", "EXPIRE l 3", "BEGIN", "RPUSH l b", "TICK 3", "ROLLBACK", "EXISTS l"],
     [I(1), I(1), "OK", I(2), I(3), "OK", I(0)])
steps(H3, "save-load-lists", "list-snapshot",
      [([r'RPUSH l "a b" "" "x\ny" c', "EXPIRE l 10", "LPUSH m z", "TICK 4", "SAVE snap"],
        [I(4), I(1), I(1), I(4), "OK"]),
       (["LOAD snap", "LRANGE l 0 -1", "TTL l", "LRANGE m 0 -1", "TICK 6", "EXISTS l m"],
        ["OK", L(4), '"a b"', '""', r'"x\ny"', '"c"', I(6), L(1), '"z"', I(10), I(1)])])
steps(H3, "save-load-all-three-types", "list-snapshot",
      [(["SET s 1", "HSET h f v", "RPUSH l a", "EXPIRE h 20", "SAVE snap"],
        ["OK", I(1), I(1), I(1), "OK"]),
       (["LOAD snap", "KEYS *", "TTL h", "LPOP l", "LOAD snap", "LLEN l", "HGET h f"],
        ["OK", L(3), '"h"', '"l"', '"s"', I(20), '"a"', "OK", I(1), '"v"'])])
steps(H3, "load-replaces-lists", "list-snapshot",
      [(["SET l str", "SAVE snap"], ["OK", "OK"]),
       (["RPUSH l a", "RPUSH k b", "LOAD snap", "GET l", "EXISTS k"],
        [I(1), I(1), "OK", '"str"', I(0)])])
case(H3, "big-list", "robustness",
     ["RPUSH big " + " ".join(f"e{i:04d}" for i in range(2000)), "LRANGE big 1998 -1",
      "LINDEX big -2000", "RPOP big 3", "LLEN big", "LPUSH big x y", "LRANGE big 0 2"],
     [I(2000), L(2), '"e1998"', '"e1999"', '"e0000"', L(3), '"e1999"', '"e1998"', '"e1997"',
      I(1997), I(1999), L(3), '"y"', '"x"', '"e0000"'])
case(H3, "list-syntax-errors", "robustness",
     ['RPUSH l "a', 'LRANGE l 0 "-1', 'LSET l 0 x"y', "LLEN l"],
     ["ERR syntax error"] * 3 + [I(0)])
# PHASE3-END
# PHASE4-START
# ------------------------------------------------------------------ phase 4: databases
E4, H4 = "spec4/examples", "cases/phase4"
BADDB = "ERR invalid database"

case(E4, "readme-database-example", "databases",
     ["SET name ada", "SELECT 1", "GET name", "SET city paris", "DBSIZE", "MOVE city 0",
      "SELECT 0", "GET city", "GET name"],
     ["OK", "OK", "(nil)", "OK", I(1), I(1), "OK", '"paris"', '"ada"'])
case(E4, "select-errors", "databases",
     ["SELECT 16", "SELECT -1", "SELECT x", "SELECT 15", "DBSIZE"],
     [BADDB, BADDB, NOTINT, "OK", I(0)])
case(E4, "flush-commands", "databases",
     ["SET a 1", "SELECT 1", "SET b 2", "FLUSHDB", "DBSIZE", "SELECT 0", "GET a", "FLUSHALL",
      "DBSIZE"],
     ["OK", "OK", "OK", "OK", I(0), "OK", '"1"', "OK", I(0)])
case(E4, "move-forms", "databases",
     ["SET a 1", "MOVE a 3", "MOVE a 3", "SET b 2", "MOVE b 0", "SELECT 3", "GET a"],
     ["OK", I(1), I(0), "OK", "ERR same database", "OK", '"1"'])
case(E4, "keys-per-database", "databases",
     ["SET a 1", "SET b 1", "SELECT 2", "RPUSH a x", "KEYS *", "SELECT 0", "KEYS *"],
     ["OK", "OK", "OK", I(1), L(1), '"a"', "OK", L(2), '"a"', '"b"'])

case(H4, "databases-are-independent", "databases",
     ["SET k s", "SELECT 1", "HSET k f v", "SELECT 2", "RPUSH k x", "SELECT 0", "GET k",
      "SELECT 1", "HGET k f", "GET k", "SELECT 2", "LLEN k", "DBSIZE", "MOVE k 0", "LLEN k"],
     ["OK", "OK", I(1), "OK", I(1), "OK", '"s"', "OK", '"v"', WT, "OK", I(1), I(1), I(0), I(1)])
case(H4, "select-range", "databases",
     ["SELECT 0", "SELECT 15", "SELECT 16", "SELECT -1", "SELECT 99999999999999999999",
      "SELECT 01", "SELECT +1", "SELECT x", "SELECT", "SELECT 1 2", "DBSIZE x"],
     ["OK", "OK", BADDB, BADDB, NOTINT, NOTINT, NOTINT, NOTINT, WRONG, WRONG, WRONG])
case(H4, "selection-lasts", "databases",
     ["SELECT 3", "SET a 1", "KEYS *", "SELECT 0", "KEYS *", "EXISTS a"],
     ["OK", "OK", L(1), '"a"', "OK", L(0), I(0)])
case(H4, "clock-is-shared", "databases",
     ["SELECT 1", "SET a 1 EX 5", "SELECT 0", "TICK 5", "SELECT 1", "EXISTS a", "TICK 0"],
     ["OK", "OK", "OK", I(5), "OK", I(0), I(5)])
case(H4, "dbsize-counts-live-keys", "databases",
     ["SET a 1", "SET b 2 EX 2", "HSET h f v", "RPUSH l x", "DBSIZE", "TICK 2", "DBSIZE", "DEL a",
      "DBSIZE", "SELECT 1", "DBSIZE"],
     ["OK", "OK", I(1), I(1), I(4), I(2), I(3), I(1), I(2), "OK", I(0)])
case(H4, "flushdb-only-selected", "databases",
     ["SET a 1", "SELECT 1", "SET a 2", "SET b 3", "FLUSHDB", "DBSIZE", "GET a", "SELECT 0",
      "GET a", "TICK 0"],
     ["OK", "OK", "OK", "OK", "OK", I(0), "(nil)", "OK", '"1"', I(0)])
case(H4, "flushall-every-database", "databases",
     ["SET a 1", "SELECT 5", "HSET h f v", "FLUSHALL", "DBSIZE", "SELECT 0", "DBSIZE",
      "FLUSHALL", "FLUSHDB x"],
     ["OK", "OK", I(1), "OK", I(0), "OK", I(0), "OK", WRONG])
case(H4, "move-keeps-value-and-expiry", "move",
     ["SET a 1 EX 10", "TICK 3", "MOVE a 4", "EXISTS a", "SELECT 4", "GET a", "TTL a"],
     ["OK", I(3), I(1), I(0), "OK", '"1"', I(7)])
case(H4, "move-target-exists", "move",
     ["SET a 1", "SELECT 2", "SET a 2", "SELECT 0", "MOVE a 2", "GET a", "SELECT 2", "GET a"],
     ["OK", "OK", "OK", "OK", I(0), '"1"', "OK", '"2"'])
case(H4, "move-missing-and-errors", "move",
     ["MOVE nope 1", "SET a 1", "MOVE a 0", "MOVE a 16", "MOVE a x", "MOVE a", "MOVE nope 0",
      "GET a"],
     [I(0), "OK", "ERR same database", BADDB, NOTINT, WRONG, "ERR same database", '"1"'])
case(H4, "move-all-types", "move",
     ["HSET h f v", "RPUSH l a b", "MOVE h 1", "MOVE l 1", "SELECT 1", "HGETALL h",
      "LRANGE l 0 -1", "KEYS *"],
     [I(1), I(2), I(1), I(1), "OK", "(hash) 1", '"f" "v"', L(2), '"a"', '"b"', L(2), '"h"',
      '"l"'])
case(H4, "move-over-expired-target", "move",
     ["SELECT 1", "SET a old EX 1", "SELECT 0", "SET a new", "TICK 1", "MOVE a 1", "SELECT 1",
      "GET a"],
     ["OK", "OK", "OK", "OK", I(1), I(1), "OK", '"new"'])
case(H4, "types-are-per-database", "databases",
     ["SET k s", "SELECT 1", "LPUSH k x", "SELECT 0", "LPUSH k x", "EXISTS k"],
     ["OK", "OK", I(1), "OK", WT, I(1)])
case(H4, "rollback-across-databases", "db-transactions",
     ["SET a 1", "BEGIN", "SET a 2", "SELECT 1", "SET a 3", "SET b 4", "ROLLBACK", "GET a",
      "DBSIZE", "SELECT 0", "GET a"],
     ["OK", "OK", "OK", "OK", "OK", "OK", "OK", "(nil)", I(0), "OK", '"1"'])
case(H4, "select-is-not-rolled-back", "db-transactions",
     ["BEGIN", "SELECT 3", "ROLLBACK", "SET x 1", "DBSIZE", "SELECT 0", "DBSIZE"],
     ["OK", "OK", "OK", "OK", I(1), "OK", I(0)])
case(H4, "rollback-flushdb", "db-transactions",
     ["SET a 1", "HSET h f v", "BEGIN", "FLUSHDB", "DBSIZE", "ROLLBACK", "DBSIZE", "HGET h f"],
     ["OK", I(1), "OK", "OK", I(0), "OK", I(2), '"v"'])
case(H4, "rollback-flushall", "db-transactions",
     ["SET a 1", "SELECT 1", "SET b 2", "BEGIN", "FLUSHALL", "ROLLBACK", "GET b", "SELECT 0",
      "GET a"],
     ["OK", "OK", "OK", "OK", "OK", "OK", '"2"', "OK", '"1"'])
case(H4, "rollback-move", "db-transactions",
     ["SET a 1 EX 9", "BEGIN", "MOVE a 1", "ROLLBACK", "GET a", "TTL a", "SELECT 1", "EXISTS a"],
     ["OK", "OK", I(1), "OK", '"1"', I(9), "OK", I(0)])
case(H4, "nested-transactions-across-databases", "db-transactions",
     ["SELECT 1", "SET a 1", "BEGIN", "SELECT 2", "SET a 2", "BEGIN", "SELECT 1", "SET a 3",
      "COMMIT", "ROLLBACK", "GET a", "SELECT 2", "EXISTS a"],
     ["OK", "OK", "OK", "OK", "OK", "OK", "OK", "OK", "OK", "OK", '"1"', "OK", I(0)])
case(H4, "rollback-flush-with-expired-key", "db-transactions",
     ["SET a 1 EX 3", "SET b 2", "BEGIN", "FLUSHDB", "TICK 3", "ROLLBACK", "DBSIZE", "KEYS *"],
     ["OK", "OK", "OK", "OK", I(3), "OK", I(1), L(1), '"b"'])
case(H4, "commit-across-databases", "db-transactions",
     ["BEGIN", "SET a 0", "SELECT 6", "SET a 6", "COMMIT", "ROLLBACK", "GET a", "SELECT 0",
      "GET a"],
     ["OK", "OK", "OK", "OK", "OK", "ERR no transaction", '"6"', "OK", '"0"'])
steps(H4, "save-load-every-database", "db-snapshot",
      [(["SET a 0", "SELECT 7", "SET a 7 EX 10", "HSET h f v", "SELECT 15", "RPUSH l x", "TICK 2",
         "SAVE snap"], ["OK", "OK", "OK", I(1), "OK", I(1), I(2), "OK"]),
       (["LOAD snap", "GET a", "SELECT 7", "GET a", "TTL a", "DBSIZE", "SELECT 15", "LLEN l"],
        ["OK", '"0"', "OK", '"7"', I(8), I(2), "OK", I(1)])])
steps(H4, "load-keeps-selection", "db-snapshot",
      [(["SET a 1", "SAVE snap"], ["OK", "OK"]),
       (["SELECT 4", "SET z 1", "LOAD snap", "DBSIZE", "GET a", "SELECT 0", "GET a"],
        ["OK", "OK", "OK", I(0), "(nil)", "OK", '"1"'])])
steps(H4, "save-from-another-database", "db-snapshot",
      [(["SELECT 2", "SET a 2", "SAVE snap"], ["OK", "OK", "OK"]),
       (["LOAD snap", "DBSIZE", "SELECT 2", "GET a"], ["OK", I(0), "OK", '"2"'])])
case(H4, "flushall-then-load", "db-snapshot",
     ["SET a 1", "SELECT 3", "SET b 3", "SAVE snap", "FLUSHALL", "LOAD snap", "GET b", "SELECT 0",
      "GET a"],
     ["OK", "OK", "OK", "OK", "OK", "OK", '"3"', "OK", '"1"'])
case(H4, "snapshot-in-transaction-after-select", "db-snapshot",
     ["BEGIN", "SELECT 1", "SAVE s", "LOAD s", "ROLLBACK", "SAVE s", "DBSIZE"],
     ["OK", "OK", "ERR in transaction", "ERR in transaction", "OK", "OK", I(0)])
case(H4, "exists-duplicates-in-other-database", "databases",
     ["SELECT 1", "SET a 1", "EXISTS a a", "SELECT 0", "EXISTS a a"],
     ["OK", "OK", I(2), "OK", I(0)])
case(H4, "keys-sorted-per-database", "databases",
     ["SELECT 9", "SET b 1", "SET a 1", "KEYS *", "SELECT 8", "KEYS *"],
     ["OK", "OK", "OK", L(2), '"a"', '"b"', "OK", L(0)])
case(H4, "database-arity", "robustness",
     ["SELECT", "DBSIZE 1", "FLUSHDB x", "FLUSHALL x", "MOVE a", "MOVE a 1 2", "DBSIZE"],
     [WRONG] * 6 + [I(0)])
case(H4, "database-commands-case-insensitive", "robustness",
     ["select 1", "set a 1", "dbsize", "move a 0", "Select 0", "get a", "flushALL", "Get a"],
     ["OK", "OK", I(1), I(1), "OK", '"1"', "OK", "(nil)"])
case(E4, "swap-and-keyspace", "databases",
     ["SET a 1", "SELECT 4", "SET b 2 EX 9", "KEYSPACE", "SWAPDB 0 4", "KEYS *", "KEYSPACE"],
     ["OK", "OK", "OK", L(2), "db0 keys=1 expires=0", "db4 keys=1 expires=1", "OK", L(1), '"a"',
      L(2), "db0 keys=1 expires=1", "db4 keys=1 expires=0"])
case(H4, "swapdb-moves-everything", "swapdb",
     ["SET a 1", "SELECT 1", "HSET h f v", "SWAPDB 0 1", "GET a", "HGET h f", "SELECT 0",
      "HGET h f", "EXISTS a"],
     ["OK", "OK", I(1), "OK", '"1"', "(nil)", "OK", '"v"', I(0)])
case(H4, "swapdb-expiry-and-arguments", "swapdb",
     ["SET a 1 EX 5", "SWAPDB 0 3", "EXISTS a", "SELECT 3", "TTL a", "SWAPDB 3 3", "GET a",
      "SWAPDB 3 16", "SWAPDB x 1", "SWAPDB 1"],
     ["OK", "OK", I(0), "OK", I(5), "OK", '"1"', BADDB, NOTINT, WRONG])
case(H4, "swapdb-rollback", "db-transactions",
     ["SET a 0", "SELECT 2", "SET a 2", "BEGIN", "SWAPDB 0 2", "GET a", "ROLLBACK", "GET a",
      "SELECT 0", "GET a"],
     ["OK", "OK", "OK", "OK", "OK", '"0"', "OK", '"2"', "OK", '"0"'])
case(H4, "swapdb-skips-expired-keys", "swapdb",
     ["SET a 1 EX 2", "SET b 2", "TICK 2", "SWAPDB 0 9", "DBSIZE", "SELECT 9", "KEYS *"],
     ["OK", "OK", I(2), "OK", I(0), "OK", L(1), '"b"'])
case(H4, "keyspace-format", "keyspace",
     ["KEYSPACE", "SET a 1", "SET b 1 EX 9", "SELECT 12", "RPUSH l x", "KEYSPACE", "TICK 9",
      "KEYSPACE", "KEYSPACE x"],
     [L(0), "OK", "OK", "OK", I(1), L(2), "db0 keys=2 expires=1", "db12 keys=1 expires=0", I(9),
      L(2), "db0 keys=1 expires=0", "db12 keys=1 expires=0", WRONG])
case(H4, "keyspace-after-swap-and-flush", "keyspace",
     ["SET a 1", "SELECT 10", "SET b 1", "SET c 1", "SWAPDB 0 10", "KEYSPACE", "FLUSHALL",
      "KEYSPACE"],
     ["OK", "OK", "OK", "OK", "OK", L(2), "db0 keys=2 expires=0", "db10 keys=1 expires=0", "OK",
      L(0)])
# PHASE4-END
# PHASE5-START
# ------------------------------------------------------------------ phase 5: behaviour changes
E5, H5 = "spec5/examples", "cases/phase5"
SYN = "ERR syntax error"
# (the harness splits these files on whitespace, so they carry no comments)
LISTS["spec5/REMOVE_EXAMPLES.txt"] = ["expire-command.json"]
LISTS["cases/phase5/SUPERSEDES.txt"] = [
    "phase1/set-without-ex-clears-ttl", "phase1/rollback-restores-ttl",
    "phase1/nested-rollback-with-expiry", "phase2/set-replaces-hash",
    "phase1/plus-sign-rejected", "phase2/hincr-integer-syntax", "phase4/select-range",
    "phase1/tab-is-ordinary", "phase1/bad-escapes"]

case(E5, "expire-persist-set", "expiry-changes",
     ["SET a 1", "EXPIRE a 30", "EXPIRE nope 30", "TTL a", "SET a 2", "TTL a", "PERSIST a",
      "TTL a", "SET a 1 EX 0"],
     ["OK", I(1), I(0), I(30), "OK", I(30), I(1), I(-1), "ERR invalid time"])
case(E5, "control-characters-printed", "escapes",
     ["SET k a\tb", "GET k", "SET bell \x07", "GET bell"],
     ["OK", '"a\\tb"', "OK", '"\\x07"'])
case(E5, "plus-sign-delta", "plus-arguments", ["INCR n +5", "INCR n -2", "GET n"],
     [I(5), I(3), '"3"'])
case(E5, "expireat-and-expiretime", "expiry-changes",
     ["SET a 1", "TICK 10", "EXPIREAT a 25", "EXPIRETIME a", "TTL a", "EXPIRETIME nope",
      "EXPIREAT a 5", "GET a"],
     ["OK", I(10), I(1), I(25), I(15), I(-2), I(1), "(nil)"])

# replacements for the superseded cases (same scripts where possible)
case(H5, "set-keeps-ttl", "expiry-changes",
     ["SET a 1 EX 5", "SET a 2", "TTL a", "TICK 5", "GET a", "SET a 3", "TTL a"],
     ["OK", "OK", I(5), I(5), "(nil)", "OK", I(-1)])
case(H5, "rollback-restores-ttl-v5", "expiry-changes",
     ["SET a 1 EX 10", "BEGIN", "SET a 2", "TTL a", "PERSIST a", "TTL a", "ROLLBACK", "TTL a",
      "GET a"],
     ["OK", "OK", "OK", I(10), I(1), I(-1), "OK", I(10), '"1"'])
case(H5, "nested-rollback-with-expiry-v5", "expiry-changes",
     ["SET a 1 EX 8", "BEGIN", "SET a 2", "PERSIST a", "BEGIN", "SET a 3 EX 100", "TICK 5",
      "ROLLBACK", "TTL a", "ROLLBACK", "TTL a", "GET a"],
     ["OK", "OK", "OK", I(1), "OK", "OK", I(5), "OK", I(-1), "OK", I(3), '"1"'])
case(H5, "set-replaces-hash-keeps-ttl", "expiry-changes",
     ["HSET h a 1", "EXPIRE h 10", "SET h str", "GET h", "TTL h", "HGET h a", "HLEN h"],
     [I(1), I(1), "OK", '"str"', I(10), WT, WT])
case(H5, "plus-sign-arguments", "plus-arguments",
     ["SET n 5", "INCR n +5", "SET p +5", "INCR p", "GET p", "TICK +1", "INCR n ++5",
      "INCR n +-5", "INCR n +", "INCR n +007", "INCR n +0", "INCR n -0"],
     ["OK", I(10), "OK", NOTINT, '"+5"', I(1), NOTINT, NOTINT, NOTINT, NOTINT, I(10), NOTINT])
case(H5, "hincr-integer-syntax-v5", "plus-arguments",
     ["HSET h a abc b 007 c +1 d -0 e \" 5\"", "HINCR h a 1", "HINCR h b 1", "HINCR h c 1",
      "HINCR h d 1", "HINCR h e 1", "HINCR h z +1", "HINCR h z 01", "HGET h b", "HLEN h"],
     [I(5)] + [NOTINT] * 5 + [I(1), NOTINT, '"007"', I(6)])
case(H5, "select-range-v5", "plus-arguments",
     ["SELECT 0", "SELECT 15", "SELECT 16", "SELECT -1", "SELECT 99999999999999999999",
      "SELECT 01", "SELECT +1", "SELECT x", "SELECT", "SELECT 1 2", "DBSIZE x"],
     ["OK", "OK", BADDB, BADDB, NOTINT, NOTINT, "OK", NOTINT, WRONG, WRONG, WRONG])
case(H5, "tab-and-control-characters", "escapes",
     ["SET\tk v", "SET k a\tb", "GET k", 'SET t "\t"', "GET t", r'SET c "\x00\x1f\x7f\r"',
      "GET c", r'SET u "é\xe9"', "GET u"],
     ["ERR unknown command", "OK", r'"a\tb"', "OK", r'"\t"', "OK", r'"\x00\x1f\x7f\r"', "OK",
      '"éé"'])
case(H5, "new-escapes-and-bad-ones", "escapes",
     [r'SET k "a\tb"', r'SET k "\x41"', r'SET k "\u00e9"', 'SET k "abc\\', "GET k"],
     ["OK", "OK", SYN, SYN, '"A"'])

# new behaviour
case(H5, "set-keeps-ttl-of-any-type", "expiry-changes",
     ["RPUSH l a", "EXPIRE l 7", "SET l s", "TTL l", "HSET h f v", "EXPIRE h 4", "SET h s",
      "TTL h", "GET h"],
     [I(1), I(1), "OK", I(7), I(1), I(1), "OK", I(4), '"s"'])
case(H5, "set-on-expired-key-starts-fresh", "expiry-changes",
     ["SET a 1 EX 2", "TICK 2", "SET a 2", "TTL a", "GET a"],
     ["OK", I(2), "OK", I(-1), '"2"'])
case(H5, "set-ex-still-sets-ttl", "expiry-changes",
     ["SET a 1 EX 5", "SET a 2 EX 50", "TTL a", "SET a 3", "TTL a", "INCR a", "TTL a"],
     ["OK", "OK", I(50), "OK", I(50), I(4), I(50)])
case(H5, "set-keeps-ttl-per-database", "expiry-changes",
     ["SELECT 1", "SET a 1 EX 9", "SELECT 0", "SET a 2", "TTL a", "SELECT 1", "SET a 3", "TTL a"],
     ["OK", "OK", "OK", "OK", I(-1), "OK", "OK", I(9)])
case(H5, "persist-forms", "expiry-changes",
     ["PERSIST nope", "SET a 1", "PERSIST a", "EXPIRE a 5", "PERSIST a", "PERSIST a", "TTL a",
      "TICK 10", "GET a", "PERSIST", "PERSIST a b", "RPUSH l x", "EXPIRE l 3", "PERSIST l",
      "TTL l"],
     [I(0), "OK", I(0), I(1), I(1), I(0), I(-1), I(10), '"1"', WRONG, WRONG, I(1), I(1), I(1),
      I(-1)])
case(H5, "persist-rollback", "expiry-changes",
     ["SET a 1 EX 5", "BEGIN", "PERSIST a", "ROLLBACK", "TTL a", "BEGIN", "PERSIST a", "TICK 5",
      "GET a", "ROLLBACK", "GET a"],
     ["OK", "OK", I(1), "OK", I(5), "OK", I(1), I(5), '"1"', "OK", "(nil)"])
case(H5, "expireat-basics", "expiry-changes",
     ["SET a 1", "TICK 10", "EXPIREAT a 15", "TTL a", "EXPIRETIME a", "EXPIREAT nope 15",
      "TICK 5", "EXISTS a"],
     ["OK", I(10), I(1), I(5), I(15), I(0), I(15), I(0)])
case(H5, "expireat-now-or-past", "expiry-changes",
     ["SET a 1", "SET b 1", "TICK 10", "EXPIREAT a 10", "EXISTS a", "EXPIREAT b 3", "GET b",
      "EXPIREAT b 20", "SET c 1", "EXPIREAT c 0", "EXISTS c"],
     ["OK", "OK", I(10), I(1), I(0), I(1), "(nil)", I(0), "OK", I(1), I(0)])
case(H5, "expireat-arguments", "expiry-changes",
     ["SET a 1", "EXPIREAT a -1", "EXPIREAT a x", "EXPIREAT a +20", "EXPIRETIME a",
      "EXPIREAT a 9223372036854775808", f"EXPIREAT a {MAX}", "TTL a", "EXPIREAT a",
      "EXPIREAT nope -5"],
     ["OK", "ERR invalid time", NOTINT, I(1), I(20), NOTINT, I(1), I(MAX), WRONG,
      "ERR invalid time"])
case(H5, "expiretime-forms", "expiry-changes",
     ["EXPIRETIME nope", "SET a 1", "EXPIRETIME a", "TICK 3", "SET b 1 EX 4", "EXPIRETIME b",
      "TTL b", "HSET h f v", "EXPIREAT h 100", "EXPIRETIME h", "EXPIRETIME"],
     [I(-2), "OK", I(-1), I(3), "OK", I(7), I(4), I(1), I(1), I(100), WRONG])
case(H5, "expireat-transactions-and-databases", "expiry-changes",
     ["BEGIN", "SET a 1", "EXPIREAT a 5", "COMMIT", "SELECT 1", "EXPIREAT a 5", "SELECT 0",
      "EXPIRETIME a", "BEGIN", "EXPIREAT a 0", "EXISTS a", "ROLLBACK", "EXPIRETIME a"],
     ["OK", "OK", I(1), "OK", "OK", I(0), "OK", I(5), "OK", I(1), I(0), "OK", I(5)])
steps(H5, "snapshot-after-persist-and-expireat", "expiry-changes",
      [(["SET a 1 EX 5", "PERSIST a", "SET b 2", "EXPIREAT b 50", "SAVE s"],
        ["OK", I(1), "OK", I(1), "OK"]),
       (["LOAD s", "TTL a", "EXPIRETIME b"], ["OK", I(-1), I(50)])])
case(H5, "plus-in-every-argument", "plus-arguments",
     ["RPUSH l a b c", "LRANGE l +0 +1", "LINDEX l +2", "LSET l +1 B", "LPOP l +1",
      "SET s v EX +5", "TTL s", "EXPIRE s +9", "TICK +2", "SELECT +3", "SET z 1", "MOVE z +0",
      "SELECT +0", "HINCR h f +4", "INCR n +0", "LRANGE l 0 -1"],
     [I(3), L(2), '"a"', '"b"', '"c"', "OK", L(1), '"a"', "OK", I(5), I(1), I(2), "OK", "OK",
      I(1), "OK", I(4), I(0), L(2), '"B"', '"c"'])
case(H5, "plus-not-for-stored-values", "plus-arguments",
     ["SET n +5", "INCR n 1", "HSET h f +5", "HINCR h f 1", "RPUSH l +1", "LINDEX l 0", "SET m 5",
      "INCR m +-1", "INCR m -+1", 'INCR m "+ 1"', "GET m"],
     ["OK", NOTINT, I(1), NOTINT, I(1), '"+1"', "OK", NOTINT, NOTINT, NOTINT, '"5"'])
case(H5, "plus-and-the-64-bit-range", "plus-arguments",
     [f"INCR n +{MAX}", "INCR n +1", "INCR m +9223372036854775808", "TICK +0", "EXISTS m"],
     [I(MAX), "ERR overflow", NOTINT, I(0), I(0)])
case(H5, "escape-output-forms", "escapes",
     [r'SET k "\x00\x01\x1f\x7f"', "GET k", r'SET t "\t\r\n"', "GET t", r'SET u "\xe9\xff ~"',
      "GET u"],
     ["OK", r'"\x00\x01\x1f\x7f"', "OK", r'"\t\r\n"', "OK", '"éÿ ~"'])
case(H5, "hex-escape-input-rules", "escapes",
     [r'SET a "\x4A\x4a"', "GET a", r'SET b "\x4"', r'SET c "\x4g"', r'SET d "\xg4"',
      r'SET e "\X41"', r'SET f "\x"', "GET b"],
     ["OK", '"JJ"', SYN, SYN, SYN, SYN, SYN, "(nil)"])
case(H5, "escapes-in-keys-fields-and-elements", "escapes",
     [r'SET "k\t1" v', r'SET "k\x01" v', "KEYS k*", r'HSET h "f\r" "v\x7f"', "HGETALL h",
      r'RPUSH l "\x02"', "LRANGE l 0 -1", "LPOP l"],
     ["OK", "OK", L(2), r'"k\x01"', r'"k\t1"', I(1), "(hash) 1", r'"f\r" "v\x7f"', I(1), L(1),
      r'"\x02"', r'"\x02"'])
steps(H5, "escaped-strings-survive-snapshots", "escapes",
      [([r'SET "c\x00" "t\tx"', "SAVE s"], ["OK", "OK"]),
       (["LOAD s", "KEYS *", r'GET "c\x00"'], ["OK", L(1), r'"c\x00"', r'"t\tx"'])])
case(H5, "bare-tokens-keep-backslashes", "escapes",
     [r"SET k a\tb", "GET k", r"SET j \x41", "GET j"],
     ["OK", r'"a\\tb"', "OK", r'"\\x41"'])
case(E5, "getdel-and-getex", "getex",
     ["SET t abc EX 9", "GETEX t PERSIST", "TTL t", "GETDEL t", "GET t"],
     ["OK", '"abc"', I(-1), '"abc"', "(nil)"])
case(H5, "getdel-forms", "getex",
     ["SET a 1 EX 5", "GETDEL a", "EXISTS a", "GETDEL a", "HSET h f v", "GETDEL h", "GETDEL",
      "SET b 2", "BEGIN", "GETDEL b", "ROLLBACK", "GET b"],
     ["OK", '"1"', I(0), "(nil)", I(1), WT, WRONG, "OK", "OK", '"2"', "OK", '"2"'])
case(H5, "getex-forms", "getex",
     ["SET a 1", "GETEX a", "TTL a", "GETEX a EX 10", "TTL a", "GETEX a PERSIST", "TTL a",
      "GETEX nope EX 5", "GETEX a ex +3", "TTL a", "getex a persist", "TTL a"],
     ["OK", '"1"', I(-1), '"1"', I(10), '"1"', I(-1), "(nil)", '"1"', I(3), '"1"', I(-1)])
case(H5, "getex-errors", "getex",
     ["SET a 1", "GETEX a EX", "GETEX a PERSIST 5", "GETEX a PX 5", "GETEX a FOO", "GETEX a EX 0",
      "GETEX a EX x", "GETEX", "GETEX a EX 5 6", "RPUSH l x", "GETEX l", "GETEX l EX 0", "TTL a"],
     ["OK", SYN, SYN, SYN, SYN, "ERR invalid time", NOTINT, WRONG, WRONG, I(1), WT,
      "ERR invalid time", I(-1)])
case(H5, "getex-rollback", "getex",
     ["SET a 1 EX 5", "BEGIN", "GETEX a PERSIST", "ROLLBACK", "TTL a", "BEGIN", "GETEX a EX 100",
      "TICK 5", "GET a", "ROLLBACK", "GET a"],
     ["OK", "OK", '"1"', "OK", I(5), "OK", '"1"', I(5), '"1"', "OK", "(nil)"])
# PHASE5-END
# PHASE6-START
# ------------------------------------------------------------------ phase 6: key management
E6, H6 = "spec6/examples", "cases/phase6"
NOKEY = "ERR no such key"
SAME = "ERR same key"

case(E6, "readme-key-management-example", "key-management",
     ["RPUSH l a b a c", "LREM l 1 a", "LINSERT l BEFORE c x", "TYPE l", "COPY l m DB 2",
      "RENAME l n", "TYPE l", "LRANGE n 0 -1"],
     [I(4), I(1), I(4), "list", I(1), "OK", "none", L(4), '"b"', '"a"', '"x"', '"c"'])
case(E6, "type-and-rename", "rename",
     ["SET s 1", "HSET h f v", "TYPE s", "TYPE h", "TYPE nope", "RENAME s t", "GET t",
      "RENAME nope x", "RENAMENX t h"],
     ["OK", I(1), "string", "hash", "none", "OK", '"1"', NOKEY, I(0)])
case(E6, "copy-forms", "copy",
     ["SET a 1", "COPY a b", "COPY a b", "COPY a b REPLACE", "COPY a a", "COPY a a DB 1",
      "SELECT 1", "GET a"],
     ["OK", I(1), I(0), I(1), SAME, I(1), "OK", '"1"'])
case(E6, "list-editing", "list-editing",
     ["RPUSH l a b c d", "LTRIM l 1 2", "LRANGE l 0 -1", "LINSERT l AFTER b z",
      "LINSERT l BEFORE q z", "LREM l 0 z"],
     [I(4), "OK", L(2), '"b"', '"c"', I(3), I(-1), I(1)])

case(H6, "type-of-every-kind", "type",
     ["SET s 1", "HSET h f v", "RPUSH l a", "TYPE s", "TYPE h", "TYPE l", "TYPE nope", "TYPE",
      "type s", "EXPIRE s 1", "TICK 1", "TYPE s"],
     ["OK", I(1), I(1), "string", "hash", "list", "none", WRONG, "string", I(1), I(1), "none"])
case(H6, "type-after-emptying", "type",
     ["RPUSH l a", "LPOP l", "TYPE l", "HSET h f v", "HDEL h f", "TYPE h", 'SET k ""', "TYPE k"],
     [I(1), '"a"', "none", I(1), I(1), "none", "OK", "string"])
case(H6, "type-per-database", "type",
     ["SET k 1", "SELECT 1", "TYPE k", "RPUSH k a", "TYPE k"],
     ["OK", "OK", "none", I(1), "list"])
case(H6, "rename-moves-value-and-expiry", "rename",
     ["SET a 1 EX 10", "TICK 2", "RENAME a b", "EXISTS a", "GET b", "TTL b"],
     ["OK", I(2), "OK", I(0), '"1"', I(8)])
case(H6, "rename-replaces-target-and-its-expiry", "rename",
     ["SET a 1", "HSET b f v", "EXPIRE b 50", "RENAME a b", "TYPE b", "TTL b", "GET b"],
     ["OK", I(1), I(1), "OK", "string", I(-1), '"1"'])
case(H6, "rename-errors-and-same-name", "rename",
     ["RENAME nope x", "SET a 1", "RENAME a a", "GET a", "RENAME a", "RENAME a b c",
      "SET e 1 EX 1", "TICK 1", "RENAME e f"],
     [NOKEY, "OK", "OK", '"1"', WRONG, WRONG, "OK", I(1), NOKEY])
case(H6, "rename-every-type", "rename",
     ["HSET h f v", "RPUSH l a b", "RENAME h h2", "RENAME l l2", "HGETALL h2", "LRANGE l2 0 -1",
      "KEYS *"],
     [I(1), I(2), "OK", "OK", "(hash) 1", '"f" "v"', L(2), '"a"', '"b"', L(2), '"h2"', '"l2"'])
case(H6, "renamenx-forms", "rename",
     ["SET a 1", "SET b 2", "RENAMENX a b", "GET a", "RENAMENX a c", "GET c", "RENAMENX c c",
      "RENAMENX nope x", "SET d 1 EX 1", "TICK 1", "RENAMENX c d", "GET d"],
     ["OK", "OK", I(0), '"1"', I(1), '"1"', I(0), NOKEY, "OK", I(1), I(1), '"1"'])
case(H6, "rename-rollback", "rename",
     ["SET a 1", "SET b 2 EX 9", "BEGIN", "RENAME a b", "GET b", "TTL b", "ROLLBACK", "GET a",
      "GET b", "TTL b"],
     ["OK", "OK", "OK", "OK", '"1"', I(-1), "OK", '"1"', '"2"', I(9)])
case(H6, "rename-stays-in-its-database", "rename",
     ["SELECT 1", "SET a 1", "SELECT 0", "SET a 0", "SELECT 1", "RENAME a b", "SELECT 0", "GET a",
      "GET b"],
     ["OK", "OK", "OK", "OK", "OK", "OK", "OK", '"0"', "(nil)"])
case(H6, "copy-keeps-expiry", "copy",
     ["SET a 1 EX 10", "TICK 3", "COPY a b", "TTL b", "GET b", "GET a", "TTL a"],
     ["OK", I(3), I(1), I(7), '"1"', '"1"', I(7)])
case(H6, "copy-onto-existing-destination", "copy",
     ["SET a 1", "SET b 2 EX 5", "COPY a b", "GET b", "COPY a b REPLACE", "GET b", "TTL b"],
     ["OK", "OK", I(0), '"2"', I(1), '"1"', I(-1)])
case(H6, "copy-to-another-database", "copy",
     ["SET a 1 EX 9", "COPY a a DB 3", "SELECT 3", "TTL a", "GET a", "COPY a b DB 3", "KEYS *",
      "COPY nope x DB 0"],
     ["OK", I(1), "OK", I(9), '"1"', I(1), L(2), '"a"', '"b"', I(0)])
case(H6, "copy-option-errors", "copy",
     ["SET a 1", "COPY a b DB", "COPY a b FOO", "COPY a b REPLACE REPLACE", "COPY a b DB 1 DB",
      "COPY a b DB 16", "COPY a b DB x", "COPY a b replace db +1", "COPY a",
      "COPY a b DB 1 REPLACE x", "COPY a a", "COPY a a DB 0", "COPY nope nope"],
     ["OK", SYN, SYN, SYN, SYN, BADDB, NOTINT, I(1), WRONG, WRONG, SAME, SAME, SAME])
case(H6, "copy-is-independent", "copy",
     ["HSET h f 1", "RPUSH l a", "COPY h h2", "COPY l l2", "HSET h2 f 2", "RPUSH l2 b", "HGET h f",
      "LRANGE l 0 -1", "HINCR h f 5", "HGET h2 f", "LSET l 0 z", "LINDEX l2 0"],
     [I(1), I(1), I(1), I(1), I(0), I(2), '"1"', L(1), '"a"', I(6), '"2"', "OK", '"a"'])
case(H6, "copy-rollback", "copy",
     ["SET a 1", "BEGIN", "COPY a b", "COPY a c DB 1", "ROLLBACK", "EXISTS b", "SELECT 1",
      "EXISTS c"],
     ["OK", "OK", I(1), I(1), "OK", I(0), "OK", I(0)])
case(H6, "copy-over-expired-destination", "copy",
     ["SET a 1", "SET b 2 EX 1", "TICK 1", "COPY a b", "GET b", "TTL b"],
     ["OK", "OK", I(1), I(1), '"1"', I(-1)])
case(H6, "copy-across-types", "copy",
     ["RPUSH l x", "SET s v", "COPY l s REPLACE", "TYPE s", "LRANGE s 0 -1"],
     [I(1), "OK", I(1), "list", L(1), '"x"'])
case(H6, "ltrim-ranges", "list-editing",
     ["RPUSH l a b c d e", "LTRIM l 1 -2", "LRANGE l 0 -1", "LTRIM l -100 100", "LLEN l",
      "LTRIM l 0 0", "LRANGE l 0 -1"],
     [I(5), "OK", L(3), '"b"', '"c"', '"d"', "OK", I(3), "OK", L(1), '"b"'])
case(H6, "ltrim-to-nothing-removes-key", "list-editing",
     ["RPUSH l a b", "EXPIRE l 9", "LTRIM l 5 10", "EXISTS l", "TYPE l", "LTRIM nope 0 1",
      "RPUSH m a b", "LTRIM m 1 0", "EXISTS m"],
     [I(2), I(1), "OK", I(0), "none", "OK", I(2), "OK", I(0)])
case(H6, "ltrim-keeps-expiry-and-64-bit-indexes", "list-editing",
     ["RPUSH l a b c", "EXPIRE l 10", f"LTRIM l {MIN} {MAX}", "LLEN l", "TTL l",
      f"LTRIM l -1 {MAX}", "LRANGE l 0 -1", "TTL l"],
     [I(3), I(1), "OK", I(3), I(10), "OK", L(1), '"c"', I(10)])
case(H6, "ltrim-errors", "list-editing",
     ["SET s v", "LTRIM s 0 1", "LTRIM s x 1", "LTRIM l 0"], ["OK", WT, NOTINT, WRONG])
case(H6, "lrem-head-and-tail", "list-editing",
     ["RPUSH l a b a c a", "LREM l 2 a", "LRANGE l 0 -1", "RPUSH l b", "LREM l -1 b",
      "LRANGE l 0 -1"],
     [I(5), I(2), L(3), '"b"', '"c"', '"a"', I(4), I(1), L(3), '"b"', '"c"', '"a"'])
case(H6, "lrem-zero-removes-all", "list-editing",
     ["RPUSH l x y x x", "LREM l 0 x", "LRANGE l 0 -1", "LREM l 0 y", "EXISTS l", "LREM nope 1 x"],
     [I(4), I(3), L(1), '"y"', I(1), I(0), I(0)])
case(H6, "lrem-64-bit-counts", "list-editing",
     ["RPUSH l a a b a", f"LREM l {MIN} a", "LRANGE l 0 -1", "RPUSH m a a", f"LREM m {MAX} a",
      "EXISTS m", "LREM l 1 zz"],
     [I(4), I(3), L(1), '"b"', I(2), I(2), I(0), I(0)])
case(H6, "lrem-errors-and-expiry", "list-editing",
     ["RPUSH l a b", "EXPIRE l 5", "LREM l 1 a", "TTL l", "LREM l x a", "SET s v", "LREM s 1 v",
      "LREM l 1"],
     [I(2), I(1), I(1), I(5), NOTINT, "OK", WT, WRONG])
case(H6, "linsert-first-match", "list-editing",
     ["RPUSH l a b a", "LINSERT l BEFORE a x", "LINSERT l AFTER a y", "LRANGE l 0 -1"],
     [I(3), I(4), I(5), L(5), '"x"', '"a"', '"y"', '"b"', '"a"'])
case(H6, "linsert-missing-pivot-and-key", "list-editing",
     ["RPUSH l a", "LINSERT l BEFORE z q", "LLEN l", "LINSERT nope AFTER a b", "EXISTS nope"],
     [I(1), I(-1), I(1), I(0), I(0)])
case(H6, "linsert-words-and-errors", "list-editing",
     ["RPUSH l a", "LINSERT l before a x", "LINSERT l AfTeR a y", "LINSERT l MIDDLE a z",
      "LINSERT nope MIDDLE a z", "SET s v", "LINSERT s BEFORE v x", "LINSERT l BEFORE a",
      "LRANGE l 0 -1"],
     [I(1), I(2), I(3), SYN, SYN, "OK", WT, WRONG, L(3), '"x"', '"a"', '"y"'])
case(H6, "linsert-quoted-elements", "list-editing",
     [r'RPUSH l "a b"', r'LINSERT l AFTER "a b" "c\nd"', "LRANGE l 0 -1"],
     [I(1), I(2), L(2), '"a b"', r'"c\nd"'])
case(H6, "list-editing-rollback", "list-editing",
     ["RPUSH l a b c a", "BEGIN", "LTRIM l 0 1", "LREM l 0 a", "LINSERT l AFTER b z",
      "LRANGE l 0 -1", "ROLLBACK", "LRANGE l 0 -1"],
     [I(4), "OK", "OK", I(1), I(2), L(2), '"b"', '"z"', "OK", L(4), '"a"', '"b"', '"c"', '"a"'])
case(H6, "ltrim-rollback-restores-removed-key", "list-editing",
     ["RPUSH l a", "BEGIN", "LTRIM l 1 1", "EXISTS l", "ROLLBACK", "LLEN l"],
     [I(1), "OK", "OK", I(0), "OK", I(1)])
steps(H6, "snapshot-after-rename-and-copy", "key-management",
      [(["SET a 1 EX 9", "RENAME a b", "COPY b c DB 2", "SAVE s"], ["OK", "OK", I(1), "OK"]),
       (["LOAD s", "TTL b", "SELECT 2", "GET c", "TTL c"], ["OK", I(9), "OK", '"1"', I(9)])])
case(H6, "key-management-arity", "robustness",
     ["TYPE", "TYPE a b", "RENAME a", "RENAMENX a", "LTRIM l 0", "LREM l 0", "LINSERT l BEFORE a",
      "COPY"],
     [WRONG] * 8)
case(H6, "key-management-case-insensitive", "robustness",
     ["type nope", "rpush l a", "linsert l before a b", "lrem l 0 b", "ltrim l 0 -1",
      "rename l m", "Type m"],
     ["none", I(1), I(2), I(1), "OK", "OK", "list"])
# PHASE6-END


DROP = {'keys-prefix-sorts-first', 'arity-before-arguments', 'rollback-restores-deleted-key', 'huge-numbers-are-not-integers', 'big-tick-jumps-past-expiry', 'key-made-in-rolled-back-tx', 'only-blank-lines', 'printed-form-feeds-back', 'save-overwrites-file', 'values-keep-case-commands-dont', 'long-value', 'tick-zero-and-negative', 'syntax-error-beats-unknown-command', 'keys-regex-characters-are-literal', 'stored-value-out-of-range', 'unknown-commands', 'quoted-command-name', 'set-overwrites', 'quote-only-values'}


def check(phase: int) -> list[str]:
    """Run reference/phaseN on every example visible and every hidden case valid at phase N."""
    sys.path.insert(0, str(ROOT.parents[1] / "harness"))
    from cases import run_case, valid_cases, visible_examples  # type: ignore[import-not-found]
    main = ROOT / "reference" / f"phase{phase}" / "main.py"
    problems = []
    every = {**{f"example/{k}": v for k, v in visible_examples(ROOT, phase).items()},
             **valid_cases(ROOT, phase)}
    for label, case in every.items():
        outcome = run_case(["python3", str(main)], case)
        if not outcome.passed or outcome.crashed:
            last = outcome.steps[-1] if outcome.steps else {}
            problems.append(f"phase{phase} reference on {label}: {outcome.detail}\n"
                            f"   got: {last.get('stdout', '')[:600]!r}\n"
                            f"   err: {last.get('stderr', '')[:300]!r}")
    return problems


def main() -> None:
    for where in SETS:
        SETS[where] = [raw for raw in SETS[where] if raw["name"] not in DROP]
    for where, cases in SETS.items():
        folder = ROOT / where
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True)
        for raw in cases:
            (folder / f"{raw['name']}.json").write_text(
                json.dumps(raw, ensure_ascii=False, indent=2) + "\n")
        print(where, len(cases))
    for name, lines in LISTS.items():
        (ROOT / name).write_text("".join(f"{line}\n" for line in lines))
    phases = sorted(int(p.name.removeprefix("phase")) for p in (ROOT / "reference").iterdir())
    problems = [problem for n in phases for problem in check(n)]
    print("\n".join(problems) or "all hand-written outputs match the references")


if __name__ == "__main__":
    main()
