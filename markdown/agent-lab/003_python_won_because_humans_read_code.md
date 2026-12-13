# Your AI Agent Writes Rust as Well as Python. So Why Are You Still Choosing Python?

#### I had Claude Code build and maintain the same four programs in Python, typed Python and Rust, 864 times. Rust ran 6 to 25 times faster and was just as correct. The compiler that was supposed to keep the agent honest barely had to say anything

**By Tihomir Manushev**

*Dec 13, 2026 · 8 min read*

---

Every few weeks another tool gets rewritten in Rust and gets a lot faster. Astral says its package manager uv is 8 to 10 times faster than pip without a cache. Microsoft ported the TypeScript compiler to Go and reported builds about 10 times faster. Meanwhile Python stays popular for one old reason: people find it easy to read and write.

Now an agent writes the code, and often another agent reviews it. If nobody reads the code, readability stops being a reason to pick a language. Rust's strictness even looks like a bonus, because a compiler that rejects bad code is a reviewer that never gets tired. So why start a greenfield project in Python at all?

I tested that instead of arguing it. Claude Code built four new programs from a written spec, in plain Python, in Python checked by `mypy --strict`, and in Rust. Then five fresh sessions in a row each added a feature to code they had never seen. The short version: the Rust was just as correct and 6 to 25 times faster. The compiler, though, almost never caught anything.

---

### The setup

The four programs are command-line tools I wrote specs for, so no model had seen them before:

- `tally` is a double-entry ledger with exact money in several currencies.
- `stash` is a key-value store with nested transactions, expiry and snapshots.
- `ember` is an interpreter for a small expression language.
- `transit` is a route planner for a transport network.

Each spec is a README with exact rules, plus about ten example inputs and outputs. Some rules are written to trip up one language or the other. Here is part of `ember`'s:

```markdown
- `+`, `-`, `*` and unary `-`: when the exact result is outside the 64-bit range, it is a
  runtime error `integer overflow`. So `-x` fails when `x` is the minimum value.
- `/` divides and truncates toward zero; `%` is the matching remainder, with the sign of the
  left operand, so that `(a / b) * b + a % b` equals `a`. `-7 / 2` is -3, `-7 % 2` is -1,
  `7 % -2` is 1. A zero right operand is `division by zero`.
```

Python's integers never overflow, and its `//` rounds down instead of toward zero. Rust's release builds wrap around on overflow without a word. Each language has a way to get these lines wrong.

The first session gets the README and an empty project. The prompt is the same for all three languages except for one phrase:

```text
Build the `ember` program described in README.md, from scratch, in Rust (stable, edition
2024). Use the standard library only; there is no network access.
```

For the other two arms, that phrase is "Python 3.12" or "Python 3.12 with complete type hints: `mypy --strict` ... must pass with no errors and no `type: ignore` comments".

My first calibration ran 24 single-change chains, and every one came out perfect, Haiku included. So each project grew a **maintenance chain** of five change requests: lists and closures in the interpreter, include files and investment lots in the ledger, timetables and waypoints in the route planner. One request per project deliberately changes existing behaviour. For example, the route planner's tie-break switches to preferring fewer transfers. Each request runs as a new headless session (a non-interactive `claude -p` run) that sees only the previous session's code and the updated README. By the end the programs were 660 to 3,050 lines, and no human had read any of them.

The grid was Haiku 5.5, Sonnet 5.5 and Opus 5.5 × three languages × four projects × four repeats × six sessions, for 864 runs on Claude Code 2.1.346. Each one ran in Claude Code's sandbox with no web access.

---

### How runs were judged

I never trusted the agent's report of its own work. After each session, the harness built the program from a clean copy (`cargo build --release` for Rust) and ran it against **hidden cases** the agent never saw. Each case is a set of command-line arguments, input and files, plus the exact expected output and exit code:

```json
{
  "name": "truncate-negative-dividend",
  "category": "division",
  "args": ["prog.em"],
  "files": {"prog.em": "print -7 / 2, -7 % 2\n"},
  "stdout": "-3 -1\n",
  "exit": 0
}
```

The cases test the program from outside, so the same suite grades all three languages. Every session was graded on every case still valid at that point, so a feature that broke an older one shows up as a regression. Separately, I timed each chain's final program on a large input for each project, three times on an idle machine.

---

### The results

```text
                                        Python    Python+mypy     Rust
chains with every final case passing     46/48       48/48        46/48
hidden cases passed at the end         13,126      13,128       13,123   (of 13,128)
chains with a regression                    0           0            1
median final program, lines               947       1,031        1,599
output tokens                            8.6M        9.5M        11.2M
API-equivalent cost, all 288 runs        $156        $172         $210
```

The costs are Claude Code's estimates at API prices. My subscription paid for the runs, and the grid came to $537 in total. The 864 sessions added up to 71.6 hours of agent time: 23.8 for Python, 24.4 for typed Python and 23.4 for Rust. Running five at a time, the grid took about 15 hours. The agents wrote 29.3 million output tokens. They read 829 million input tokens from the prompt cache and wrote 63 million to it.

