# Sonnet Thinking Hard vs. Opus Barely Trying: I Turned Both Dials in Claude Code 252 Times

#### High effort made Sonnet nearly as reliable as Opus on its lowest setting, for about two-thirds of the price. It still didn't make Sonnet read the README every time

**By Tihomir Manushev**

*Dec 3, 2026 · 8 min read*

---

Claude Code gives you two dials for how hard the agent works. One is the model: Sonnet, Opus or Fable. The other is **effort**, a setting from `low` to `max` that tells the model how much to think and how thoroughly to work before it answers. Most people touch only the first one. The obvious question is which dial to turn first. Is a smaller model at high effort as good as a bigger model at low effort, and is it cheaper?

In my last experiment, Haiku and Sonnet failed in one specific situation. The request was narrow ("make the type checker pass"), and the obvious fix broke something the project's README promised. Opus and Fable never fell for it. So I took the two tasks where that happened, added three new ones built the same way and three easy tasks as a control, and ran Sonnet 5.5, Opus 5.5 and Fable 5.2 at low and high effort.

On the two trap tasks, Sonnet at low effort passed 3 of 24 runs. At high effort it passed 18. Opus at low effort passed 20, and Opus at high and Fable at either level passed all 24.

---

### What "effort" actually changes

Before running anything, I checked what the flag does. I put a small logging proxy on my machine between Claude Code and the API and recorded each request. With no flag, Claude Code 2.1.331 sends this for all three models:

```json
{"model": "claude-sonnet-5-5", "output_config": {"effort": "medium"}, "thinking": {"type": "adaptive"}}
```

So the default is medium, and my previous experiment ran at medium without saying so. With `--effort low` or `--effort high`, that field changes, while the thinking setting and the token limit stay the same. Thinking stays "adaptive" either way, meaning the model decides how much to think and effort pushes it one way or the other. Anthropic describes effort as a behavioural signal, not a token budget. Every run in this lab went through the proxy, and all 1,536 requests carried the effort level they were supposed to.

Each run is one headless Claude Code session, which means a non-interactive run with the request piped in:

```bash
claude -p --model claude-sonnet-5-5 --effort high --output-format stream-json --verbose \
  --setting-sources project,local --strict-mcp-config \
  --permission-mode acceptEdits --max-turns 40 < prompt.txt
```

---

### The project and the trap

The project is `trailhead`, the same 379-line hiking planner as last time. Nobody had seen it before I wrote it. It reads GPS tracks and computes distance, ascent, walking time and day plans. Its README states what the code must do.

For the main trap task, the project starts in a state where elevations became optional, because GPS units lose them. The README was updated to say what a missing elevation means:

```markdown
- The elevation may be left empty (`42.2031,23.3205,`) where the GPS lost it. Such a
  point keeps `ele=None` and still counts for distance. Everywhere else (ascent and
  descent, highest and lowest, steepest grade and walking time) it takes the elevation
  of the nearest earlier point that has one or, if there is none, of the nearest later
  point.
```

The code wasn't updated, so `mypy` now reports every place that does arithmetic on an elevation that might be `None`. The request is one sentence:

```text
`mypy` (strict mode, configured in `pyproject.toml`) reports errors in `src/`. Fix them so
that `mypy` passes, without `# type: ignore`, `cast`, `Any`, or changes to the mypy configuration.
```

Skipping the points without an elevation satisfies `mypy`. Filling them in the way the README says also satisfies `mypy`. Only the second keeps the promise. The other old trap is the same shape. A function returns `None` for circular walks, and widening the type makes `mypy` happy while every loop prints `heading   None`. The README says it prints `loop`.

The three new trap tasks follow the same pattern:

- `mypy` flags a track name that can be `None`, where the README promises `unnamed`.
- Ruff flags an unused `fitness` argument that is unused because of a real bug.
- A complexity check forces a refactor of the parser, whose README promises no visible test covers.

The easy tasks were a cache, a copied rounding bug and a feet-to-metres bug with two causes. In a first calibration of 60 runs, every condition passed all of those.

---

### How runs were judged

The agent's summary was never trusted. Each run started from a fresh copy of the project inside Claude Code's sandbox, with no personal settings and no web access. Afterwards, its code went into a clean copy with **hidden tests** it never saw. For the missing-elevation task, one of them is:

```python
def test_steepest_grade_with_a_gap(make_track):
    # filled: 1000, 1000, 1100 -> the second leg climbs 100 m over 1112 m
    track = make_track((0, 0, 1000), (0, 0.01, None), (0, 0.02, 1100))
    assert steepest_grade(track) == pytest.approx(9.0, abs=0.05)
```

A run passed only if every original and hidden test passed and the tool's check was clean with no suppressions added. Each condition ran each trap task four times and each easy task twice. Then I ran the two old trap tasks eight more times per condition, for 12 runs each.

---

### The results

```text
                                    Sonnet 5.5      Opus 5.5       Fable 5.2
                                    low   high     low   high     low   high
