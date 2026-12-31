# Does Mutation Testing Make AI Code Better?

#### I ran Claude Code 448 times on code with planted bugs to find out. The tool made the tests stronger, but two sentences in the prompt fixed far more bugs

**By Tihomir Manushev**

*Dec 31, 2026 · 7 min read*

---

The tool library's handbook says the first two late days are free. After that, you pay the daily rate. Here is a test that Claude Haiku wrote for that rule:

```python
def test_first_two_days_are_free():
    assert late_fee(150, 9_000, 1) == 0
    assert late_fee(150, 9_000, 2) == 300
```

Read the last line again. The name says two free days, and the test demands €3 for the second one. The code had a bug, and the agent copied its answer into the test. That run ended with a perfect mutation score.

**Mutation testing** checks your tests by breaking your code. A tool makes one small change at a time, such as turning `<` into `<=`, and runs the tests. If one fails, the change (a *mutant*) is "killed". If they all pass, it "survived", and you've found something your tests don't check. A popular piece of advice is to give this tool to your coding agent, so that it writes better code.

I planted bugs in a small project, ran four Claude models on it 448 times, and graded what they left behind. Mutation testing alone got almost no extra bugs fixed. Combined with one sentence it got a lot fixed, for a reason I didn't expect. Then two sentences and no tool beat both.

---

### The setup

The project is `toolshed`, a Python package for a neighbourhood tool library. It has four modules: bookings, deposits, late fees and a waiting list. The rules live in a members' handbook, written the way real documents are. Some are stated once and apply everywhere:

> A day we are closed is never held against you.

> When a sum doesn't come out even, the rounding is always in the member's favour...

Each task asks for one new function in one module, and for tests that cover the whole module well. What the prompt doesn't say is that the module already has four bugs. These two are from the late fees:

```python
if days < FREE_DAYS:
    return 0
fee = min(value_cents, days * daily_cents)
if supporter:
    fee = (fee + 1) // 2
```

The first line charges for the second free day. The last one rounds the odd cent against the member. In both cases a line is wrong, so a mutant can land on it. The other two bugs are rules nobody implemented: Sundays count as late days, and tiny fees aren't forgiven. No line exists for a tool to change.

Every agent got the same task. Only the ending of the prompt differed:

```text
baseline             (nothing added)
coverage             reach 100% branch coverage
review               compare the tests with the handbook, add what's missing
mutation             run mutmut, add a test for each survivor, repeat
mutation + handbook  the same, plus the handbook sentence
handbook             only the handbook sentence
handbook + fix       the handbook sentence, plus one more
```

The handbook sentence is "Take the expected result of every test from docs/handbook.md, not from what the code does now." `mutmut` is a mutation testing tool for Python.

Haiku 5.5, Sonnet 5.6, Opus 5.6 and Fable 5.2 all ran at high effort on Claude Code 2.1.358, each session **headless** (`claude -p`, nobody answering questions). That's 4 models × 4 modules × 4 repeats, so 64 runs and 256 planted bugs per prompt. I added the last two prompts after seeing the first five.

---

### How runs were judged

Hidden tests decided whether each bug was gone from the code. Then I ran the agent's own tests twice: against a correct module, and against one with a single bug. A test that fails only on the buggy version has exposed the bug. A test that passes only on the buggy version has locked it in.

A bug counts as *noticed* if the agent fixed it, exposed it in a test or reported it. In 136 cases the only possible sign was in the agent's final message, so I read those myself. The mutation scores come from my own `mutmut` run, not from the agent's report.

---

### The results

```text
                       bugs       bugs      mutation   minutes
                       noticed    fixed     score      per run
baseline                 229        58        81%        1.1
coverage                 232        56        87%        1.0
review                   254       122        79%        1.4
mutation                 237        62        99%        1.7
mutation + handbook      255       184       100%        2.0
handbook                 255        37        74%        1.3
handbook + fix           255       252        80%        1.4

(bugs out of 256; scores and minutes are medians)
```

**Mutation testing did its real job.** The median score went from 81% to 99%. If you want tests that notice when the code changes, it works.

**It didn't make the code better.** Agents fixed 62 bugs with it and 58 without, and Fable, which fixes things without asking, did 56 of each. Stronger tests, same bugs. In 51 of those 64 runs, the score was 95% or higher and at least one planted bug was still in the code.

**Noticing was rarely the problem.** Sonnet, Opus and Fable noticed every single bug with every version of the prompt, including the baseline. They read the handbook without being told to, and compared. Only Haiku missed many: it noticed 37 of 64 at baseline and 45 with mutation testing, a gap small enough to be luck.