Correctness was a tie. The language-specific traps caught nobody: every Rust program checked for overflow, and every Python program truncated division correctly. All six chains with failures were small misses that I checked by hand against the README. Five of the six were Haiku's.

Speed was not a tie:

```text
median of each chain's final program      Python         Python+mypy      Rust
ember   (interpreter)                     3.3 s, 21 MB    4.8 s, 17 MB    0.14 s, 3 MB
stash   (key-value store)                 3.9 s, 27 MB    4.6 s, 28 MB    0.60 s, 11 MB
tally   (ledger)                          4.0 s, 218 MB   5.6 s, 288 MB   0.44 s, 203 MB
transit (Sonnet and Opus only)            3.0 s, 227 MB   3.8 s, 211 MB   0.51 s, 142 MB
```

All of those programs gave the right answer. Haiku's `transit` programs failed this test in all three languages. They passed every small hidden case, but picked a search that explodes on a large network. The Python versions ran out of time, and most of the Rust versions ran out of memory. No README said how big the network would be, so I left those programs out of the speed comparison.

---

### The one regression

In the whole grid, only one session broke something that used to work. Haiku was adding date ordering to the Rust ledger. It moved the step that applies postings to balances out of the loop that reads files, and into a second pass:

```diff
+    let mut txns = std::mem::take(&mut v.txns);
+    txns.sort_by(|a, b| a.date.cmp(&b.date));
+    for txn in txns {
+        v.settle(txn)?;
+    }
```

That reading loop was where the name of the current file lived. Afterwards, an error in an included file no longer said which file it came from, and three earlier cases failed. The agent's final message said:

> All 31 examples pass (up from 26), and the full `cargo test` suite passes with no build warnings.

The compiler accepted the change because the file name was never part of the transaction's type. Nothing in the type system recorded that promise. Only the README did.

---

### Why the compiler stayed quiet

I counted every build in the transcripts. The Rust agents ran `cargo` 1,259 times. In 288 Rust sessions, 21 hit a compile error at any point, with 25 errors in total. Only six came from the borrow checker, such as this one from Opus:

```text
error[E0503]: cannot use `best` because it was mutably borrowed
   --> src/search.rs:563:77
```

`mypy` was busier. It rejected code in 61 of 288 typed-Python sessions. But in every language, the agents found their bugs mostly by running things. Tool results showed a Python traceback 226 times in plain-Python sessions and 247 times in typed ones, and a Rust panic 130 times. In all but one chain the agents wrote tests, and every one of them ran the examples and fixed what failed. Daniel Szoke of Sentry calls a compiler error "actionable feedback". In this lab, failing tests supplied most of that feedback, and the models rarely gave the compiler a reason to complain.

---

### What Rust costs

It costs more to produce. The Rust runs used 30% more output tokens and cost 35% more than plain Python, though they finished in about the same total time. The programs ended up 69% longer: 1,599 lines at the median, against 947. That's the code someone has to read when the agent gets stuck, or when production breaks at 3 a.m. and the person on call has never seen it.

It also doesn't fix a bad algorithm. Haiku's route planners failed the large network in every language. Rust only changed how they failed: out of memory instead of out of time.

---

### What to copy

If the program's speed matters to you, these runs say an agent can write it in Rust without you losing correctness. Keep the same discipline either way. If you stay on Python, make the agent pass `mypy --strict`: typed Python was the only language with no failures at all, and it cost 10% more than plain Python. Whatever the language, judge the agent against a spec it can't edit, not against its own tests. The one regression passed every test its author wrote.

```toml
# pyproject.toml, in the typed-Python arm
[tool.mypy]
strict = true
files = ["."]
```

If speed matters, say so in the spec. None of my READMEs mentioned input size, and that alone separated the models on `transit`.

---

### What this does and does not show

This is four programs of up to about 3,000 lines, 48 chains per language, run on one machine at Claude Code's default effort. With failures this rare, I can't rank the languages on correctness: six imperfect chains out of 144 is too few. Rust's dependencies were off, which makes things harder for Rust than real projects usually are. I didn't measure compile times, and I didn't ask whether a person could follow 1,600 lines of agent-written Rust. Published benchmarks disagree about Rust as well. With the same model, Claude 3.7 Sonnet, ByteDance's Multi-SWE-bench reports 15.9% of its Rust tasks resolved, and SWE-bench Multilingual reports 58.1%. The projects, prompts, grader, every transcript and the benchmark scripts are [on GitHub](https://github.com/haraGADygyl/medium-python-articles/tree/main/markdown/agent-lab/assets/003/lab).

---

### Conclusion

In this lab, Rust won for agents, but not for the reason usually given. The compiler didn't act as a safety net, because the models made almost no mistakes for it to catch. Rust's real advantage was that a program 6 to 25 times faster cost no correctness at all. That isn't true when a person has to learn Rust, and it's the change agents bring. The price was a third more spend and two-thirds more code, code you will someday have to read.

So I'm asking you. Your agent will write 100% of your next greenfield project. Python, Rust, or something else? And what's the one thing that would stop you from choosing Rust? Tell me in the comments.
