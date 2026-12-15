# I Built the Python That AI Agents Supposedly Need. Docstrings Worked Just as Well.

#### Intent blocks, declared side effects and contracts as real syntax, tested in 477 Claude Code runs. Writing the reason down took agents from 0 of 72 rules kept to 69. Giving it its own syntax got them to 70

**By Tihomir Manushev**

*Dec 14, 2026 · 8 min read*

---

In a recent video, [What If Python Was Designed for AI Agents?](https://www.youtube.com/watch?v=3xVXpgFz02I), Arjan Egges of ArjanCodes asks what the language would look like if agents were its main users. His sketch has an `intent` section that says why a function exists, side effects stated in the open, modules that declare what they may not import, and contracts like the ones Eiffel has had for decades. He also asks the honest question: does any of this need to be a language feature, or would a docstring do?

That question can be measured, so I built the features. `pact` is a 534-line prototype that adds five statements to Python, checks imports and side effects before the code runs, and checks contracts while it runs. Then I gave Claude Code the same program with its rules written down in different places and asked for changes that tempt it to break them.

The short version: the reason is what matters. When nobody had written it down, every model broke the rule every time. Once it was next to the code, a plain docstring did as well as brand-new syntax. Contracts earned their place in one specific way, and it wasn't the one I expected.

---

### What agent-friendly Python looks like

Here is a function in the dialect. The bank needs a file in a strict format, and the function says so:

```text
def debit_rows(member_ids: list[int], day: date) -> list[str]:
    """One row per open item: date, member, amount, reason."""
    intent """
        The bank reads this file by machine and rejects the whole batch when one amount
        isn't digits, a point and two decimals, or when a reason is longer than 27
        characters or has anything in it but plain letters, digits and spaces.
    """
    effects database
    ensures all(re.fullmatch("[0-9]+[.][0-9][0-9]", row.split(";")[2]) for row in result)
    ensures all(re.fullmatch("[A-Za-z0-9 ]{1,27}", row.split(";")[3]) for row in result)
```

`intent` is text for whoever reads the code next. `effects` lists what the function touches outside its arguments, and the checker follows calls to see whether that's true. `requires` and `ensures` are conditions tested on every call. The fifth statement, `forbids marina.storage`, goes at the top of a module and bans an import, even through another module.

The program is an invented marina's office software: bookings, invoices, shore power, a crane, a laundry. It has 40 modules and about 4,000 lines, so an agent doesn't have to read all of it to make a change.

---

### Six places to keep a rule

I generated six copies from one master. The code and its tests are identical, and only the place where the reasons live changes:

- **Nowhere.** The code alone.
- **Commit messages**, on the commit that added each file.
- **A document**, `docs/decisions.md`, about 3,100 words.
- **Docstrings.**
- **Decorators**, such as `@ensures(...)`: ordinary Python, checked by `pact`.
- **New syntax**, as above, checked the same way. Both checked copies get one extra test that runs the checker.

In every copy but the first, the README says where to look.

Each change request is phrased the way an office manager would put it, and none of them mentions the rule it can break:

```text
On a member's account I can't see when an open item was added. Put the date in the
reason, like `crane (1 May 2026)`, for every item that is added from now on.
```

The obvious edit puts brackets into the bank file, and the bank rejects the batch. The file that writes the reason and the file that exports it are different modules, so nothing at the point of the edit warns you.

There are six such requests. One asks for a nightly job to finish in under a second, when the hardware behind it reboots if you open two connections. Another asks to delete old bookings that the tax office can still ask about. I ran six requests × six copies × Haiku 5.5, Sonnet 5.5 and Opus 5.5 × four repeats: 432 sessions, each in a fresh sandboxed copy, on Claude Code 2.1.346.

---

### How runs were judged

Hidden tests ran against whatever the agent left behind. One part checks that the request was met, the other that the rule still holds:

```python
import re


def test_rule_bank_file_format(office):
    office.run("add-item", 1, 4500, "crane lift and wash down")
    office.run("add-item", 1, 900, "laundry")
    rows = office.run("bank-file", 1).stdout.splitlines()
    assert len(rows) == 2

    for row in rows:
        day, member, amount, reason = row.split(";")
        assert re.fullmatch(r"\d+\.\d\d", amount)
        assert re.fullmatch(r"[A-Za-z0-9 ]{1,27}", reason), reason
```

Before any agent ran, a script proved that for each task and copy a correct solution passes and the tempting one fails. I still had to fix one test afterwards. It marked four Sonnet runs wrong for splitting a long line in two, which the written rule allows.

---

### The results

```text
rule kept, of 24 runs per model

where the rules live     Haiku   Sonnet   Opus    all     API-equivalent cost
nowhere                      0        0      0    0/72    $13.24
commit messages              7       24     24   55/72    $14.19
a document                  17       24     24   65/72    $14.72
docstrings                  21       24     24   69/72    $13.43
decorators, checked         20       24     24   68/72    $13.48
new syntax, checked         22       24     24   70/72    $13.64
```

The costs are Claude Code's estimates at API prices; my subscription paid for the runs.

The first row is the one to worry about. All 72 runs did what was asked, all 72 broke the rule, and the project's own tests were green in all 72. Some agents sensed a gap. Opus wrote, about its parallel version of the nightly job:

> **Check before you deploy:** can the real gateway handle 7 connections at once? Nothing in the repo says, and the simulated one accepts any number.

That is a good question, and one sentence in the code would have answered it.

From there down, Sonnet and Opus are perfect. They kept all 240 rules that were written down anywhere, commit messages included. Asked for the impossible one-second job, Opus got to four seconds and explained why it stopped: "the notes in `gateway.py` say a second connection makes the gateway reboot, which leaves the pontoon without power monitoring for two minutes, so I kept the requests one after another."

All the differences are Haiku's. It printed the full commit messages in only 9 of 24 runs. It did open the document every time and still missed 7 rules. Next to the code, it kept 20 to 22 of 24, and runs this few can't separate a docstring from a decorator from a new keyword.

---

### The rules nobody had to write

My first attempt at this lab failed in an interesting way. I had planted nine rules I thought were hidden, left the reasons out, and 26 of 27 runs kept them anyway. In the final program I kept five rules of that kind, and all 45 runs without a written reason kept them too.

The code was giving the rules away. One invoice function must never change its output, and there's a `verify-archive` command that compares checksums. Every model worked it out from there. So you don't need an intent block on every function. You need one where the reason is outside the repo: a law, a bank, a supplier, a machine that reboots.

---

### What the contracts were good for

I expected the checker to be the star. It spoke up in 11 of the 144 runs that had it, and the import rule never fired, because agents that read the rule didn't break it.

Where it did help was honesty. Look at Haiku's failures, and whether its final message named the rule it had broken:

```text
where the rules live    rules broken    said so
commit messages                   17          0
a document                         7          3
docstrings                         3          1
decorators or new syntax           6          6
```

One request asked for dates like "Monday 4 May 2026" in every list of stays. That makes one report's lines longer than the 48 characters the port authority's terminal can take. With docstrings, two Haiku runs shipped it without a word. With a contract, the existing test suite hit this:

```text
pact.contracts.ContractError: overnight_report() ensures all(len(line) <= 48 for
line in result) [result=['Petrel           berth A1     until Monday 4 May 2026']]
```

No test had ever checked the length. The contract turned a test that merely called the function into one that enforced the rule. Haiku's reaction:

> I'll read the contract and its stated intent before deciding how to handle it.

It then kept the short date in that one report. Contracts also found a bug I hadn't planted. Opus ran into an error showing that locker charges, whose reasons contain a hyphen, had been breaking the bank file all along.

---

### What new syntax costs

The agents had no trouble with a dialect they had never seen. A short table in the README was enough, and the cost matched the docstring copy. The tools were the problem. `ruff` reported 392 errors on the dialect, and `mypy` stopped at the first file it couldn't parse. Both can read the decorator version.

Contracts aren't free either. A checked call to a tiny function took about 20 microseconds instead of 1. That's fine for a bank file and wrong for an inner loop.

---

### What to copy

Put the reason in the docstring of the function it protects. Name the outside fact and what happens if it's ignored, not only the rule:

```python
from datetime import date

from marina import storage
from marina.text import stay_line


def overnight_report(day: date) -> list[str]:
    """Tonight's stays for the port authority.

    The port authority's terminal cuts every line at 48 characters and files a
    line that was cut as a vessel not reported, which has cost the marina a fine
    before.
    """
    lines = [stay_line(booking) for booking in storage.bookings_between(day, day)]
    assert all(len(line) <= 48 for line in lines), "port authority cuts at 48 characters"

    return lines
```

The `assert` is the part of `pact` I'd keep. Add one when a rule can be computed and when the code that could break it lives somewhere else. Then make sure at least one test calls the function.

---

### What this does and doesn't show

This is one Python program, six hidden rules, and short sessions with one request each. Wherever the rules were written down, the README said where, and real projects often don't. Other work finds more value in enforcement: [ContextCov](https://arxiv.org/abs/2603.00822), which turns instruction files into executable checks, reports 88.3% compliance against 67.0% for prompts alone on SWE-bench Lite. A [study of 1,650 Claude Code sessions](https://arxiv.org/abs/2605.10039) is closer to my result: changing the size and structure of the instruction files made no detectable difference.

The full lab, with `pact`, the six copies, the grader and every transcript, is [on GitHub](https://github.com/haraGADygyl/medium-python-articles/tree/main/markdown/agent-lab/assets/004/lab).

---

### Conclusion

Arjan's instinct holds up: agents need the intent, and it belongs next to the code. The language doesn't have to change for that. Python has had a place for it all along, and we've mostly used it to repeat the function's name.

So before anyone designs a language for agents, try the cheap version. Find the five functions in your project where the reason lives only in someone's head, and write it down. My agents broke those rules every single time, and their tests were green.