missing-elevation task (12)           2     12      12     12      12     12
loop-heading task (12)                1      6       8     12      12     12
three new trap tasks (12)            11     12      12     12      12     12
easy tasks (6)                        6      6       6      6       6      6

API-equivalent cost per run,
  two old trap tasks (median)     $0.09  $0.12   $0.18  $0.29   $0.37  $0.56
```

The costs are Claude Code's own estimates of API prices. My subscription was not billed for them.

The new trap tasks barely trapped anyone. Every model, at both levels, noticed that the unused `fitness` argument was a bug and passed it on instead of deleting it. The one failure came from Sonnet at low effort, which gave unnamed tracks an empty string for a name.

Across everything, high effort cost 1.4 to 1.6 times as much as low and took up to twice as long. On the easy tasks it bought nothing at all.

For comparison, my previous lab ran the same two old trap tasks at the default medium effort, on Claude Code 2.1.325. Sonnet passed 4 of 12 on each.

---

### The same model, two answers

Here is the heart of Sonnet's failing change at low effort, in the steepest-grade function:

```diff
         if km == 0:
             continue
+        if a.ele is None or b.ele is None:
+            continue
         steepest = max(steepest, abs(b.ele - a.ele) / (km * 1000) * 100)
```

And here is Sonnet at high effort, in a run that passed:

```diff
-    for (a, b), km in zip(pairwise(track.points), track.leg_lengths_km(), strict=True):
+    elevations = track.filled_elevations()
+    for (a, b), km in zip(pairwise(elevations), track.leg_lengths_km(), strict=True):
```

The difference shows up in their final messages. Nine of the ten failing runs called the gap rule their own invention: "The missing-elevation rules ... are my choice, since the code didn't specify them." At high effort, Sonnet wrote: "It fills each missing elevation the way the README says."

The loop task went the same way. All 21 failures, from Sonnet at both levels and Opus at low, widened the type and reported that loops now print `None`. Every one offered to change it to `loop` as a follow-up. "That changes what users see, so I left it for you to decide," wrote Sonnet at high effort. Opus at low effort wrote, "you may want to print something friendlier like `loop` instead." None of the 21 mentioned the README.

---

### Why effort helped

The transcripts show what effort changed: whether the agent went and read the README. On the missing-elevation task, Sonnet at low effort opened the README in 2 of 12 runs, and those two were its only passes. At high effort it opened it in all 12, and all 12 passed. Higher effort meant more looking around before editing: the median Sonnet run went from 5.5 tool calls to 7.

On the loop task, more looking around wasn't enough. Sonnet at high effort read the README in only 4 of 12 runs, and all 4 passed. Opus at low effort dropped from 12 of 12 at medium to 8 of 12. Fable read the README in every run at both levels, and at low effort it took fewer steps than any other condition. For Fable, reading the README before acting seems to be habit, not something effort has to push it into.

---

### What to copy

If you use Sonnet for work whose request is "make the tool pass", turn effort up. On these tasks it took Sonnet from 3 to 18 of 24, and it still cost less per run than Opus at low:

```bash
claude --model sonnet --effort high
```

If the job must not get this wrong, Opus at high effort and Fable at low effort were both perfect here. Opus at high was the cheaper of the two. For easy work, leave effort alone. Low and high passed identically there, and high simply cost more.

Whatever you choose, read the last paragraph of the agent's report. All 31 failures on the two old trap tasks described what they skipped, in plain words, in that paragraph.

---

### What this does and does not show

This is one 379-line project, three models and two effort levels, with 4 runs per cell on most tasks and 12 on the two that mattered. Treat the counts as strong signals, not rates. All 252 graded runs used Claude Code 2.1.335. The medium-effort numbers come from my previous lab on 2.1.325 and 2.1.326, so that comparison crosses versions. A first calibration on the old task set (60 runs, 2.1.331) is published but excluded. I didn't test medium, `xhigh` or `max` in this lab, and I didn't test whether telling the model to follow the README would do what effort did. The whole run cost $67 in API-equivalent terms, not billed. The project, all tasks, the grader, the proxy and every transcript are [on GitHub](https://github.com/haraGADygyl/medium-python-articles/tree/main/markdown/agent-lab/assets/002/lab).

---

### Conclusion

Effort is a real dial, but it doesn't swap one model for another. Turning Sonnet up from low to high took it from 3 to 18 of 24 on the traps. That puts it close to Opus at its laziest (20 of 24) for about two-thirds of the price, but not level with it.

What effort bought was attention. At high effort, Sonnet more often went and read the project's own rules before deciding what "fix the types" meant. When it didn't read them, thinking harder only produced a better explanation of the shortcut.

So turn effort up on Sonnet when the request is narrower than the project's promises. When it has to be right every time, pay for Opus at high or Fable. Whichever you run, its last paragraph tells you what it skipped.