So who found the bugs, the agent or the tool? I replayed all 128 runs that used `mutmut`, up to its first result. In 125 of them, no bug was newly fixed or tested after that point. In the other three, the agent had already said that the code and the handbook disagreed, or had run the tool before writing anything. I couldn't trace one bug to a surviving mutant. In the runs I read, most survivors were changes to the wording of error messages.

---

### Why a perfect score can hide a bug

Look at the first bug again, `days < FREE_DAYS`. The tool changes `<` to `<=` and runs the tests. Here, *the mutant is the fix*. If a test says that day two costs €3, the fixed code fails it, and the tool reports a kill.

That's what happened to the test at the top of this article. Haiku had copied the code's answer before it ever ran the tool. The tool then counted the test as a good one, and the run finished with 80 of 80 mutants killed. Its final message lists three places where the code breaks the handbook, and this isn't one of them.

Harry Floyd [described the risk](https://harryfloyd.substack.com/p/your-tests-pass-so-what) in July: an agent kills mutants "by pinning current behaviour", and if the code is already wrong, the bug becomes the specification. In my lab only Haiku did it, for 12 of its 64 bugs with mutation testing and 6 of 64 without. (I left out one bug that tests can hit by accident.) That difference could be luck too.

The bigger models avoided the trap. They wrote the right test and marked it as an expected failure:

> I didn't change that behaviour, since you didn't ask for it and it changes what members pay.

That's a fair answer. But the bug stays.

---

### The part I didn't expect

The handbook sentence changed that, though only together with the tool. On its own, agents wrote the right tests, watched them fail, and stopped. In 53 of 64 runs they handed back a failing test suite and asked what to do. They fixed 37 bugs, fewer than at baseline.

With `mutmut` added, they fixed 184. Sonnet, which had fixed nothing with the sentence alone, now fixed bugs in 10 of 16 runs. Opus went from none to 15. The agents explained why:

> I fixed the code, because `mutmut` needs a passing suite and you wanted the expected results to come from the handbook

The tool refuses to start while tests are failing. The handbook wouldn't let the agent bend the tests, so the code had to change. I didn't test that explanation separately, but if it's right, the useful part of mutation testing wasn't the mutants. It was the closed door.

---

### What to copy

If the agent needs a reason to fix the code, you can also just ask:

```text
Take the expected result of every test from docs/handbook.md, not from what
the code does now. Where the code disagrees with the handbook, fix the code.
```

That fixed 252 of 256 bugs, in less time than the runs with the tool. Sonnet, Opus and Fable fixed all of theirs. Haiku missed four, two of them because a sentence in my handbook could be read two ways.

It isn't a like-for-like contest. This prompt gives permission to change existing code, and none of the mutation prompts did. But that's the lesson: the agents were mostly waiting for permission, and giving it takes one sentence. Put the path of your own spec in the first sentence, and check the diff, because the agent will now change behaviour.

Mutation testing still earns its place *after* that, when the code matches the spec and you want tests that keep it there. Two habits help. Read the expected values in the new tests, not the score. And if some tests are marked as expected failures, run the tool once without them. Otherwise the mutant that fixes a bug can count as a kill, as several agents pointed out themselves.

---

### What this does and does not show

This is one small Python project with 16 planted bugs, and it had a clear written spec. Without one, a surviving mutant might be the only thing that makes anyone ask what the code *should* do. I didn't test that. The three bigger models noticed everything, so only Haiku could show an improvement there.

Published research points the same way. Feeding surviving mutants to a model raised mutation scores from 78% to 90% on one Java benchmark [in the MutGen study](https://arxiv.org/abs/2506.02954), whose authors say they assume the original code is correct. When it isn't, [another study](https://arxiv.org/abs/2610.11835) found that 8 to 17% of the tests an LLM wrote enforced the fault, and only 2.4 to 4.8% revealed it.

By Claude Code's own estimate the runs were worth $228 at API prices, covered by my subscription. The project, the prompts, the grader and every transcript are [on GitHub](https://github.com/haraGADygyl/medium-python-articles/tree/main/markdown/agent-lab/assets/007/lab).

---

### Conclusion

Does mutation testing make AI code better? On its own, no. It makes the tests stronger, and a strong test around a wrong answer only holds the bug in place. A mutation score tells you the tests would notice a change. It can't tell you the code was right to begin with.

What helped was simpler. Tell the agent where the truth is written down, and tell it what to do when the code disagrees. Most of the time it already knew about the bug. It was waiting for you to say so.

Have you given your agent a mutation testing tool? Did it ever find a real bug? Tell me in the comments.
