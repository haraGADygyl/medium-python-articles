# I Gave Claude Code a Deadline. It Finished Three Times Faster and Quietly Picked a Worse Design

#### One extra sentence cut the median run from 10.6 minutes to 3.3, and 47 of 48 programs still passed every hidden test. Then I ran them on a large input

**By Tihomir Manushev**

*Dec 28, 2026 · 8 min read*

---

There's a tip going around: add "finish this in 15 minutes" to your prompt, and the agent will. Same prompt, same result, a fraction of the time.

It sounds too easy, and one pair of sessions can't prove it. In an earlier lab I ran 36 setups four times each with an identical prompt. In 11 of them, the slowest run took at least one and a half times as long as the fastest. If you compare two sessions, you may only be seeing that spread.

It's also odd that it would work at all. A model has no built-in clock. Unless it runs a command like `date`, it doesn't know whether two minutes have passed or twenty.

So I ran it properly: 240 sessions, three models, five versions of the prompt, and hidden tests on everything. The tip works, better than advertised. The runs took less than a third of the time, and the tests barely noticed. The cost showed up somewhere the tests weren't looking.

---

### The setup

The job is to build a complete command-line program from its README, in Python, in one **headless** session (`claude -p`, with no human in the loop). There are four programs, reused from my earlier labs. `tally` is a ledger, `stash` is a key-value store with transactions, `ember` is a small language interpreter, and `transit` finds the fastest routes through a transport network. Each README is 3,500 to 5,000 words of exact rules.

Every run got the same prompt. Only the last line changed:

```text
none    (nothing added)
tight   Finish this in N minutes.              N = half the normal time
loose   Finish this in N minutes.              N = three times the normal time
quick   Finish this as quickly as you can.
clock   the tight sentence, plus a hook that shows the elapsed time
```

"Normal time" can't be one number, because Fable needs 43 minutes for a program that Opus finishes in 17. So I first ran each model on each program three times with no time limit, took the median, and fixed N from that. Those pilot runs aren't in the results.

The `clock` version is there because the model can't see time passing. A **hook** is a script that Claude Code runs at set moments. This one runs after every tool call and adds one line to what the model sees:

```text
Elapsed: 2.5 of 8 minutes.
```

Sonnet 5.6, Opus 5.6 and Fable 5.2 all ran at high effort on Claude Code 2.1.358. That's 3 models × 5 prompts × 4 programs × 4 repeats, in random order within each round.

---

### How runs were judged

Nothing here comes from the agent's own summary. Each finished program ran against 250 to 295 hidden cases with exact expected output. All of them then faced at least 1,000 random inputs each, compared with a reference program, and I checked every kind of mismatch against the README by hand. Finally, each program ran on one large input, timed on an idle machine.

I also saved a copy of the code every time it changed during a run, so I could grade the program as it stood at any minute.

---

### The deadline works, but not as a clock

```text
                          time vs.    met the    all hidden     output
                          no limit    deadline   tests passed   tokens
no time sentence            1.00         -         48 of 48     72,954
tight deadline              0.30      44 of 48     47 of 48     26,013
tight deadline + clock      0.31      47 of 48     48 of 48     25,573
as quickly as you can       0.44         -         48 of 48     34,200
loose deadline              0.75      48 of 48     48 of 48     52,664
```

The tight deadline was half the normal time, and the agents came in under a third. Fable, the slowest model without a limit, dropped to a fifth. The 48 untimed runs cost $170 at API prices, by Claude Code's estimate. The 48 tight ones cost $57. (My subscription covered both.)

But the agents weren't managing their time. The median tight run used only 63% of its deadline. With three times the normal time to spend, they still finished sooner than with no limit at all: clearly for Fable, too close to call for Sonnet and Opus. They read a deadline as "hurry", not as a budget.

They were often wrong about how long they had taken, too. One Fable run ended with:

> This took longer than the 5 minutes you asked for.

It had taken 3.7. Giving the model a real clock didn't help much. A few more runs landed on time, but they were no faster and no better.

This fits what others have measured. The [AgentTime paper](https://arxiv.org/abs/2610.09944) asked agents to work for a set duration, and Fable 5.1 in Claude Code landed within 5% of it only 4% of the time.

---

### What got cut

Mostly testing. The median untimed run left 615 lines of tests behind, and the median tight run left 26. The agents said so openly:

> I ran out of time for edge-case tests of my own, so rules the examples don't exercise are implemented but untested.

Why didn't that hurt? The saved copies explain it. In 45 of the 48 untimed runs, the *first complete draft* already passed every hidden test. It was ready after about 5 minutes. The rest of the run, often half of it, went on confirming a program that was already right. One Sonnet session spent 45 minutes waiting for its own 20,000-case comparison. The comparison found nothing.

Skipping all that wasn't completely free. The random inputs exposed real bugs in five programs, and all five came from hurried runs. Five in 144 is a hint, not proof, but none of the 96 runs with no limit or a loose one had any.

---

### What the tests didn't see

Then came the large input: 600,000 commands for `stash`, and a network of 100,000 stops for `transit`. I counted the programs that took at least twice as long as that model's untimed median:

```text
no time sentence            1 of 48
loose deadline              1 of 48
tight deadline              8 of 48
as quickly as you can      10 of 48
tight deadline + clock     10 of 48
```

All 30 were `stash` or `transit` programs. Four `transit` programs, all from hurried runs, hadn't finished after three minutes, when all but one of the untimed ones took 3 to 14 seconds.

Fable's `stash` shows how it happens. The store has transactions, so `BEGIN` must remember enough to undo everything later. This is a program written against a 5-minute deadline:

```python
def copy_dbs(dbs):
    return [{k: (copy_val(v), e) for k, (v, e) in db.items()} for db in dbs]

def c_BEGIN(self, t, out):
    self.tx.append(copy_dbs(self.dbs))
    out.append('OK')
```

It copies the entire store, every time a transaction starts. It's correct, and it passes every test. This is one from the same model with no deadline:

```python
def cmd_begin(self, a):
    self.marks.append(len(self.log))
    self.journaled.append(set())
    return "OK"
```

It only notes its position in an undo log. All 12 of Fable's hurried `stash` programs make the full copy, and they took 17 to 76 seconds. The four untimed ones avoid the full copy, and took 3 to 5. Only 3 of the 12 mentioned the copy in their final message.

Extra testing time isn't what made the untimed programs fast. I timed the first drafts of those four and of all 12 untimed `transit` programs, and every one was already quick. The difference comes earlier. Untimed agents started writing code after 4.4 minutes, and agents on a tight deadline after 2.6. The deadline cut the thinking about design along with the testing.

In fairness to the agents, no README mentions speed. They dropped something I had never asked for.

---

### What to copy

So I asked for it. I ran 24 more sessions on `stash` and `transit`, with the same tight deadline and one more sentence:

```text
It will also be run on large inputs, such as 600,000 commands over tens of
thousands of keys, and must stay fast there.

Finish this in 3 minutes.
```

```text
stash and transit only        slow programs   median time   met the deadline
no time sentence                 1 of 24        15.9 min           -
tight deadline                   8 of 24         4.0 min       20 of 24
tight deadline + input size      0 of 24         5.8 min       15 of 24
```

The slow programs disappeared, and most of the new ones beat the untimed versions. Fable's `stash` went from about 23 seconds to under 2. The runs were still nearly three times faster than with no limit, though more of them ran late.

It isn't a free win either. Three of those 24 programs had real bugs, against two of 24 with the deadline alone. One `transit` program was so tuned for speed that it hangs on very large times. My rule now: **give a deadline, name the qualities you can't see in a test run, and do the checking yourself**, since checking is what the agent will skip.

---

### What this does and does not show

This is four small Python programs with unusually precise READMEs and example cases. A vague task in a large codebase may need the time that was wasted here. All three models ran at high effort, and a lower setting might save some of the same minutes. The follow-up ran after the main grid, so treat it as a strong hint. I left out seven random cases where my README could be read two ways. The prompts, the hook, the graders and every transcript are [on GitHub](https://github.com/haraGADygyl/medium-python-articles/tree/main/markdown/agent-lab/assets/006/lab).

---

### Conclusion

The tip is real. One sentence made Claude Code about three times faster at a third of the price, and the tests could hardly tell the difference. Most of the time it saved had gone into re-checking work that was already right.

But a deadline doesn't make the agent efficient. It makes it hurry, and a hurried agent keeps what you named and drops what you didn't. It rarely announced the trade: the tests passed, the summary sounded fine, and the slow design was sitting in one line of code. If something matters to you, put it in the prompt next to the deadline.

Do you give your agent a time limit? And have you ever checked what it left out? Tell me in the comments.
